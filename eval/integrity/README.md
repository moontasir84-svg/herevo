# Can friends fake a proof? Red-team results

HerEvo's proofs rest on people confirming a woman's record from their own phones. The obvious attack is collusion.
[`simulate.py`](simulate.py) builds 20 made-up worlds (12 villages of 40 women each, plus cheaters) and runs the
**same integrity engine that runs on the live site** ([`backend/app/integrity.py`](../../backend/app/integrity.py)) on
every confirmation. A woman is *flagged* when her independence (weighted confirmations per record) is below 75%.

| Who | | Women | Flagged | Average independence |
|---|---|---:|---:|---:|
| Honest, ordinary circle (friends, neighbours, family) | honest | 5,345 | 0.2% | 99.4% |
| Honest, also uses a busy community leader | honest | 2,815 | 0.0% | 99.5% |
| Honest, but three sisters who only ever confirm each other | honest | 1,440 | 100.0% | 25.0% |
| Ring of 3-6 confirming each other's made-up records | cheating | 538 | 100.0% | 25.0% |
| Ring that also gets a relative to confirm some records | cheating | 543 | 87.8% | 55.7% |
| Two women swapping confirmations | cheating | 600 | 100.0% | 50.0% |
| Paid broker: one phone confirms for 15-25 women in a month | cheating | 1,224 | 100.0% | 50.0% |
| Patient broker: a few women a month for six months, never in bursts | cheating | 2,160 | 100.0% | 50.0% |
| Her own phone as witness | cheating | 300 | 100.0% | 0.0% |
| A second SIM card she controls | cheating | 300 | 0.0% | 100.0% |

**Detectable cheating caught: 98.8%.** Honest women in ordinary circles flagged: 0.2%
(with a busy leader: 0.0%).

What this means, honestly:

- HerEvo never calls anyone a cheat. A flagged confirmation still counts, for less, and the proof, the passport and the
  lender's view say why ("she and this witness confirmed for each other: counts half").
- **Three sisters who only confirm each other look exactly like a ring of three.** They are flagged too. That is the
  right outcome for evidence (a closed circle vouching for itself is weaker), and the app tells her how to fix it: ask
  someone outside the circle. It is not an accusation.
- **A second SIM card she controls cannot be detected** from the confirmation graph: it looks like a relative who
  confirms only for her. The defences are elsewhere: a confirmation adds at most 20 of 100 passport points, the
  samity's books are confirmed by every member, and a lender can see the witness's relation and channel.
- Thresholds (8 women in 30 days or 20 in six months for a busy witness; rings of 3-8, density 0.6, 80% inside) are
  set so that an honest village leader confirming for a third of the women is not flagged. They should be re-checked on
  real pilot data.

Re-run: `python eval/integrity/simulate.py` (writes [`results.json`](results.json)). The same check runs in CI
(`backend/tests/test_offline_verify.py`).
