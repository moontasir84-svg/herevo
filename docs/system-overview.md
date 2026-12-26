# How HerEvo works: system, database and privacy

Written 14 December 2026 against the code on `feature/final-submission-readiness`. It explains how the whole system
fits together, what the database keeps and how accounts and records are protected. It also reviews the sidebar.
Companion documents: [business model and global readiness](business-model.md) and
[AI integration and evaluation](ai-and-evaluation.md).

## 1. The system in one picture

```
 her phone (PWA or Android WebView)                     HerEvo API (FastAPI, Docker on Render, Singapore)
 ┌──────────────────────────────────────┐               ┌─────────────────────────────────────────────────────┐
 │ web/app.html  one-file app, 4 langs  │  HTTPS JSON   │ main.py      routes, rate limits, ownership checks   │
 │ sw.js         offline shell + packs  │ ────────────► │ pipeline.py  safety → Sense → retrieval → AI → check │
 │ sense/*.onnx  HerEvo Sense on device │               │ khata.py     sealed record, proofs, reminders        │
 │ localStorage  settings, guest chats, │               │ tools.py     Paper Lens, Office Whisper, rehearsal   │
 │               session id, login      │               │ groups.py    savings-group meetings and books        │
 └──────────────────────────────────────┘               │ llm.py       Gemini (test) or Claude (live)          │
            ▲                                           │ speech.py    speech to text, voice clips            │
            │ helper replies (polled)                   └──────────────┬──────────────────────────────────────┘
 Telegram helpers' group ◄──── alerts.py / channels/telegram.py        │ SQL (psycopg pool)
                                                                       ▼
                                                    PostgreSQL 15+ with pgvector (managed: Supabase)
```

