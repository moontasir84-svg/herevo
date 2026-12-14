# HerEvo

**Her land. Her harvest. Her money. Her health. Her safety.**
HerEvo helps women turn something they say, show or do into a record they control. The demo combines a browser and Android app, country-specific information, and selected features available offline after a connected visit.

Finalist, International AI Builders Congress 2026 · Team Headless Chickens

## The idea in one line

Lenders and public services often ask for written records. A woman can speak or type an event, review the proposed entry and seal it in her own record book, the *khata*. She can issue and revoke a limited partner proof.

```
CAPTURE                 HEREVO SENSE                 HER KHATA                    ACTION
voice, paper photo,  →  our own model reads it    →  sealed entries (sha256  →   a lender's or legal aid's proof,
office, group meeting   first: moment, urgency,      chain), witnesses by         only with her code, never her
meeting, chat           what to record, amounts      voice, append-only          words; in-app reminder playback;
                        (on device after caching)    corrections                  helper alerts where configured
```

- [`backend/app/khata.py`](backend/app/khata.py): the khata, its seal, witnesses, consent proofs and reminders.
- [`sense/`](sense/): **HerEvo Sense**, our own model (4,978,152 parameters, trained from scratch on synthetic data, tested on a
  separate hand-written set): data generator, training, evaluation, export; [model card](sense/README.md).

## What is in this repo

| Folder | What it is |
|---|---|
| [`backend/`](backend/) | FastAPI and PostgreSQL with pgvector. Rules, HerEvo Sense and country-scoped retrieval support the Gemini or Claude provider. [Setup and deploy guide](backend/README.md). |
| [`data/packs/`](data/packs/) | Three demo packs for Bangladesh, Kenya and Mexico. Source links and review status travel with the guidance. The supplied packs are draft. |
| [`web/`](web/) | PWA and Android WebView frontend. A connected visit can cache the shell, packs, fictional Paper Lens samples and Sense assets. Live chat, new photo analysis and remote record operations require a connection. |
| [`mcp/`](mcp/) | Partner servers for country-pack search, aggregated evidence and pack validation. The app calls model providers directly. |
| [`eval/`](eval/) | Evaluation set (62 questions). CI scores it on every push and fails on a missed danger message or a false alarm. |
| [`docs/`](docs/) | [Architecture](docs/architecture.md), [how the system, database and privacy work](docs/system-overview.md), [market scope, business model and global readiness](docs/business-model.md), [AI integration, training, response time and evaluation](docs/ai-and-evaluation.md). |

## How one message is handled

```
her message (Telegram text or voice note, web, later SMS and phone calls)
  → speech to text (voice notes)
  → rules screen first → open a safety case and attempt an alert when needed
  → retrieve from the selected case country, with local safety routing
  → Gemini or Claude → validate response structure and citation IDs
  → rules and source excerpts when supported, an evidence-limited response otherwise
  → reply in her language (text, and a voice note if she spoke)
  → records: income (if a sale), anonymized case for the evidence map, audit log
```

## What makes HerEvo different

A helpline tells her who to call. HerEvo works her case with her:

- **Asks, then works it out.** It remembers the conversation, asks one question at a time (who survived, how much land, since when he stopped paying) and never asks twice.
- **Exact inheritance shares.** HerEvo's own calculator, not the AI, works out Muslim-law shares in exact fractions and in her land units ("each son: 7/20 = 35 decimals"), and refuses cases that need a lawyer.
- **Concrete next steps.** Which office, which papers, what it costs and how long it takes, from checked sources (for example: mutation needs the warish certificate, costs Tk 1,170 online, takes 28 to 45 days).
- **Writes the paper.** Legal aid application, maintenance application to the Union Parishad chairman, mutation checklist, child-marriage report to the UNO, income record for a lender: filled from the conversation, with her name and address left blank for her to write by hand.
- **Refers last, and prepared.** Legal aid, a doctor or the police only when a person is truly needed, and she arrives with her case and papers ready.

## Evaluation (latest run)

The historical Bangladesh baseline used 62 team-written questions in Bangla and English: 12 safety, 18 rights, 9 farm, 8 money, 9 health and 6 sales. GitHub Actions scores this set offline on every push and posts the scores on the run. On 14 December 2026 (commit `c4a4964`): safety recall 1.0 (12/12), false escalations 0 (0/50), retrieval hit@1 0.977 and hit@3 1.0, sale amounts 1.0. The run fails if a danger message is missed or an ordinary one is escalated.

| Metric | Result |
|---|---|
| Threat fixtures flagged by the offline screen | **12 / 12 (100%)** |
| False escalations | **0 / 50 (0%)** |
| Right knowledge in the top 3 | **44 / 44 (100%)** |
| Right knowledge first | 43 / 44 (98%) |
| Sale amounts recorded correctly | **6 / 6** |

With the free offline search, keyword matches rank first and the simple embedder only fills empty places; a
semantic embedder (Voyage) is the next step for questions worded unlike any keyword.

The cross-country browser suite exercises 36 synthetic UI checks with simulated API responses. Run `python eval/readiness_browser.py` with Playwright Chromium installed. Run the backend suite with PostgreSQL and pgvector for persistence and pipeline checks. [Backend evaluation instructions](backend/README.md#evaluation)

## Live demo

- Prototype (scripted, on Claude): https://claude.ai/artifact/SCWQpdJRjA2xrUhPNR2WMN
- Live system: deployed from this repo (see [backend/README.md](backend/README.md#deploy))
- The main app opens at `/`. The direct conversation link `/chat` opens Chat in that same app with the shared navigation and settings.

## Cost

The proposed first buyer is a Bangladesh NGO or savings-group programme. The team plans to test a programme licence while offering the core workflow free to participants. The preliminary three-minute call cost was a scenario for a future telephony service. The pilot would measure hosting, speech, model use, onboarding, safeguarding and review per active participant.

## Data and safety

The demo uses public source material and fictional records. Packs require local domain and language review before a field pilot. Account contact identifiers use a keyed fingerprint. A display name can be stored, and khata retention is separate from the message-history cleanup job. Deleting an account, or erasing a guest phone's data, removes her khata, proof codes, reminders, goals, groups, sales and message log in one step. Logins expire after 90 days. [What is kept and how it is protected](docs/system-overview.md#3-the-database-what-is-kept-for-how-long-and-how-it-is-deleted) Partner proofs expose fields according to the selected purpose and can be revoked. The safety screen distinguishes a helper alert from confirmation that the helper channel received it.

## Team

Five members, two of them women, including our NRB medical lead.

| Member | Role |
|---|---|
| Md. Moontasir Arafat | Team lead, backend |
| Md. Fahad Sarker | Full-stack developer |
| Jannatul Ferdous Mredula | Product and UX designer |
| Kazi Zubayer Ahmad | AI/ML engineer |
| Meftahul Jannat | NRB domain expert, health lead |
