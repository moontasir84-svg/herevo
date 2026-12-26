# HerEvo

**Her day. Her money. Her land. Her health. Her safety.**

*Let Her Bloom.* The name HerEvo comes from **Her Evolution**, and the flower in the logo stands for our motto: a woman who grows when her word counts.

HerEvo is a friend for every woman, wherever she lives and whatever her situation: a student planning her day, a trader keeping her accounts, a farmer claiming her land share, a mother checking her health. It also helps women turn something they say, show or do into a record they control. The demo combines a browser and Android app, country-specific information, and selected features available offline after a connected visit.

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

## Everyday life: My day and the health check-in

- **My day** ([`backend/app/day.py`](backend/app/day.py)): she says or types "pay the school fee at 5", "drink water every day" or
  "iron tablet every morning at 8". Word rules in Bangla, English, Kiswahili and Spanish read the day, the time and whether it
  repeats, with no AI needed; she checks the items before anything is kept. To-dos, habits with a 7-day streak, medicines, a
  timed plan for today, and reminders while the app is open.
- **Health check-in** ([`backend/app/checkin.py`](backend/app/checkin.py)): sleep, water, mood, a blood pressure reading and
  symptoms, in a minute a day. Fixed rules from WHO and national guidance look at today and the last two weeks: get care now
  (for example chest pain, or 140/90 in pregnancy), see a health worker (a fever for three days, a cough for two weeks, low
  mood most days), or a tip. It never names an illness or diagnoses, and every piece of advice shows its source.

Both belong to her phone or her account only and are deleted with it.

## What is in this repo

| Folder | What it is |
|---|---|
| [`backend/`](backend/) | FastAPI and PostgreSQL with pgvector. Rules, HerEvo Sense and country-scoped retrieval support the Gemini or Claude provider. [Setup and deploy guide](backend/README.md). |
| [`data/packs/`](data/packs/) | Three demo packs for Bangladesh, Kenya and Mexico. Source links and review status travel with the guidance. The supplied packs are draft. |
| [`web/`](web/) | PWA and Android WebView frontend. A connected visit can cache the shell, packs, fictional Paper Lens samples and Sense assets. Live chat, new photo analysis and remote record operations require a connection. |
| [`mcp/`](mcp/) | Partner servers for country-pack search, aggregated evidence and pack validation. The app calls model providers directly. |
| [`eval/`](eval/) | Evaluation sets (472 questions, at least 150 per country; 340 of them are drafts that native speakers still have to correct). CI scores them on every push and fails on a missed danger message or a false alarm. |
| [`docs/`](docs/) | [Architecture](docs/architecture.md), [how the system, database and privacy work](docs/system-overview.md), [market scope, business model and global readiness](docs/business-model.md), [AI integration, training, response time and evaluation](docs/ai-and-evaluation.md), [pilot plan](docs/pilot-plan.md). |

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

## Community-witnessed proof (the core)

Savings-group apps, evidence apps and alternative credit scores for women already exist, but each one is separate,
smartphone-only, and what it holds is still only her word. HerEvo's core is one proof engine used everywhere:

1. She records something (voice or text, any phone).
2. People she chooses confirm it **from their own phones**: an SMS reply (`YES 4821`), the USSD menu, or a one-time link.
3. HerEvo issues an Ed25519-signed proof (`HP-XXXX-XXXX`) that she owns and can revoke. Anyone can check it at `/p/<id>`;
   it shows if the record changed since, and flags a witness who confirms for many different women. It never contains
   her words or the witnesses' numbers.

The same engine powers:

