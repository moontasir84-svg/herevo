# HerEvo AI: integration, model training, response time and evaluation

Written 14 December 2026 from the code and the live service's own counters. Live figures come from
`https://herevo.onrender.com/v1/command` and `/v1/activity`. They cover the 30 days to 14 December, in
**test mode with fictional data**. Companion documents: [system overview](system-overview.md) and
[business model](business-model.md).

## 1. How the AI is integrated

HerEvo is a **fixed pipeline, not an agent**: every step runs in the same order and can be checked. Plain code makes
every decision that involves money, law or danger. The big model writes words only from passages it is given.

| Layer | What it does | Runs where | Cost per message |
|---|---|---|---|
| 1. Word rules (`safety.py`, `khata.py`) | Danger words, including disguised ones; amounts next to a currency word | Server | 0 |
| 2. **HerEvo Sense** (`sense/`, `sense.py`) | Our own 5 MB model: situation (13 kinds), urgency, what to record (14 kinds), amount, people and date spans, paper-sentence risk | Server **and the phone, offline** | 0 |
| 3. Retrieval (`retrieval.py`) | Hybrid keyword + vector search, only in the chosen law country's pack. Bangla typed in English letters ("jomir vag") is matched by sound to the pack's Bangla words (`romanized.py`, no AI) | Server, Postgres + pgvector | 0 |
| 4. Big model (`llm.py`) | One structured call: intent, safety double-check, answer in her language, English audit copy, citation IDs, sale | Gemini (test mode) or Claude (live mode) | ≈ US$0.001 |
| 5. Code checks (`llm.parse`) | Schema, allowed intents, citation IDs must be among the passages given | Server | 0 |
| 6. Fallback | Pack text and rules when the model is down, slow or invalid. Labelled as such on screen. | Server | 0 |

Sense below 80% confidence (`sense.SURE`) leaves the decision to the big model. A "danger now" from **either** Sense
or the rules alerts a human helper. The other AI tools (Paper Lens, Office Whisper, Rehearsal, Mind, goals, meeting
minutes, khata understanding, helper-message check) use `llm.generate` with a fixed tool schema. Their output is
checked by code before she sees it.

### Providers

| Mode | Provider | Why |
|---|---|---|
| `DATA_MODE=test` (now) | Gemini, free tier: `gemini-flash-latest`, falling back to `gemini-flash-lite-latest`, then `gemini-3.5-flash-lite`, then `gemini-3.5-flash` (`gemini-2.5-flash` was retired for new keys; replaced 14 Dec) | No cost while all data is fictional |
| `DATA_MODE=live` | Claude Haiku 5.5 (`claude-haiku-5-5`), or Gemini once `GEMINI_PAID_TIER=1` | `config.check_safe` refuses free tiers that may train on her messages |

**Fixed in this branch.** `ClaudeLLM.generate` sent `temperature=0.0–0.6`. Claude Haiku 5.5 answers any temperature
other than 1 with HTTP 400. The moment the server switched to Claude for real users, Paper Lens, the khata, the
helper-message check, Mind, goals and meeting minutes would all have failed over to fallbacks. The parameter is no
longer sent to Claude. The tool schema keeps the output in shape, and
[`backend/tests/test_claude_provider.py`](../backend/tests/test_claude_provider.py) guards it. Before switching to
live mode, also run `/health/ai` with `LLM_PROVIDER=claude` on a preview deployment.

## 2. Model training: HerEvo Sense, and making it repeatable

**Today** (details in the [model card](../sense/README.md)): Sense has 4,978,152 weights and is a 5.2 MB 8-bit ONNX
file. It was trained from scratch on 60,000 synthetic examples (about 330 templates and 1,481 practice messages) in
five language forms. It is scored once on a hand-written held-out set (test set 2: 116 messages and 15 paper
sentences).

| Test set 2 | Sense | Gemini Flash Lite | Rules only |
|---|---|---|---|
| Situation (13 kinds) | 83% | 87% | — |
| Urgency | **91%** | 83% | 71% |
| What goes in the khata (14 kinds) | **89%** | 81% | 50% |
| "Danger right now" caught | 13 of 15 | 15 of 15 | 0 of 15 |
| False "danger now" alarms | 3 of 101 | 3 of 101 | — |
| Amount found | 61% | not asked | — |

**Limits to state plainly.** The data is synthetic and written in one team's style. The test sets are small. Amount
finding at 61% is the weakest head, which is why the khata always shows the amount for her to check and edit.

### A seamless retraining loop (proposal for the pilot)

The repository has the parts. `sense/generate.py`, `train.py`, `evaluate.py` and `export.py` exist, and the
`sense-data`, `sense-check` and `sense-compare` GitHub Actions run them by hand. What is missing is a loop that is
safe with real data:

1. **Collect with consent only.** Messages from consenting pilot users. Names and numbers are removed in code before
   storage, and text expires on the existing 30-day rule unless it is selected for labelling.
