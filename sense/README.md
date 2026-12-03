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

## How it is built

- A character-level transformer: 4 layers, 4 heads, width 192, 1,480,680 weights. It reads characters, not words, so
  one fixed alphabet covers every language and typos do not break it, and no tokenizer download is needed.
- Exported to ONNX and shrunk to 8-bit weights. The same file runs on the server (onnxruntime) and in the browser
  (onnxruntime-web), and the offline cache keeps it on the phone.
- In HerEvo it is an **extra layer, never the only one**: when it is less than 80% sure, the big AI decides. The safety
  screen and the helper hand-over always run as well. With no signal at all, it still recognises a danger message on
  the phone and shows the emergency numbers.

## Data, said plainly

- **Training data is made up.** `generate.py` fills about 330 templates written by the team (in five language forms)
  with varied names, relations, amounts (digits, Bangla digits, words, currencies), dates, places and noise (fillers,
  typos, lower case). 40,000 examples for training and 3,000 for choosing the best epoch. No real woman's message was
  used.
- **The test set is written by hand, separately** (`write_testset.py`): 118 messages and 26 paper sentences, in a
  different, messier style (several ideas in one sentence, local words, code-mixing). None of them appear in the
  training data (checked). It was written with AI assistance by the team; it is not a sample of real users.
- The labels follow the definitions in `generate.py`; the same definitions are given to the big AI when it is
  compared on the same items (`compare_live.py`).

## Results

See `results.json` (written by `evaluate.py`), shown on the HerEvo console next to HerEvo's word rules and the big AI.

## Limits

- Made-up training data: real messages will be messier and will include situations the templates never covered.
- 144 test items is small; differences of a few percent are not meaningful.
- It has not been reviewed by a doctor or a lawyer, and it never gives advice itself: it only decides where a
  message goes and what to write down, and the woman confirms every khata entry.

## Reproduce

```
python3 sense/generate.py --n 40000 --out sense/data/train.jsonl
python3 sense/generate.py --n 3000 --seed 99 --out sense/data/dev.jsonl
python3 sense/write_testset.py
PYTHONPATH=sense python3 sense/train.py --epochs 8 --out sense/out
python3 sense/evaluate.py
python3 sense/export.py
```