| Feature | What it does | Code |
|---|---|---|
| **Samity confirmed by its members** | After each meeting every member gets her own line by SMS and answers YES/NO; a NO is a dispute shown at once. Balances, share-out, texts of each share. | [`samity.py`](backend/app/samity.py) |
| **Credit passport** | An explainable score out of 100 from her own record (time on record, regular saving, repaying, confirmed by others, record unchanged, savings group), with the one step that raises it most. She gives a lender a code she can cancel and sees every check. A member with a basic phone gets hers by SMS. | [`passport.py`](backend/app/passport.py) |
| **Lender API** | `GET /v1/lender/passport/{code}` with an API key returns the passport signed (verify at `/v1/passport/verify`), never names or words. Metered per check. | [`routes_passport.py`](backend/app/routes_passport.py) |
| **Evidence and claim files** | Notes, photos, recordings, papers and khata entries, each with a HerEvo-signed receipt (sha256 + time received). Witnesses confirm the file. A claim file adds her exact inheritance share and a claim letter (Bangla and English). Legal aid opens it by her code; anyone can check a copy against its receipt. | [`cases.py`](backend/app/cases.py) |
| **Basic phones** | USSD menu (`/v1/ussd`, Africa's Talking protocol): savings, confirm a request, passport code, help numbers. SMS keywords BAL, HELP, CODE. Provider callbacks need a secret outside test mode. | [`ussd.py`](backend/app/ussd.py) |

### Can it be faked? Integrity, red-teamed

The first question a lender or a judge asks is "won't friends just say YES for each other?" The integrity engine
([`integrity.py`](backend/app/integrity.py)) weighs every confirmation by how independent it is, using only keyed
phone fingerprints: her own phone (not counted, and refused when she adds it), women who confirm for each other
(half), small closed circles that confirm only themselves (a quarter), witnesses who confirm for many women or in
bursts (half). Proofs carry an **independence** score and the reason for every reduced weight; the passport's
"confirmed by others" factor uses the weighted value.

In a red-team simulation of 20 made-up worlds (12 villages of 40 women plus rings, pairs, paid brokers, patient
brokers and self-witnessing), it flags **98.8% of detectable cheating** and **0.2% of honest women** in ordinary
circles. It is open about what it cannot catch (a second SIM she controls) and about the honest case that looks like
a ring (three sisters who only confirm each other). [Full results](eval/integrity/README.md).

### Check it with no internet

Every proof, receipt and lender passport comes with an offline link (`/v#<claim>.<signature>`) shown as a QR code.
The checker page ([`web/verify.html`](web/verify.html)) carries HerEvo's public key and its own Ed25519 code, so a
loan officer in a village, a land office or a court can scan a woman's phone and see "✓ Genuine" with no signal,
once the page has been opened. The JavaScript verifier is tested in CI against signatures made by the server, in both
the phone's built-in Ed25519 and the plain fallback.

### One sentence to proof

"I saved 100 taka in the group today, Joba saw it": HerEvo records the entry and, if Joba is in her circle, offers
to text Joba for confirmation with one tap (or to add Joba's number if not).

### The helper desk: a person, fast, in her language

The trained human helpers answer from a Telegram group ([`desk.py`](backend/app/desk.py)):

- **Instant delivery.** Her page keeps one request open and gets a helper's reply the moment it is saved, on any
  screen (a banner opens the chat), and a reply is never lost on a weak signal: it stays until her page confirms it.
  The helper sees "✓ On her screen now" under their message.
- **Language bridge.** Her messages reach the helper with an English translation; the helper's reply reaches her in
  her language. The original and the translation both pass HerEvo's checks before she sees them.
- **First words, one tap.** Each new case comes with a one-line summary, a risk level and three replies written for
  her in her language (safe-messaging rules; any suggestion naming a means is dropped). "Send 1/2/3" delivers one.
- **Nobody waits unnoticed.** No reply after 5 minutes: the helpers are pinged again (every 10 minutes, up to 3
  times). The command centre shows median first-reply time and the share answered within 5 minutes.

## Business model

Women never pay. Partners pay by use, from one price table ([`pricing.py`](backend/app/pricing.py), `/v1/pricing`):

| Who | Pays | For |
|---|---|---|
| Lender (MFI, bank, mobile lender) | per passport check (Tk 60 / KSh 70 / MXN 10) | a signed, explained passport instead of a field visit |
| NGO or programme | per active woman per month (Tk 25 / KSh 30 / MXN 4) | group tools, member-confirmed books, impact numbers without names |
| Legal aid | free | evidence and claim files opened by her code |

**Proof dividend:** 25% of every check fee goes back to the savings group of the woman who was checked, added to its
fund like a saving: her record earns for her group each time someone relies on it. Pilot: first 3 months free
(300 women, 50 checks); dividends are still paid. Partners sign up, check passports, see usage and invoices at
`/#partners`; NGO groups join with the programme code from their group board.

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

On 23 December 2026 three sets were added and are gated in CI too: Kenya (24 questions), Mexico (24) and Bangla typed in English letters (22). All danger messages were caught with no false alarms; the right source was in the top 3 for 14/14, 14/14 and 15/15. The team wrote both the questions and the rules, so these are regression checks, not a measure of real-world accuracy.

With the free offline search, keyword matches rank first and the simple embedder only fills empty places; a
semantic embedder (Voyage) is the next step for questions worded unlike any keyword.

The cross-country browser suite exercises 36 synthetic UI checks with simulated API responses. Run `python eval/readiness_browser.py` with Playwright Chromium installed. Run the backend suite with PostgreSQL and pgvector for persistence and pipeline checks. [Backend evaluation instructions](backend/README.md#evaluation)

## Live demo

- Prototype (scripted, on Claude): https://claude.ai/artifact/SCWQpdJRjA2xrUhPNR2WMN
- Live system: deployed from this repo (see [backend/README.md](backend/README.md#deploy))
- The main app opens at `/`. The direct conversation link `/chat` opens Chat in that same app with the shared navigation and settings.

## Cost

See the business model above. The pilot would measure hosting, SMS and USSD sessions, speech, model use, onboarding, safeguarding and review per active participant against the per-woman and per-check prices.

## Data and safety

The demo uses public source material and fictional records. Packs require local domain and language review before a field pilot. Account contact identifiers use a keyed fingerprint. A display name can be stored, and khata retention is separate from the message-history cleanup job. Deleting an account, or erasing a guest phone's data, removes her khata, proof codes, reminders, goals, day items, health check-ins, groups, sales and message log in one step. Logins expire after 90 days. [What is kept and how it is protected](docs/system-overview.md#3-the-database-what-is-kept-for-how-long-and-how-it-is-deleted) Partner proofs expose fields according to the selected purpose and can be revoked. The safety screen distinguishes a helper alert from confirmation that the helper channel received it.

## Team

Six members, two of them women, including our NRB medical lead.

| Member | Role |
|---|---|
| Md. Moontasir Arafat | Team lead, backend, AI/ML engineer |
| Md. Fahad Sarker | Full-stack developer |
| Jannatul Ferdous Mredula | Product and UX designer |
| Kazi Zubayer Ahmad | AI/ML engineer |
| Md. Abu Kawser Hasib | AI/ML engineer |
| Meftahul Jannat | NRB domain expert, health lead |