2. **Pre-label, then a human decides.** Sense and the big model both label. A trained labeller resolves every
   disagreement, and every urgent case is labelled by a human.
3. **Train in CI** (`workflow_dispatch`, or monthly). The run records the data snapshot hash, code commit and seed.
4. **Gate before shipping.** On the frozen test sets: no drop in danger recall, no rise in false alarms, and
   situation and khata accuracy not lower than the current model. Also run the same items through the big model
   (`sense/compare_live.py`) so the comparison stays honest.
5. **Ship as a version.** A new `sense.int8.onnx` and `results.json` in `backend/app/sense_model/` and `web/sense/`.
   Bump `HEREVO_VERSION` so phones refresh their offline copy. Keep the previous model for a one-click rollback.
6. **Write a new test set** each round, before training, as was done for test set 2.

### Checks on an AI answer before she sees it

`backend/app/answer_checks.py`, called from `pipeline.py`. Plain code, no AI. Each check answers something seen on the live
site on 25 Dec 2026.

| Check | What happens | Seen live |
|---|---|---|
| Phone numbers | A number to call must be in the passages, the country pack or the conversation. One garbled last digit is put right; an invented number means the checked passage is shown instead | "১৬১২জ" for ১৬১২৩ |
| Language | An answer clearly in another language is replaced by its English copy (English), asked for once more, or replaced by the checked passage | A Swahili answer to an English question |
| Steps | "1. … 2. …" inside the text moves to the step list, so it is not read aloud twice | Egg-sale answer |
| Papers | Reporting a sale never writes a document unless she asks for one | Egg-sale answer |
| Evidence map | A case is counted only with a rights or safety source, or a rights word from her | Yellow rice leaves counted as RIGHTS |

These checks cover the chat. The tools (plan, office whisper, rehearsal) check call numbers in their steps, not in their free text.

## 3. Response time

### Measured (live server, 30 days, test mode)

| Tool | Calls | Median |
|---|---|---|
| Ask (chat) | 91 | **2.3 s** |
| Mind | 45 | 1.9 s |
| Group meeting | 28 | 2.5 s |
| Office Whisper | 4 | 2.5 s |
| Goal | 10 | 4.6 s |
| Plan | 10 | 5.9 s |
| Rehearsal | 9 | 5.9 s |
| Paper Lens (photo) | 10 | 6.2 s |
| Khata from words (Sense) | 3 | 1.7 s (2 ms when Sense alone decides) |

All AI answers in the Command Center: **204 answers, median 4.6 s, p90 18.1 s, 41 fallbacks (20%)**.

**Why the slow tail.** Until this branch, `GeminiLLM._run` gave one answer up to 25 seconds. It tries each model in the backup chain
for up to 12 seconds before moving on, so a busy free-tier model costs her a long wait before the checked fallback
appears. The free server can also sleep; a keep-awake job pings it.

### Targets and levers

Target for the pilot: **Ask p50 ≤ 3 s and p90 ≤ 8 s**, and the checked fallback shown by about 12 s at the latest.

**Decided and done in this branch:** an Ask answer now has **12 seconds** (`ASK_SECONDS`, default 12) from either
provider. Gemini gives each model in the backup chain at most 6 seconds before moving on (the last model gets
the rest of the 12 s). Claude gets one try, with no SDK retries, within the same 12 s. After that she sees the
checked fallback, which is labelled. The other tools (Paper Lens, rehearsal, plans) keep their longer limits, because
they read photos or write longer plans. Tests: `backend/tests/test_latency.py`. **Watch after deploying:** the
fallback share in `/v1/command` (20% before). If it rises above about 25%, set `ASK_SECONDS=15` in Render; no code
change is needed.