**Stack.** Python FastAPI in one Docker container on Render. The live service runs in **Singapore**: it reports its own
location as Singapore (`/v1/llm/check`, 15 Dec 2026). `render.yaml` says `region: oregon`, but that applies only to a
service created from the blueprint; the planned move to a US service was not made, and Gemini answers from Singapore
again. The database is **PostgreSQL with the `pgvector` extension**, reached through
`psycopg` 3 with a connection pool. The deploy guide ([`backend/README.md`](../backend/README.md)) puts it on
**Supabase** (Singapore region, session pooler), because the free plan includes pgvector. The live `DATABASE_URL` is a
secret in the Render dashboard; check its host there to confirm. Both Supabase and Render Postgres encrypt disks and
backups with AES-256 ([Supabase security](https://supabase.com/security),
[Render docs](https://render.com/docs/postgresql-creating-connecting)). Search uses Postgres full text plus pgvector
similarity in the same database, so there is no separate search or vector service.

One container serves the API and the web app (`/`, `/app`, `/chat`). The Android app is a WebView around the same
page with native microphone, camera and dialler hand-offs. Every push to `main` redeploys the live site.

### The three request paths that matter

| Path | What happens, in order | Code |
|---|---|---|
| **Ask** (chat) | Rate limit → ownership check → word-rule safety screen → HerEvo Sense (situation, urgency) → hybrid retrieval from the chosen law country's pack → one structured AI call → code checks schema and citation IDs → checked answer, or the pack's own text when the AI fails → turn logged, anonymous case counted | `main.ask`, `pipeline.handle` |
| **Record** (khata) | She speaks or types → `/v1/khata/understand` proposes entries (Sense first, AI if unsure, nothing written) → she edits and confirms → `/v1/khata` seals each entry into a SHA-256 hash chain → totals per currency | `khata.proposal`, `khata.add`, `khata.verify` |
| **Prove** (partner) | She creates a code for one partner and purpose → the partner opens `/v1/proof/{code}` and sees only counts, totals, dates and whether the seal holds → she can revoke at any time and the code stops working | `khata.give_consent`, `khata.proof`, `khata.revoke` |

Danger takes its own path. If the word rules or Sense flag "danger now", an escalation row is written and the
Telegram helpers' group is alerted. A helper's reply is screened (`moderation.py`) before it reaches her inbox.

## 2. Who owns a record: sessions and accounts

HerEvo has two kinds of owner. Every owner-scoped table uses the same `owner` string.

| Owner | Looks like | How it is proved | Where it lives |
|---|---|---|---|
| Guest (no account) | `app-` + 32 hex characters | Knowing the id. It is random and kept only in that phone's `localStorage`. | One phone |
| Account | `acct-` + account id | A login token (`Authorization: Bearer …`). `main._owner` refuses an `acct-` id without the matching token. | Any phone she logs in on |

An account is a name she chooses plus a 4–6 digit PIN. A phone number or email is optional and only used to log in.

## 3. The database: what is kept, for how long, and how it is deleted

Schema: [`backend/db/schema.sql`](../backend/db/schema.sql). It is idempotent and re-run on every start.

| Table | Holds | Personal? | Kept | Erased by |
|---|---|---|---|---|
| `accounts` | display name, PIN hash (PBKDF2-SHA256, 200,000 rounds, own salt), keyed fingerprint of phone/email plus a hint such as `•••• 4821` | Yes | Until deleted | Account deletion |
| `account_tokens` | SHA-256 of each login token | Yes | **90 days** (new) | Logout, expiry purge, account deletion |
| `chats`, `chat_messages` | an account's chat history | Yes (her words) | Until she deletes | Per chat, or account deletion (cascade) |
| `khata` | sealed entries: kind, title, amount, currency, date, optional own words, witnesses, hash chain | Yes | Until erased | Account deletion or guest erase (new) |
| `khata_consents` | partner proof codes: partner, purpose, expiry, revoked flag, view count | Yes | Until erased | Revoke stops it. Erasure deletes it (new). |
| `reminders`, `goals` | dates she must not miss; her goals and steps | Yes | Until erased | Account deletion or guest erase (new) |
| `day_items`, `health_checkins` | her to-dos, habits and medicines; her daily check-ins (numbers and chosen symptoms, no free text) | Yes | Until erased | Account deletion or guest erase |
| `groups` (+ members, meetings, loans, events, cases) | savings-group books kept by the phone that runs the group | Yes (member names) | Until erased | Group delete, or erasure of the owner (new) |
| `group_invites`, `group_links` (new) | a leader's one-time partner code (hash only, 7 days); which partner accounts follow a group | Partner's account id | Until the leader ends it | Leader ends it, group delete, or the partner's account deletion |
| `users` | salted hash of channel id, country, language, consent; Telegram chat id for replies | Pseudonymous | Until erased | Telegram `/delete`, erasure (new) |
| `turns` | AI audit log: intent, safety, cited ids, model, latency; message and reply text | Text: yes | **Text purged after 30 days** | Purge job, erasure (cascade) |
| `sms_outbox` | text messages sent to witnesses and members (number as a keyed fingerprint) | Yes | **30 days** (since 23 Dec) | Purge job |
| `login_fails` | time of each wrong PIN, by account id | No name or number | 2 days | Purge job, a correct login |
| `sales`, `escalations`, `inbox` | income records, safety escalations, helper replies | Yes | Inbox 30 days; others until erased | Erasure (cascade from `users`) |
| `cases`, `radar`, `feedback`, `activity` | anonymous counts: country, gap type, tool, latency | No | Kept | Not personal |
| `pack_chunks`, `contacts`, `tts_cache` | public pack content and voice clips | No | Kept | Not personal |

### What changed in this branch

1. **Deleting an account now deletes everything under it.** Before, `DELETE /v1/account` removed the account and its
   chats, but left her khata, reminders, goals, groups, sales and turns. Her **partner proof codes also kept
   working** after the account was gone. `db.erase_owner` now removes all of it in one transaction. The old proof code
   then returns 404 at once.
2. **A guest can erase her data.** `DELETE /v1/me?session_id=…` does the same for a phone without an account. The
   login sheet has a two-tap button: "Erase everything HerEvo keeps for this phone". It also clears the guest chats
   kept on the phone and starts a new session id.
3. **Guest session ids are unguessable.** They were `Math.random()` plus a timestamp. They are now 128 bits from
   `crypto.getRandomValues`. Since the id is the only key to a guest's khata, this matters. Existing ids keep working.
4. **An account's records need its login on every route.** `/v1/ask` (conversation memory), `/v1/ledger`,
   `/v1/inbox` and `/v1/sale` now apply the same `_owner` check as the khata and group routes. The web app sends the
   login with these calls. On a 401 it logs out cleanly and moves to a fresh guest id.
5. **A login expires after 90 days**, and expired tokens are purged with the 30-day job.

Tests: [`backend/tests/test_privacy.py`](../backend/tests/test_privacy.py). The browser check
(`eval/readiness_browser.py`, 36/36) still passes.

### Protection that was already in place

- No phone number or email is stored. Only an HMAC fingerprint is kept, so login by phone still works.
- PINs use PBKDF2-SHA256 with a per-account salt, compared in constant time. Wrong PINs are limited to 8 per account in
  10 minutes and 40 in a day, counted in Postgres (`login_fails`).
- A partner proof never shows her words, other people's names or free-text titles for legal and programme purposes.
  It shows counts and totals only, and `views` counts every opening.
- `DATA_MODE=live` refuses providers whose free tier may train on submitted content
  (`config.check_safe`).
- Helper messages are screened before she sees them. Quick exit replaces the page and clears `sessionStorage`.

### Decided and fixed in this branch (second round)

- **Phone-number key moved out of the database.** Set `CONTACT_KEY` as an environment secret (Render generates one
  from `render.yaml`). New fingerprints use it. An existing account's fingerprint is re-keyed the next time she logs
  in with her phone or email and PIN; the number is never stored, so there is no other way to re-key it.
  `db.legacy_contact_keys()` counts accounts still on the old key. At 0, delete the `contact` row from
  `app_secrets`. Without `CONTACT_KEY`, nothing changes. **Never change or lose `CONTACT_KEY` once set:** phone logins
  would stop working (name logins would still work).
- **"Encrypted and keyed to her PIN" is now true where a PIN guards data: the private diary.** It is AES-GCM encrypted on
  her phone with a key made from her diary PIN (PBKDF2-SHA256, 210,000 rounds, random salt). No PIN hash is stored any
  more; the old unsalted hash could be reversed in milliseconds. An older diary is moved to encryption the first time
  she opens it. A 4-digit PIN has only 10,000 choices, so this stops a casual look at the phone's storage, not a
  forensic expert. Server records cannot be keyed to her PIN: partners must check a proof without it, and guests have
  no PIN. **Corrected wording for the briefing:** "Records are encrypted at rest (AES-256) by the database host. Her
  private diary is encrypted on her phone with a key made from her PIN. Phone numbers are kept only as a keyed
  fingerprint whose key is held outside the database. Only aggregated counts leave the records service."
- **Partner access with consent.** See section 4.

### Gaps to close before real women use it

These are known and still open. Each needs a decision or a migration.

| Gap | Risk | Recommendation |
|---|---|---|
| 4–6 digit PINs | An offline attack on a stolen database can try all 10⁶ PINs per account | The online lockout now survives a restart (fixed 23 Dec). Still to do: offer a longer passphrase |
| Message and tool rate limits are in memory and per process | They reset on every deploy or restart. (Fixed 23 Dec: each phone has its own limit behind Render's proxy, memory no longer grows, and helpers and open safety cases are never cut off.) | Move them to Postgres or Redis before running more than one process. |
| Khata entries, her own words in `said`, and chat text are plain text inside the database (the disk and backups are AES-256 encrypted by the host) | Someone with database access can read them | Before real data: field-level encryption of `said` and chat text with a key held outside the database, like `CONTACT_KEY` |
| The guest session id sits in `localStorage` and travels as a URL query on GET and DELETE | It can appear in server access logs. Anyone holding the unlocked phone holds the record. | Send it in a header. Offer a PIN lock for guest data, or encourage an account. |
| Bangladesh's Personal Data Protection Ordinance 2025 requires explicit consent, classes personal data, and keeps "confidential/restricted" data in the country | The server runs outside Bangladesh (Render, US Oregon), and the database too (Supabase, Singapore, per the deploy guide). | Classify khata and health data. Decide hosting with the pilot partner and counsel before real data. |

### Final verification pass (23 December 2026)

Every item was reproduced first, fixed, and has a regression test in
[`backend/tests/test_final_verification.py`](../backend/tests/test_final_verification.py).

| Area | What was wrong | Now |
|---|---|---|
| Safety | Plain danger messages in Swahili, Spanish, romanized Bangla and English passed the word rules ("Nimebakwa", "Me violaron", "amar shami amake mare"). Bangla typed with one-character য়/ড় matched nothing. "¿Qué parte me corresponde?" and "how to kill rice pests" woke a helper. | Terms for each language, accents ignored, one spelling per letter (`text.canon`), exceptions for inheritance and farming words. The same list works offline on the phone. |
| Khata | A bad date could seal half a save; reminders were at 9:00 UTC (3 pm in Dhaka, 3 am in Mexico); a partner saw only the last 200 entries | One transaction per confirmation, local time per country (`localtime.py`), no limit on proofs |
| Money | "৫ হাজার টাকা", "elfu tano", "2 mil pesos", "500/=" were not understood; taka, shillings and pesos were added into one total in five places | Number words in four languages (`money.py`); totals are per currency everywhere |
| Accounts | ০১৭… did not match 017…; a +91 number was stored as Bangladeshi; login failed on a phone set to another country | One spelling per number; older fingerprints still work and are renewed at login |
| Savings groups | Groups over 20 did not all get their line; a confirmed line looked "changed" after the next meeting; "repaid 200 on her loan" became a new loan; share-out could differ from the fund by a few taka | Fixed, with tests |
| Search | Sources with an equal score came back in whatever order the database held them, so one question could get another answer after a restart | A fixed order (`ORDER BY score DESC, id`) |
| Reading | In the dark theme members' names, case details and chips were nearly invisible; in the light theme two group buttons were white on white | Colours follow the theme; every screen was checked for contrast in both themes |
| Offline copy | The service worker kept a guest's groups, passport and case files on the phone | Only public data under `/v1/` is kept (`PUBLIC_API` in `web/sw.js`) |
| Live mode | Browser voice would not have worked with Google speech; the public default secrets were accepted | Fixed; `DATA_MODE=live` now refuses `ID_SALT` and `TELEGRAM_WEBHOOK_SECRET` left at their defaults |
| Phone numbers of witnesses | Their encryption key was in the same database | Derived from `CONTACT_KEY` when set; numbers sealed earlier still open |

**Second round on the live site, 25 Dec 2026** (tests: [`test_release_checks.py`](../backend/tests/test_release_checks.py)):

| Area | What was wrong | Now |
|---|---|---|
| Emergency calls | Kenya's "999 / 112" button dialled 999112. In the help list, numbers with spaces were cut: 800 911 2000 dialled 800 | One number is dialled, the emergency number comes first, and helplines are named in her language |
| Laptop layout | The styles of the credit passport, witness, evidence, partner and programme pages sat inside a rule for small phones, so icons filled the screen on anything wider | Styles apply at every width; the passport page and its code sheets were redesigned, with a Copy button on every code |
| Map | Names of countries she had pointed at stayed as plain text under the menu | The label is styled, in her language, and cleared when she leaves the page |
| Credit passport | A group leader's list showed the code sent to a member's own phone | She sees that a code exists and can stop it, never the code |
| AI answers | A garbled helpline, an answer in another language, a document nobody asked for | [Checks before she sees it](ai-and-evaluation.md#checks-on-an-ai-answer-before-she-sees-it) |
| Search | "¿Es…" searched for every word starting with "es"; a new short question got the last topic's answer when the AI was off | Punctuation and little words are ignored; what she asks now comes first |
| Mexico, inheritance | The pack did not say that a widow's share beside children depends on her own property (Federal Civil Code, art. 1624) | Added in both languages. Still a draft until a Mexican lawyer reviews it |
| Outside services | The QR and map libraries came from other companies' servers | Served by HerEvo (`web/lib/`), so they also work offline |

**Still needs people, not code:** a native speaker of Kiswahili and of Mexican Spanish must review the new texts and the
danger words (277 screen texts per language were written in this pass); a lawyer and a clinician must sign off the packs.

## 4. Sidebar review

The sidebar (`navs()` in `web/app.html`) had 25 links in six groups. It mixed her own pages with judge and system
pages. Changes in this branch:

- **Console** moved out of "Her" (her own pages) into **Partners & system**.
- **Partners & system** (Partner check, Portal, Programme, Console, Sense, Command Center, Business model,
  Worldwide) is now a fold-out group. It is **closed on phones** and open on laptops, and it opens when one of its
  pages is current. Her own pages come first on a shared phone, and judges on a laptop see everything.

| Group | Links | Verdict |
|---|---|---|
| Start a live session | microphone | Keep: the primary action |
| Moments | Paper Lens, Office Whisper, Rehearsal, Group meeting | Keep: the four "in the moment" tools |
| Her | My khata, My goals, Land share, Private diary | Keep. My khata is the core of the demo. "Her cases" opened the goals page, so it was renamed **My goals** to match the page (cases live in the partner Portal). |
| Her health | Mind, Maternity, Periods | Keep. This is Meftahul's area and must carry the draft-review label. |
| Ask HerEvo | new chat + history | Keep |
| Partners & system | 8 links | Folded on phones (above) |

**Possibly unnecessary in a real woman's build:** Console, Sense, Command Center, Business model and Worldwide are
for judges and partners. Keep them for the Congress. In a pilot build, hide them behind a `?judge=1` flag or a
partner login. On a shared phone they also show that the phone runs HerEvo.

**Missing or misleading:**

1. **Partner access: fixed in this branch, first version.** Before, "Portal" and "Programme" showed only the groups
   owned by *this* phone or account, so an NGO officer could not see the groups she supports. Now a group's leader
   opens the group, writes the partner's name and makes a one-time code (`HG-XXXX-XXXX`, 7 days, only its hash is
   stored). The officer, logged in to an account, enters it under **Programme → Follow a group**. The group then
   appears in her Programme (numbers only, marked "Followed", books not openable) and its cases in her Portal,
   **without member names**; she can add notes and move a case on. The leader sees every partner and can end access
   at once. Deleting either side's account removes the link. Tests: `backend/tests/test_partners.py`.
   Still missing for a large NGO: organisation accounts with roles (officer, supervisor), and one officer handing a
   group to another.
2. **Income record (`#money`) is not in the sidebar.** It is reachable from Home and Ask. Merge it into My khata
   rather than adding a link.
3. **Privacy & my data.** Erasure now lives in the account sheet. A short "What HerEvo keeps about me" page linked
   from there would support the ethical-AI score.
4. **Urgent help and quick exit** are in the top bar on every screen. That is correct, so no sidebar link is needed.
5. **Pages reachable but not in the sidebar:** Learn, Opportunities, Rights, My business and the income record open
   from Home and from answers; Safety plan and Profile from the bottom bar and Help. That keeps the sidebar to 19 links.
   If judges should find Learn and My business directly, add them to "Her" rather than a new group.
6. **Fixed in this round:** the "Did this help?" buttons were styled only on small phones, so on laptops they were
   squashed circles with overlapping text; and overlapping on-device Sense runs threw "Session already started".

## 5. Running and checking it

- Backend tests: `cd backend && python -m pytest -q` with Postgres and pgvector (`TEST_DATABASE_URL`). CI runs them on
  pushes to `main` and to `feature/**` branches, and on pull requests.
- Evaluation: `python scripts/run_eval.py ../eval/<set>.yaml --gate` for Bangladesh, romanized Bangla, Kenya and Mexico.
- Browser regression: `python eval/readiness_browser.py` (Playwright Chromium, simulated API, 36 checks).
- Live probes: `/health`, `/health/ai`, `/v1/command` (AI p50/p90, fallbacks, pack review state).
