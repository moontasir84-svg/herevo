# HerEvo Sense: our own model

HerEvo Sense is a small model trained by the HerEvo team for one job: understanding what a woman says, before any
big AI is involved. It runs on the server and **in her phone's browser, offline**.

## What it does

One message in, five answers out:

| Head | Answers | Labels |
|---|---|---|
| moment | Which HerEvo moment this is | paper, office, talk, meeting, money, land, legal, safety, mind, maternity, periods, farm, general |
| urgency | How urgent it is | none, soon, now |
| kind | What goes into her khata | none, saving, repayment, loan, income, expense, office_fee, bribe_ask, promise, threat, paper, health, land, event |
| spans | Where the amount, people and dates are | AMOUNT, PERSON, DATE (character tags) |
| paper | For one sentence from a document | safe, check, danger |

Languages: Bangla, Bangla typed in Latin letters ("ami 500 taka joma dilam"), English, Kiswahili and Spanish.

## Results (test set 2: written by hand before training, kept apart, scored once)

116 messages and 15 paper sentences (`testset2.jsonl`). "Rules" is HerEvo without the model: the word rules in
`backend/app/khata.py` and the safety screen in `backend/app/safety.py`.

| What is tested | HerEvo Sense | Big AI (Gemini Flash Lite) | Rules |
|---|---|---|---|
| Which moment (13 kinds) | **83%** | 87% | — |
| Urgency (none, soon, now) | **91%** | 83% | 71% |
| What goes in the khata (14 kinds) | **89%** | 81% | 50% |
| Spots a "danger right now" message | **87%** (13 of 15) | 100% (15 of 15) | 0% |
| False "danger now" alarms | 3 of 101 | 3 of 101 | — |
| Paper sentence: safe, check, danger | 73% (every "danger" sentence caught) | 100% (15 of 15) | — |
| Finds the amount | 61% | not asked | — |

By language (moment): Bangla 81%, Bangla in Latin letters 94%, English 60%, Kiswahili 96%, Spanish 88%. English is
weakest because its test messages mix three countries' words. On test set 1 (see below) the same model scores 84%,
93%, 87% and 89% on the first four rows. The big AI column is the live server's Gemini Flash Lite on the same 116 + 15
items, in test mode, scored the same way (`compare_live.py`, run on 14 Dec 2026; `results.json` under `compare`).

What this shows: our 5 MB model reads urgency and what to record better than the big AI, and the big AI is better at
papers and at catching every "danger now" message. So HerEvo uses both: both read every message on the server, and a
"danger now" from either one brings a human helper. Sense also runs inside her phone, in milliseconds and offline,
where the big AI cannot.

Size: 4,978,152 weights, 5.2 MB as an 8-bit file. Reads a message in a few milliseconds on a phone.

## How it is built

- **Word pieces decide the meaning.** Every 2 to 5 characters inside each word are hashed into 65,536 buckets
  (like fastText); their learned vectors are averaged and four small heads give moment, urgency, kind and paper.
  A piece such as "ঘুষ", "kopa" or "golpe" means the same wherever it sits, which is what lets the model handle
  sentences it has never seen. The same hashing runs in Python and in JavaScript (checked identical).
- **A small character transformer finds the details** (2 layers, width 192): which characters are the amount, the
  people and the dates.
- Exported to ONNX and shrunk to 8-bit weights (same scores as full precision). The same file runs on the server
  (onnxruntime) and in the browser (onnxruntime-web); the offline cache keeps it on the phone.

## How we got here, said plainly

1. **Version 1** was a 4-layer character transformer trained only on ~330 team-written templates. It scored 99% on
   more template sentences and **36%** on hand-written test set 1, worse than the word rules on the khata: it had
   learned the templates' shapes, not their meaning. We did not ship it.
2. We read its mistakes, wrote **1,481 more varied practice messages** (`bank_*.py`) and added the word pieces. A
   transformer-plus-pieces version reached 78% on test set 1; letting **only the word pieces** decide the meaning
   (the transformer kept for the details) reached 84%. That is the shipped model.
3. Because test set 1 was read while fixing things, it is no longer a clean measure. **Test set 2 was written
   before any new model was trained** and scored once, at the end. Its numbers are the ones above.

## Data, said plainly

- **No real woman's message was used.** Training data is made up: `generate.py` mixes the team's templates (filled
  with varied names, relations, amounts in digits, Bangla digits and words, dates, places, fillers and typos) with
  the practice messages in `bank_*.py`, plus greetings and small questions around them that change nothing. 60,000
  examples for training; one practice message in eight is held out to choose the best epoch.
- The practice messages and both test sets were written by the team with AI assistance (Claude). Practice messages
  that were close rewordings of any test item (4-letter-piece overlap of 40% or more) were removed: 17 of them.
  The same author style on both sides is a real limit: scores on real women's messages will be lower.
- We first planned to have Gemini write practice messages (`collect_gemini.py`, test mode only), but the free quota
  is needed by the live app, so we did not use it for training.

## Where HerEvo uses it

- **Her khata:** a short message she says is read by Sense first when it is sure (80%+ on moment and kind); longer
  stories go to the AI first; the plain rules come last. She confirms every entry.
- **A second safety net:** when Sense is sure a message is violence or wanting to die right now (70%+ when the AI
  could not answer, 90%+ when the AI judged it safe), a trained helper is alerted. Thresholds were chosen on the
  development data, not on test set 2. The word rules and the AI's own safety check always run as well.
- **On the phone, with no signal:** a danger message still gets the emergency numbers.

## Limits

- Made-up data: real messages will be messier and include situations nobody wrote down.
- 131 test items is small; differences of a few percent are not meaningful.
- It misses some danger said very indirectly ("they'd be better without me"), which is why it is never the only
  safety layer.
- It has not been reviewed by a doctor or a lawyer, and it never gives advice itself: it only decides where a
  message goes and what to write down.

## Reproduce

```
python3 sense/write_testset.py && python3 sense/write_testset2.py
python3 sense/generate.py --n 60000 --out sense/data/train2.jsonl
python3 sense/generate.py --n 4000 --seed 99 --split dev --out sense/data/dev2.jsonl
PYTHONPATH=sense python3 sense/train.py --train sense/data/train2.jsonl --dev sense/data/dev2.jsonl --epochs 6 --out sense/out_hybrid
PYTHONPATH=sense python3 sense/train.py --train sense/data/train2.jsonl --dev sense/data/dev2.jsonl --epochs 6 --lr 2e-3 \
    --init sense/out_hybrid/sense.pt --heads-only --out sense/out
python3 sense/evaluate.py --test sense/testset2.jsonl --also sense/testset.jsonl
python3 sense/export.py
```