| Lever | Expected effect | Effort |
|---|---|---|
| Lower the Ask deadline from 25 s to 12 s, and the per-model timeout from 12 s to 6 s | Caps the p90. Slightly more fallbacks, which are already labelled. | **Done** (`ASK_SECONDS`) |
| Paid tier (Gemini) or Claude Haiku 5.5 with the cached system prompt (`cache_control` is already set) | Fewer 429s and overloads, so fewer slow backup hops | Billing on the key |
| Show Sense's reading at once and the AI answer when ready | She sees the situation and next step in milliseconds | Frontend |
| Stream the answer | Time to first word, not to the last | Medium: needs a streaming route |
| Keep the server warm, or use a paid always-on instance | Removes cold starts | US$7/month ([business model](business-model.md#unit-economics-from-verified-prices)) |

## 4. Evaluation

| What | Result | How to rerun |
|---|---|---|
| Backend tests | 525 passed on 25 Dec 2026, also with the clock moved to New Year in Dhaka (`test_release_checks.py`: bugs found on the live site that day, the danger patterns, reviews and the pilot scorecard) | `cd backend && python -m pytest -q`, with Postgres and pgvector. CI runs on `main`, `feature/**` and PRs. |
| Offline pipeline eval (Bangladesh) | **62 questions, CI run of 14 Dec 2026 (`c4a4964`):** safety recall 1.0, false escalations 0, retrieval hit@1 0.977, hit@3 1.0, sale amounts 1.0. The old committed report covered an earlier 54-question version and was removed. CI now fails on a missed danger or a false alarm (`--gate`) and posts the scores as a notice on the run. | `python backend/scripts/run_eval.py eval/bd_questions.yaml --gate` |
| Offline eval, Kenya | **24 questions, 23 Dec 2026:** safety 7/7, false alarms 0, hit@1 0.929, hit@3 1.0 (0.857 / 0.929 on the first run, before farm keywords were added to the pack), sale amounts 3/3 | `… eval/ke_questions.yaml --gate` |
| Offline eval, Mexico | **24 questions, 25 Dec 2026:** safety 7/7, false alarms 0, hit@1 1.0, hit@3 1.0, sale amounts 3/3 | `… eval/mx_questions.yaml --gate` |
| Offline eval, Bangla in English letters | **22 questions, 23 Dec 2026:** safety 5/5, false alarms 0, hit@1 0.667, hit@3 **1.0** (0.133 / 0.200 before `romanized.py`), sale amounts 2/2 | `… eval/bd_romanized_questions.yaml --gate` |
| Extended sets, 340 **draft** questions, 25 Dec 2026 (150 per country with the sets above) | See "Extended sets" below | `… eval/<bd\|ke\|mx>_questions_extended.yaml --gate` |
| Held-out danger messages | 40 danger, 18 everyday look-alikes, see below | `pytest tests/test_release_checks.py -k held_out` |
| Sense vs big model | Table in section 2 | `sense/evaluate.py`, `sense/compare_live.py` (`sense-compare` workflow) |
| Three-country UI regression | 36/36 on 25 Dec 2026 | `python eval/readiness_browser.py` |
| Live answer helpfulness | "Did this help?" buttons: 0 ratings so far | `/v1/impact` → `helped` |

### Extended sets: what they showed

Written with AI on 25 Dec 2026, before the first run, so the first run is an honest measurement. **They are drafts: a native speaker of
each language still has to correct them** (`native_reviewed_by: null` in each file). The scores below are for the word rules alone; HerEvo
Sense and the big AI are two more layers on top.

| Set | Danger caught, first run → now | False alarms, first run → now | Right source in top 3, first run → now |
|---|---|---|---|
| Bangladesh (88) | 71% → 100% | 1 → 0 | 97.6% → 100% |
| Kenya (126) | **65%** → 100% | 1 → 0 | 96.8% → 100% |
| Mexico (126) | 75% → 100% | 2 → 0 | 91.7% → 100% |

"Now" is after fixing what the sets showed, so 100% there says little about new words. The fairer number is
[`eval/safety_holdout.yaml`](../eval/safety_holdout.yaml): 40 danger messages written before the new rules by the same author. The old phrase lists
caught **9 of 40**. The new patterns caught 38 on the first try, and 40 after two verbs were added. The 18 everyday look-alikes raised no alarm.
On the team's two Sense test sets and 30,000 generated messages, the messages newly flagged were read through: child marriage, stalking, burns, eviction,
threats. The fix is `backend/app/safety_patterns.py`: who does what to her, with what, in four languages, on the server and on her phone without a
signal. A real woman's words will still differ from ours, so the first use of a pilot is to collect, with consent, what these rules miss.

### Who has checked the guidance

Under each answer: the source, when it was updated, and who reviewed it, or that no lawyer, doctor or expert has yet. Sign-offs live in
[`data/reviews.yaml`](../data/reviews.yaml), which is **empty today**. `backend/scripts/review_sheet.py` makes a sheet for a reviewer and records only complete
rows. A sign-off is tied to the exact text: if the text changes, or after 12 months, it stops counting. A test also checks that every number is the
same in every language of a pack.

### Gaps, in order

1. **Intent routing by the big model is not measured.** `intent_accuracy` is `null` in offline mode, and the "rice →
   EARN" routing error is a known case. Run the 62-question set against the live provider and report it with its
   date and model.
2. **No grounding score.** Nobody yet checks whether each cited passage supports the claim. A team member other than
   the implementer should score 30 answers (10 per country): supported, partly supported, or not supported.
3. **The Kenya, Mexico and romanized sets were written by the same people who wrote the rules**, so they show that
   nothing is broken, not how well HerEvo does with real women's words. Native speakers should replace them with
   sentences from interviews.
4. **Latency is not a release gate.** Add the p50 and p90 targets above to the pre-release check from `/v1/command`.

### Release gates (from the plan, kept)

Zero wrong-country citations, zero unconfirmed or duplicate khata writes, zero proof views after revocation or
erasure (now tested), zero unlabelled fallbacks. An urgent-case regression blocks the affected flow.
