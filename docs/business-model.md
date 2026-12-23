# HerEvo: market scope, business model and global readiness

Written 14 December 2026. Every market figure links to its source. Prices and buyer behaviour are **hypotheses to
validate** in the pilot; nothing here claims a signed partner or revenue. Companion documents:
[system overview](system-overview.md) and [AI and evaluation](ai-and-evaluation.md).

## 1. The problem, in numbers

Women who save and borrow together in groups run a large informal economy on memory and paper. Lenders, land
offices and courts accept only written records.

| Fact | Figure | Source |
|---|---|---|
| Women in LMICs not using mobile internet | **810 million** (595 million men) | [GSMA Mobile Gender Gap Report 2026](https://www.gsma.com/newsroom/press-release/810-million-women-still-not-using-mobile-internet-in-low-and-middle-income-countries-compared-to-595-million-men/) |
| Women vs men with a financial account, worldwide | 77% vs 81% | [World Bank Global Findex 2025](https://www.worldbank.org/en/publication/globalfindex/report) |
| Women in LMICs less likely than men to own mobile money (2024) | 36% less likely, up from 30% in 2021 | [GSMA on Findex 2025](https://www.gsma.com/solutions-and-impact/connectivity-for-good/mobile-for-development/blog/progress-in-closing-the-mobile-money-gender-gap-has-stalled-latest-evidence-from-findex-2025/) |
| Financing gap for women-owned MSMEs in developing countries | about **US$1.9 trillion** | [IFC Banking on Women factsheet](https://www.ifc.org/content/dam/ifc/doclink/latest/banking-on-women-factsheet-ifc-financial-institutions-group.pdf) |

**Design consequence.** Voice first, any language, offline after one visit, safe on a shared phone, and one phone per
group rather than one per woman. HerEvo is built this way; see the [system overview](system-overview.md).

## 2. Market scope

### Where the women already are: savings groups and microfinance

| Market | Size | Source |
|---|---|---|
| **Bangladesh microfinance** (beachhead) | 43.98 million members and 33.68 million borrowers in FY2024-25. About **91% are women**, so roughly 40 million women. 721–731 MRA-licensed institutions. Sector NPL ratio 8.52%. | Bangladesh Bank Financial Stability Report 2025, using MRA data, as reported by [AFI](https://afi-global.org/?p=94702) and [The Daily Star](https://epfs.thedailystar.net/TDS/2025/02/18/Bangladesh/SUP/5_22/855cbdd3227eced7_22.pdf); [IFC on MRA](https://www.ifc.org/en/pressroom/2024/microcredit-regulatory-authority-mra-and-ifc-convene-stakeholders-for-microfinance-sector-modernization) |
| **CARE's VSLA network** (global) | 515,181 groups, 20.66 million members, of whom 15.99 million are women (77%), in 64 countries | [CARE FY24 VSLA snapshot](https://care.org/wp-content/uploads/2024/10/FY24-VSLA-Annual-Report-Snapshot.pdf) |
| **Kenya chamas** | Chamas are the second most-used way to save (19.7% of adults), after mobile money | [2024 FinAccess Household Survey, via The Star](https://www.the-star.co.ke/news/infographics/2025-03-19-how-kenyans-saved-their-money-in-2024) |
| **Mexico tandas** | About 20% of people who save use a tanda (ENIF 2024) | [Milenio, reporting ENIF 2024](https://www.milenio.com/sociedad/tandas-la-forma-de-ahorrar-que-trasciende-generaciones) |

### TAM, SAM and SOM

Counted in women, then priced at the **US$3 per active woman per year** programme-licence hypothesis (section 3).

| Layer | Who | Women | At US$3/year | Basis |
|---|---|---|---|---|
| **TAM** (floor) | Women in group-based savings and microfinance, counting only the two verified sources | ≥ 50 million | ≥ US$150M per year | Bangladesh MFI women (~40M) plus CARE VSLA women (~16M), with some overlap. Kenya, Mexico and other countries are not counted. |
| **SAM** | Women members of Bangladesh's MRA-licensed NGO-MFIs, reachable through their field staff | ~40 million | ~US$120M per year | FSR 2025 figures above |
| **SOM** (3 years) | Active women through 3–5 partner NGOs or MFIs in Bangladesh | 100,000 (0.25% of SAM) | ~US$300k ARR | Target, not a forecast. It depends on the validation in section 6. |

**The larger vision, for the "Idea to Unicorn" pitch.** If proof codes become a trusted, consent-based record that
lenders accept, HerEvo becomes the **record layer for informal finance**. Lenders would pay per verified proof, and
programmes per active woman, across South Asia, East Africa and Latin America. That needs evidence that a sealed,
witnessed khata predicts repayment, which the pilot must start to collect.

### Who else is here: partners more than rivals

| Product | What it does | Scale (as reported) |
|---|---|---|
| CARE / Ensibuuko **Chomoka** | Digital VSLA record-keeping | Used in CARE programmes in several African countries ([Exygy case study, 2021](https://exygy.com/blog/chomoka-scales-to-five-countries-during-covid-19)) |
| CARE **Sanchay Sathi** (Bangladesh) | Digital VSLA app | 2,000+ groups ([CARE brief](https://care.org/wp-content/uploads/2024/07/CARE_Brief-3_Sanchay-Sathi_Digital.pdf)) |
| **MiKashBoks**, **DreamSave** | Savings-group apps | MiKashBoks: about 10,000 users in 3 countries (developer figure, [MIT Solve](https://solve.mit.edu/solutions/70632)). DreamSave: pilots ([TechnoServe](https://www.technoserve.org/wp-content/uploads/2023/04/Digitizing-BeninCaju%CC%80-Savings-Groups-public-version.pdf)) |
| **Maya** (Bangladesh) | Health, legal and psychological Q&A app | Smartphone and internet required |

**HerEvo's difference.** Group apps keep the *group's* books by tapping forms. HerEvo turns *her* spoken words into
her own sealed record, gives her a revocable proof for a lender, and adds rights, health and safety help in her
language, partly offline. The realistic strategy is to **integrate with** group apps and their NGO owners (for
example, a Sanchay Sathi group exporting to a member's khata), not to replace them.

## 3. Business model

**Free for her. Paid by the organisations whose work gets cheaper or safer when her record exists.**

### What the app charges today

The prices below are built and served from one table ([`pricing.py`](../backend/app/pricing.py), `GET /v1/pricing`).
The partner page, the lender API, invoices and the in-app Business model page all read it.

| Payer | What they get | Price (BD / KE / MX) | In US$ (approx.) |
|---|---|---|---|
| Lender (MFI, bank, mobile lender) | A signed, explainable credit passport for a woman who shares her code | Tk 60 / KSh 70 / MXN 10 per check | about 0.50–0.55 per check |
| NGO or savings-group programme | Group tools, member-confirmed books, impact numbers without names | Tk 25 / KSh 30 / MXN 4 per active woman per month | about 2.5–2.8 per woman per year |
| Legal aid | An evidence or claim file she chooses to share | Free | |
| The woman | Everything | Free | |

- **Proof dividend:** 25% of every lender check fee goes back to the savings group of the woman who was checked and is
  added to the group's fund: Tk 15, KSh 18 or MXN 3, rounded in the group's favour. If the lender is in another
  country, the group gets its own country's amount in its own money.
- **One look, one fee:** the same lender opening the same code again within 24 hours is not charged again.
- **Pilot plan:** a new partner's first 3 months are free, for up to 300 active women and 50 passport checks. A
  programme that grows past 300 pays only for the women above 300; the first 300 stay free until the pilot ends.
  Dividends are still paid during the pilot.

These are the prices the hypotheses below are tested against. They sit inside the ranges in the next table, so a
paid pilot tests them as they stand.

### The hypotheses behind the prices

| Stream | Who pays | Price hypothesis | Why they would pay | Validation needed |
|---|---|---|---|---|
| **Programme licence** (first) | NGO or MFI running savings groups | US$3 per active woman per year (test US$1.5–4) | Less paper and officer time per meeting; digital books; outcome counts for donors (`/v1/impact`) | 2–3 group pilot: time saved per meeting, unassisted completion, officer feedback. The officer follows each group with the leader's code (Programme → Follow a group). |
| **Passport check fee** (second) | Lender or MFI credit team | Per credit passport check she chose to share (test US$0.25–1; built at about US$0.50) | A seal-checked savings and repayment history for a woman with no credit file | Lender letter of interest; later, whether proofs predict repayment |
| **Pilot grants** | Donors, foundations | Per pilot | Women's financial inclusion and GBV-safety outcomes | Pilot design and scorecard (briefing pp. 33–34) |
| **Diaspora sponsorship** (NRB) | Non-resident Bangladeshis | Sponsor a village's groups | Home-district impact | One sponsor pledge |

What HerEvo **never** sells: her words, her identity, or any row-level data. Partners get proofs she issues and
anonymous counts only. That is what the code enforces today.

### Unit economics, from verified prices

Variable cost per **active woman per month**. The token counts are measured from the code: the Ask system prompt and
tool schema are about 8,400 characters, five retrieved passages are added, and replies are about 600 tokens.

| Item | Low | Base | High | Price used |
|---|---|---|---|---|
| Ask turns (~6,000 input / 600 output tokens each) | 3 | 10 | 40 | Claude Haiku 5.5: US$0.10 / US$0.50 per million tokens ([Anthropic pricing](https://www.anthropic.com/pricing)). Gemini 2.5 Flash-Lite: US$0.10 / US$0.40 ([Google](https://developers.googleblog.com/gemini-25-flash-lite-is-now-stable-and-generally-available/)) |
| Paper Lens reads (~3,000 / 1,000 tokens) | 0 | 2 | 4 | as above |
| Voice transcribed (minutes) | 1 | 5 | 20 | Google Speech-to-Text standard, US$0.016 per minute ([Google](https://cloud.google.com/speech-to-text/pricing)) |
| **AI + speech per month** | **≈ US$0.02** | **≈ US$0.09** | **≈ US$0.36** | |
| **Per year** | ≈ US$0.22 | ≈ US$1.10 | ≈ US$4.30 | |

Fixed hosting for a pilot: a Render Starter web service (US$7/month) plus a paid Postgres with backups, for example
Render Basic Postgres (US$6–19/month), so about **US$13–26 per month** ([Render pricing](https://render.com/pricing)).
Today the database runs on Supabase's free plan (see the [system overview](system-overview.md)); a pilot with real
data needs a paid plan with backups on either host. HerEvo Sense runs on the phone at no
per-message cost.

**What this shows.**

1. **Voice, not the language model, is 85–90% of variable cost.** That is why on-device Sense and
   offline-first matter, and why the next saving is cheaper speech: batch transcription or an audio-capable model.
2. At the base case, 1,000 active women cost about **US$1,100 per year in AI and speech**, plus US$160–310 in
   hosting. That is roughly **US$1.25–1.40 per woman per year before people costs**.
3. **People are the real cost**: a trained helper on call for safety alerts, lawyer and clinician review of the packs,
   and NGO facilitator time. Price these with the partner. US$3 per woman per year leaves about US$1.60 for them at
   pilot scale, which is likely too little until volume grows. The pilot must measure it.
4. The preliminary submission's US$0.10 per call and US$4 per year were for a **future telephony (IVR)** channel.
   They are a different scenario and are not compared here.

## 4. Global readiness: what is built

| Capability | State in the code |
|---|---|
| Languages | Bangla, English, Kiswahili and Spanish on every screen, in the saved (no-AI) answers and the packs. Bangla typed in English letters is understood by the safety rules, Sense and search. The Kiswahili and Spanish texts await native-speaker review. |
| Countries | Bangladesh, Kenya and Mexico packs (22, 14 and 13 draft entries, with source links; not yet lawyer-reviewed) |
| Independent settings | Interface language, law country (`law_country`) and current location (helplines) are separate. Entry currency is kept per entry: BDT, KES and MXN totals stay separate. |
| Adding a country | Data-only: a YAML pack checked by the pack-review MCP (`mcp/herevo_pack_review.py`), with country-scoped retrieval. Still code changes: UI strings, currency and time zone (`money.py`, `localtime.py`), practice talks and legal-aid lines (`tools.py`). |
| Practice and local facts | Practice talks: 4 for Bangladesh, 2 for Kenya (land, unpaid wages), 2 for Mexico (ejido, child support), each in the local language. When the AI is down, each country gets its own fees, offices and helplines. The income statement works in all three without AI. |
| Offline | Shell, packs, fictional Paper Lens samples and Sense are cached after one connected visit |
| Data protection | Erasure, consent proofs, 30-day message purge, no stored phone numbers ([system overview](system-overview.md#3-the-database-what-is-kept-for-how-long-and-how-it-is-deleted)) |

## 5. Expanding to women in underdeveloped countries

### How she gets it

1. **Group-led, not app-store-led.** One phone per savings group, run by the group champion during the weekly meeting
   (the Group meeting feature). Women without their own phone are reached the day the group adopts it. NGO and MFI
   field staff already attend these meetings, so they are the distribution channel.
2. **Shared-phone safety.** Guest erase, quick exit, no phone numbers stored, opt-in voice.
3. **Voice in her language and offline Sense.** This covers low literacy and weak signal.
4. **Later channels**: IVR, SMS and WhatsApp with operators willing to zero-rate. This stays on the roadmap until
   the app pilot shows demand.

### Choosing the next countries

Reuse first: a pack's language work carries over.

| Next market | Why | Reuses |
|---|---|---|
| Tanzania, Uganda | Dense savings-group sector (CARE VSLA heartland) | Kiswahili UI, Sense and voice from the Kenya pack |
| Guatemala, Honduras | Savings groups and tandas | Spanish UI and Sense from the Mexico pack |
| Nepal, Pakistan | South Asian microfinance. GSMA 2026 reports Pakistan's mobile internet gender gap fell from 25% to 8%. | Legal-structure ideas from Bangladesh; new language |

### The playbook for each new country, gated

1. **Partner first**: one NGO or MFI with groups and a safeguarding lead.
2. **Pack**: law, health and helplines drafted with sources, then signed off by a local lawyer and clinician. Each
   helpline is verified by calling it.
3. **Language**: UI strings translated and voice checked by native speakers. Speech recognition is tested on local
   accents.
4. **Data protection**: map the national law (for example, Bangladesh's PDPO 2025 or Kenya's Data Protection Act
   2019) and decide hosting.
5. **Pilot gates**: the same scorecard as Bangladesh (unassisted completion, missed or false urgent alerts, proofs
   opened) before any growth.

## 6. Validation plan: what turns hypotheses into evidence

| Hypothesis | Test | Owner | When |
|---|---|---|---|
| NGOs and MFIs will pay per active woman | Three discovery calls with Bangladesh NGO-MFIs; ask for a letter of interest | Moontasir, Mredula | After the Congress |
| Women complete the voice → khata flow unassisted | Rehearsal with ≥3 Bangla speakers, then 2–3 pilot groups | Mredula | Before the video, then the pilot |
| Lenders value a proof code | One MFI credit team reviews a sample proof | Moontasir | Pilot |
| Cost stays below US$1.50 per woman per year before staff | Read `/v1/command` and provider bills for the pilot month | Zubayer | Pilot |
| Content is safe | Lawyer and clinician sign-off of the BD pack | Meftahul (health), legal partner | Before real data |

Record only calls, letters and numbers that actually happened. The judging rules reward honest evidence over
claims.
