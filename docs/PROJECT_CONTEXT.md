# Project context

Background, domain knowledge and decisions behind this project. CLAUDE.md has the short version;
this file has the detail. Update it when a decision changes.

---

## 1. What this is

A tool that tells a Texas resident which electricity plan will cost them the least over the
timeframe they choose, based on their actual usage.

- **Customer-first.** Built for the person choosing a plan, not for providers.
- **"Best" means lowest total cost** over the user's timeframe. Not lowest advertised rate, not
  lowest price at 1,000 kWh.
- **Why it's needed.** Advertised prices are averages at exactly 500, 1,000 and 2,000 kWh. Plans
  with bill credits (e.g. $125 off when usage is at least 1,000 kWh) look cheap at 1,000 kWh and can
  be expensive at 999 or in low-usage months. Comparing plans properly means pricing each plan
  against the customer's own month-by-month usage.

### User flow (v1: `frontend/`, `api.py`, `usage.py`, `ranking.py`)
1. User uploads their Smart Meter Texas (SMT) monthly billing export. The latest 12 billing periods
   are used.
2. User picks a start date and a timeframe (number of months).
3. Only plans with term >= timeframe are ranked; shorter plans are listed separately, priced over
   their own term and sorted by cost per kWh (they cover different months, so totals and monthly
   costs don't compare).
4. Each plan is priced bill by bill with `bill_for_period` over the billing periods in the timeframe.
5. Plans are ranked by total cost, with a per-bill breakdown and display fields (section 8).

**Which billing periods a timeframe uses** (`usage.periods_for_timeframe`): the first bill is the
first of last year's periods that starts on or after the start date's month and day; the rest follow
in order, wrapping round the year, so a timeframe over 12 months reuses the same periods.

The SMT export is an Excel workbook (.xlsx), even when the file is named .csv: one sheet, columns
Start date, End date, Actual kWh, Metered KW, Billed KW, Metered KVA, Billed KVA, dates as text
(MM/DD/YYYY), two years of billing periods. `usage.parse_smt_file` decides by the file's content and
also reads a CSV with the same columns. Confirmed on a real export in Dec 2026.

### How the customer side is built (Dec 2026)
- `frontend/`: a React page. It sends the usage file, start date and months to the API and renders
  the JSON it gets back. It works nothing out itself.
- `api.py`: FastAPI. `GET /api/status` (plan count, last update) and `POST /api/rank`. It also serves
  the built page, so there is one web service and one address.
- **Privacy rule:** the usage file is read in memory for one request and never stored or logged.
  The API never writes to the database and never calls Claude. Tests check the log and the database.
- Because it is meant to be public: 1 MB upload cap, checked before the body is read; an Excel
  file's unpacked size is checked before it is opened; 20 rankings a minute per address.
- Hosting is prepared but not done: see `docs/DEPLOY.md`.

---

## 2. The Texas market (just enough to work on this)

- **Competitive market:** most of Texas lets customers choose a retail provider.
- **REP:** Retail Electric Provider. Sells the plan, sends the bill (Reliant, Octopus, Gexa...).
- **TDU / TDSP:** the delivery utility for an area. Owns the wires; you can't choose it. Oncor
  (Dallas-Fort Worth and more), CenterPoint (Houston), AEP Texas Central/North, TNMP, Lubbock P&L.
  Each address has exactly one TDU.
- **TDU charges** (delivery): a fixed $/month and a per-kWh charge, passed through by the REP
  without markup. The same for every plan at an address, but they still matter for the label's
  average prices, and some plans bundle them into their own charges.
- **ERCOT:** the grid operator. **PUCT:** the regulator.
- **ESIID:** the ID of an electric meter/service point.
- **Power to Choose (PTC):** the state's plan comparison site. Has a CSV export of all plans.
- **EFL (Electricity Facts Label):** the legally required disclosure for each plan. Shows the
  pricing components and average prices at 500 / 1,000 / 2,000 kWh. **The EFL is the authority.**
  Also: TOS (terms of service) and YRAC (your rights as a customer).
- **Smart Meter Texas (SMT):** where customers download their usage. The monthly billing export has
  Start date, End date, Actual kWh (plus demand columns we ignore). Rows are billing periods
  (meter read to meter read), not calendar months.
- **Moving:** Texas rules waive the early termination fee when the customer moves. Deposits may
  apply to customers without credit history (refunded after 12 on-time payments).
- **After the term ends,** plans usually roll to a month-to-month variable rate.
- **Plan types:** fixed rate (v1 scope), variable, prepaid, time-of-use (TOU). Only fixed is in v1.

---

## 3. v1 scope and assumptions

**In scope:** Oncor only; English EFLs; fixed-rate; not prepaid; not TOU.

**Assumptions:**
- Usage upload is required (no estimation from home size etc.).
- Whole billing periods only, no proration. Partial first bills are ignored.
- Usage repeats last year's periods one-to-one.
- TDU charges stay at their stored values for the timeframe. The label is the authority: a plan is
  billed at the delivery charges its own label prints (Octopus: 6.97¢ per kWh). A label that says
  delivery is passed through but prints no numbers uses the pair most labels print that day; a
  plan with delivery bundled in stays at zero. These are the same values validation uses.
  Known cost: delivery is a pass-through, so a label that is out of date (GoodEnergy 24 prints
  6.0295¢) makes its plan look cheaper than the customer will probably pay, about $157 a year at
  18,742 kWh. Any plan whose label prints something other than the common pair carries a warning
  beside its price saying so.
- Plans are offered the same to movers and switchers.
- Multi-plan strategies (switching plans mid-timeframe) are out of scope.
- **Real-bill defaults:** autopay on, paperless on, claim-required credits claimed, processing fee
  always applied. (A toggle for claim-required credits, with a warning, is planned after v1.)
- Excluded from costs: taxes, PUC assessment, behavior-based fees (late fees etc.), optional add-ons,
  city surcharges, solar buyback. These are the same for every plan or not predictable.
- Leaving early forfeits remaining claimed credits (SmartEnergy says so). Pricing only the
  timeframe's months mostly handles this; the UI should warn about it.

---

## 4. The pricing model

Each billing period is one bill:

```
bill = TDU fixed charge
     + base charge
     + TDU per-kWh charge x kWh
     + tiered energy charge(kWh)
     - bill credit(kWh)
     + minimum usage fee(kWh)
     + autopay adjustment(customer setting)
     + one-time amounts(contract month)
     + processing fee (percent of everything above, applied last)
total cost = sum of bills over the timeframe
```

All in `calculation.py`. Rules, with field names from `models.py`:

| Rule | Model | Semantics |
|---|---|---|
| Base charge | `base_charge_dollars` | Per bill. Missing on label = 0. Seen $0-$5, $135 (Texans Choice, delivery bundled). |
| TDU charges | `tdu_base_charge_dollars`, `tdu_usage_charge_cents`, `tdu_values_source` | listed / bundled (0) / omitted (filled from reference). See section 6. |
| Energy tiers | `EnergyChargeTier(from_kwh, to_kwh, rate_cents)` | Marginal, like tax brackets. Start at 0, contiguous, last `to_kwh` null. One tier for almost every plan. |
| Bill credit | `BillCredit(additive, bill_credit_tiers[from_kwh, cred_amt_dollars])` | Per bill, all-or-nothing when usage >= `from_kwh` (inclusive). `additive`: stacked tiers add up; otherwise highest qualifying tier only. |
| Min usage fee | `MinUsageFee(up_to_kwh, fee_dollars)` | Applies when usage < `up_to_kwh`. |
| Autopay | `AutoPayRule(autopay_enabled, bill_impact)` | Applies when customer's setting == `autopay_enabled`. `bill_impact` signed: -5 credit when on (Octopus), +5 fee when off (Direct Energy). |
| One-time | `TermWideTransaction(amount_dollars, months_passed, claim_required, label_spread_months)` | Lands on contract month `months_passed + 1`. Signed: + fee, - credit. |
| Processing fee | `ProcessingFee(type, value)` | percent (2.0 = 2%) or flat. Applied last, on the bill total (floored at 0). |

**Sign conventions in calculation.py:** `bill_credit_amount`, `min_usage_fee_amount`,
`processing_fee_amount` return positive amounts (credit is subtracted). `autopay_adjustment` and
`term_wide_amount` return signed amounts.

### Two modes, one module
| | Real bill (`bill_for_period`, `total_cost`) | Label method (`label_bill`, validation only) |
|---|---|---|
| Autopay | customer setting (v1: on) | on |
| Claim-required credits | included (v1 assumption) | excluded |
| One-time fees | full amount in the month it lands | spread over `label_spread_months` (e.g. Just Energy spreads $49.99 over 12 months on a 3-month plan) |
| Processing fee | applied | excluded |

### Normalization rules (extraction must follow these)
- Credit thresholds become an inclusive minimum: "at least 1,000", ">= 1000", "1,000 or more",
  "exceeds 999", "> 999" -> 1000. "Greater than 1,000" -> 1001.
- Min usage fee: "less than 400 kWh" -> `up_to_kwh = 400`.
- Rates printed in $/kWh ($0.0489) -> cents (4.89). Seen on AE Texas, Atlantex, Ranchero, SoFed.
- A $0.00 or "N/A" line means no rule.
- A bill credit is never an energy tier.
- "Plan requires autopay to enroll" is eligibility, not a pricing rule.

---

## 5. What real labels look like (84 Oncor labels reviewed, all 39 providers)

| Piece | Plans |
|---|---|
| Core formula only (one tier, no rules) | 39 |
| Autopay credit | 15 (Octopus; Rhythm and Energy Texas also require paperless) |
| Usage bill credit | 12 (2 with stacked credits: Constellation $35 at 1,000 + $15 at 2,000) |
| Autopay fee when not enrolled | 7 (Direct Energy, Revolution, Infuse) |
| Processing fee | 5 (Octopus: "Credit Card Processing Fee: 2% per transaction") |
| Eligibility requirement | 4 (CleanSky: autopay; Varsity: autopay + paperless) |
| Minimum usage fee | 3 (Amigo, Just Energy, Tara: $4.99 below 400 kWh) |
| One-time mandatory fee | 3 ($49.99 bundles: Just Energy, Tara, Amigo) |
| One-time claim-required credits | 3 (SmartEnergy: $100 at start + $100 after month 6) |
| Multi-tier energy charge | 1 (Texans Choice: 0¢ up to 1,000 kWh, 14¢ above, $135 base) |

Never seen: credit with an upper limit, multiple non-zero tiers, whole-bill tiered rates.

### Label quirks
- Rules can be outside the pricing table: footnotes, "other fees" (min usage fees, autopay fees,
  eligibility, processing fees).
- Use the residential section only (Spark also has small-commercial tables).
- PTC plan names and summary text are hints only; the label decides.
  (AP G&E's "for the next 3 months" just means the 3-month contract.)
- Some PDFs lose letters when text is extracted (AE Texas, Atlantex), so the PDF itself is sent to
  the LLM. One English listing links to a Spanish label (Octopus Octo Simple 14).
- Some PDFs are AES-encrypted with an empty password (seen Dec 2026: 3 Direct Energy, 1 Cirro,
  1 Discount Power). They open for anyone, but `pypdf` needs the `cryptography` package to read
  them; without it the quote check can't see their text.
- A label with only a base charge and an energy charge, no delivery lines and no pass-through
  statement, has delivery bundled (TriEagle Simple Savings 12: $4.95 + 14.7¢ reproduces its printed
  prices). Every pass-through label seen says so in words.
- Octopus labels print Oncor's per-kWh charge as 6.97¢ where 109 other labels print 6.8673¢.
  Octopus plans are billed at 6.97¢.
- Spark and Texans Choice labels also print small-commercial price rows and delivery charges.
- Boundary rounding is common: values like x.x499 round down on the label.
- A $5 autopay credit larger than the $4.06 TDU fixed charge makes the average price rise with
  usage (Octopus, Rhythm, Energy Texas). Don't infer tiers from the three prices.
- Known conflict: Spark Sure Saver 12 says the $100 credit applies when usage is "greater than
  1,000 kWh" (-> 1001), but its printed 1,000 kWh price includes the credit. Fails validation;
  lands in extraction_failures.
- Known export mismatch (Nov 28 export vs Nov 29-30 labels): Amigo Power Perks 12, Just Energy Smart
  Choice 12, Tara Value Choice 12 were exactly 1.5¢ higher in the export. Likely a rate change
  between pulls; daily same-time pulls should avoid it.

### Brand families (same legal entity on the label)
| Entity | Brands |
|---|---|
| U.S. Retailers LLC | Cirro Energy, Discount Power |
| Value Based Brands LLC | Express Energy, Veteran Energy |
| Retail Energy Solutions LLC | Companion Energy, Frontier Utilities |
| Rhythm Ops LLC | Rhythm, Energy Texas |
| Southern Federal Power LLC | SoFed, Ranchero Power |

Shared templates (often identical prices): Reliant / Direct Energy / Green Mountain; Spark / Texans
Choice; Just Energy / Amigo / Tara; Revolution / Infuse; AE Texas / Atlantex; Gexa with Frontier /
Companion. Identical numbers across brands are a free consistency check.

---

## 6. The daily pipeline

`run_daily.py` runs steps 1-6 and logs counts. Any failure for one plan never stops the others;
failed plans go to `extraction_failures` with the step and reasons.

1. **ptc.py:** download the PTC CSV; filter `[TduCompanyName] == "ONCOR ELECTRIC DELIVERY COMPANY"`,
   `[Language] == "English"`, `[RateType] == "Fixed"`, `[PrePaid] == "False"`,
   `[TimeOfUse] == "False"`. Export prices are $/kWh (0.1450) -> converted to cents. The export ends
   with an `END OF FILE` row. Dedupe on (utility, provider, plan, term). Zero plans stops the run.
   About 145 plans after filtering (of ~1,900 rows). Green Mountain's rows are dropped here
   (`EXCLUDED_PROVIDERS`): its label links redirect to `signup.greenmountainenergy.com`, which
   never answers, so none of its plans can be checked. The page's footer says so.
2. **efl_download.py:** download each EFL. Must start with `%PDF`. One retry on timeouts and 5xx,
   none on 4xx. Servers that only support the old TLS renegotiation handshake (webs.amigoenergy.com,
   webs.taraenergy.com) are retried with that handshake allowed; certificates are still verified.
   When the link returns a web page instead of a PDF, **browser.py** opens it in headless Chromium
   (Playwright) as a visitor would: it takes the PDF the page itself loads (Express, Veteran,
   TriEagle: 7 plans), or else prints the page to PDF (Octopus: 5 plans). A printed page with almost
   no text is a download failure. The browser is not used for timeouts or HTTP errors.
   As of Dec 1, 2026, every label outside Green Mountain downloads (145 plans). The Gexa /
   Companion / Frontier viewer links now return real PDFs.
3. **extract.py + prompt.py:** send the PDF to Claude with structured outputs
   (`output_format=ExtractedPlan`). Then `check_structure`: tiers valid, listed TDU has values,
   no duplicate credit thresholds, all three printed prices present, and no wrong signs or
   impossible values (negative rates or credits, a percent fee above 25, and so on).
   Then **quotes.py** `check_quotes`, for the rules the price check can't see (below): each must have
   a `source_quote`, the quote must be in the PDF's text, and the rule's numbers must be in the
   quote. Problems are carried to step 5 as a flag. The run logs tokens used and approximate cost.
4. **tdu.py:** listed -> the label's values; bundled -> 0, 0; omitted -> today's reference.
   Reference = most common listed pair, if on >= 80% of listed labels and >= 5 of them. No consensus
   -> omitted plans fail (no fallback to old values). Code does this, not the LLM.
5. **validate.py:** three sources at 500/1,000/2,000 kWh: calculated (label method), label-printed
   (LLM-read), export (no LLM). Tolerance = half a unit of the last printed decimal (14.5 -> ±0.05).
   | Agrees | Result |
   |---|---|
   | all three | passed |
   | calculated + label, not export | pass_flagged (export stale) |
   | calculated + export, not label | pass_flagged (printed prices misread) |
   | label + export only, or nothing | fail |

   A plan that passes but has quote problems from step 3 is stored as pass_flagged with those
   problems as its reasons.

   **What the price check can't see.** It only catches an error that moves one of the three printed
   prices. These pass it (pinned in `tests/test_validate.py`): a credit threshold wrong but on the
   same side of 500 / 1,000 / 2,000 (1,000 read as 600); a minimum usage fee missed or invented; a
   processing fee invented; a claim-required credit invented; a one-time amount and its spread both
   scaled. The quote check covers the invented and misread ones. A rule missed entirely, or a wrong
   `claim_required` flag, is only caught by the eval set (`evals/`). The formula and the printed
   prices also come from the same LLM call, so only the export is a fully independent source.
6. **store.py:** one transaction: `DELETE FROM plans`, insert today's passed/flagged plans, insert
   failures. Error -> rollback, yesterday's plans stay. Zero passing plans -> refuse to run.

**Storage:** queried fields are columns; the full `ExtractedPlan` is the `extracted` JSONB column
(read back with `ExtractedPlan.model_validate`). JSONB because the plan is always read whole by the
pricing code and the rule lists vary in length. Normalize only if SQL analytics are needed.

**Reference values:** Oncor $4.06/month + 6.8673¢/kWh (70 labels, Oct-Nov 2026). AEP Texas Central
$3.24 + 5.6898¢ (one label).

---

## 7. Decisions log

| Decision | Why |
|---|---|
| Best = lowest total cost over the user's timeframe | What the customer actually pays |
| PTC export as the plan source (no scraping provider sites) | Official, complete, daily |
| Send the PDF to the LLM, not extracted text | Text extraction garbles some labels |
| LLM extracts and classifies; code resolves TDU, validates, decides | Deterministic where possible |
| Validate before insert, against two independent sources | Catches misreads without manual review |
| Daily full re-pull, delete + reinsert | Simple for v1; no change detection needed |
| No carry-forward of yesterday's plans | Stale prices are worse than a missing plan; fix the process instead |
| No day-over-day count check | Not needed for v1; zero-plan guards kept |
| No fallback to yesterday's TDU reference | Same reason as no carry-forward |
| Postgres, JSONB for rules | Plan read whole; schema still evolving |
| Credit tiers + `additive` flag; min fee as a separate rule | Covers every label seen |
| Spark-type wording/price conflicts fail validation | Reviewed by hand from extraction_failures |
| Quote check flags, doesn't fail (Dec 2026) | Measured Dec 1, 2026: no false alarms on about 47 plans with rules it covers, over three runs. Could become a hard fail; not changed yet |
| Real bills use each label's own delivery charges (Dec 2, 2026; replaces "today's rate for every pass-through plan") | The label is the source of truth, so Octopus is billed at the 6.97¢ it prints. An out-of-date label (GoodEnergy 24) then looks cheaper than it is; a warning beside the price covers that |
| Green Mountain is left out, and the page says so (Dec 2, 2026) | Its label links don't open, so its plans can never be checked. Dropping them in step 1 also saves about 5 minutes of timeouts a run |
| Eval set of hand-labelled labels, separate from validation (Dec 2026) | Validation can't see every rule; this measures extraction field by field |
| DB tests run by default against `plan_analyzer_test` (Dec 2026) | Skipped tests verify nothing |
| Labels that are web pages are fetched with a headless browser (Dec 2026) | 12 of 150 plans, including all of Octopus. Only the public link is opened; no provider back-end is called directly |
| No-delivery-lines labels are "bundled", stated in the prompt with an example (Dec 2026) | TriEagle was read as "omitted" and failed the price check |
| FastAPI + React, not Django or server-rendered pages (Dec 2026) | Two endpoints, no accounts; FastAPI reuses the pydantic models. Django was considered and dropped as more than this needs |
| The usage file is sent to the API and never stored or logged (Dec 2026) | One file reader (Python). Reading it in the browser would keep it off the wire but need a second reader |
| The API serves the built page (Dec 2026) | One service, one address, no cross-site setup |
| The browser step retries once (Dec 2026) | A label page printed blank once in 15 tries in the job container |

---

## 8. Display fields (shown, not ranked)

Contract term; what happens after it; cancellation fee (none / flat $50-300 / $15-20 per month
remaining / $175 per meter; waived on move); renewable % (don't compare "statewide average" across
labels, it varies); eligibility requirements; bundled services (Constellation A/C Protect);
enrollment restrictions; other fees (e.g. $29.95 product change fee, Think); label issue date;
each rule's `source_quote` for auditing.

---

## 9. Open questions and future work

- Does Octopus's 2% card fee apply to autopay payments? Assumed yes (overstating savings is worse).
- Live runs, Dec 1, 2026 (three, last one with the final code): 150 plans in the export -> 140 passed,
  4 flagged, 6 failed. About $3.10 and 11 minutes a run; 0 extraction failures. Failed: 5 Green
  Mountain downloads (now excluded), and Spark Sure Saver 12 (label contradicts itself). Flagged, export differs from
  the label: Just Energy Smart Choice 12, Amigo Power Perks 12, Tara Value Choice 12 (export 1.5¢
  higher) and GoodEnergy 24 (label still prints an old Oncor rate, 6.0295¢).
- Between two runs of the same labels, no bill field changed on any of 143 plans. `issue_date`
  (display only) came and went on 5.
- Decide whether the quote check should fail a plan rather than flag it (see decisions log).
- GoodEnergy 24's label prints an old delivery rate and is billed at it (see section 3). If more
  labels go out of date after an Oncor rate change, revisit billing at the label's numbers.
- If Green Mountain's label links start working, remove it from `EXCLUDED_PROVIDERS` in
  `pipeline/ptc.py` and from the footer in `frontend/src/App.tsx`.
- `extraction_failures` keeps every run's rows (the API counts only the latest run's). Nothing prunes it.
- Not deployed. `render.yaml` is a draft that has never been applied. Before going public: see the
  checklist in `docs/DEPLOY.md` (read-only database user, proxy headers for the rate limit).
- The rate limit is counted in memory per web instance: fine for one instance only.
- Have a person check the eval truth files (`evals/truth/`), then grow the set.
- Toggle + warning for claim-required credits.
- Eligibility filtering (autopay-required plans when the user doesn't use autopay).
- More TDUs (CenterPoint, AEP, TNMP), more plan types.
- Customer side, later: per-bill breakdown by component, credit near-miss warnings ("you miss the
  1,000 kWh credit in 6 of 12 months").
- Bundled-delivery plans (Texans Choice, TriEagle): what happens if Oncor's charges change?
- Octopus prices by ERCOT load zone (LZ_NORTH): do any Oncor addresses fall outside it?
