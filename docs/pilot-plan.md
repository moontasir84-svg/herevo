# Pilot plan: 30 to 50 women, 12 weeks

A plan, not a result. No pilot has run and no partner has signed. It says what is ready in the app, what people must do, and how
to read the numbers. Companion: [business model](business-model.md), [AI and evaluation](ai-and-evaluation.md).

## The question

Do women in savings groups come back to HerEvo by themselves, and does it do its job safely when they do?

## Ready in the app

| Need | Where |
|---|---|
| Return rate in weeks 2, 6 and 12, and first record in week 1 | **Command Center → Pilot scorecard** (`backend/app/pilot.py`, `/v1/command` → `pilot`). Dates only. Fewer than 5 women: no number |
| Was the answer useful | "Did this help?" under each answer (`/v1/impact` → `helped`) |
| How fast a person answers in danger | Command Center → helpers: median first reply, answered within 5 minutes |
| Who has reviewed the guidance | Under every answer, and per country in the Command Center ([how to sign](#before-the-first-woman)) |
| Joining and leaving | Her own phone or account; "Erase" removes her records, and she drops out of the scorecard |

## Before the first woman

These need people and cannot be skipped.

1. **Review.** `python backend/scripts/review_sheet.py export BD` gives a sheet for the lawyer and clinician; `--lang bn` gives one for a
   native speaker. Import the filled sheet: name, role and date then appear under each answer. An entry marked wrong is corrected first.
2. **Test questions.** The same native speakers correct `eval/*_questions_extended.yaml` and write the name in `native_reviewed_by`.
3. **Helpers.** At least two trained people on a rota for the danger alerts, with a written local referral list. **No rota, no pilot.**
4. **Live settings.** `DATA_MODE=live` with its own keys and secrets, a paid database with backups, and a paid AI plan. The free AI plan is for made-up
   data only.
5. **Permission.** A written agreement with the partner, an ethics or safeguarding check, and the country's data rules
   ([system overview](system-overview.md)).

## Consent, read aloud

> HerEvo is a helper on the phone. A computer writes most answers and it can be wrong. A lawyer or doctor is not in the phone.
> You do not have to join, and your place in the group does not depend on it. You can stop today or any day and erase everything.
> We count how many women come back, not what they say. If you are in danger, a trained person may read your message to help you.
> Is this phone yours alone? If someone else looks at it, we will show you how to leave the page quickly and erase it.

Translate it with a native speaker. She answers in her own words what will be kept and how to stop; if she cannot, explain again.

## Twelve weeks

| When | What happens | Who |
|---|---|---|
| Week 0 | 2 or 3 groups, 30 to 50 women. Consent, then each woman does one task alone: save a record by voice | Group leader, facilitator |
| Week 1 | Helper line tested for real with a planned drill | Helpers |
| Week 2 | Follow-up 1. Fix what stops her | Facilitator |
| Week 6 | Follow-up 2. Halfway decision: continue, change or stop | Team and partner |
| Week 12 | Follow-up 3, results read back to the groups first | Team and partner |

**Follow-up, five questions, in private, never by message to a shared phone:** Did you use it since we last met? What for? Did it say
something wrong or confusing? Did anyone object to you using it? What should change?

## Reading the result

Proposed lines, to agree with the partner **before** week 0:

| Measure | Go on | Change | Stop |
|---|---|---|---|
| First record saved alone in week 1 | 70% or more | 40 to 69% | under 40% |
| Came back in week 6 | 40% or more | 20 to 39% | under 20% |
| Came back in week 12 | 30% or more | 15 to 29% | under 15% |
| Danger message seen by a person within 5 minutes | 95% or more | 80 to 94% | under 80% |
| Danger message missed, or harm linked to HerEvo | none | | **one: pause the same day and review** |

With 40 women, 40% could really be about 26 to 55%. This pilot can show a big problem or a clear promise. It cannot prove impact and
has no comparison group; say so in every report.
