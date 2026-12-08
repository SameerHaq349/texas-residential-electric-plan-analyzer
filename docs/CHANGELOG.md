# Change log

What changed in this build, in order, from the first file to the first run of the daily job.

**How this was made.** Nothing was committed while the work was done, so git has no history. This log
was rebuilt on 2026-12-03 from the saved transcript of the working session: every file write and edit
in it was replayed, in order, into an empty folder, and each file was saved whenever it changed.

**How far to trust it.** For 26 of the 27 source files the replay ends at exactly the file in the
repository, so their intermediate versions are reliable. That includes the prompt, the models, the
calculation, the spec and the project instructions. One test file (`tests/test_ptc.py`) ends one line
away. Files produced by running a program are not in the replay: the 145 hand-typed label facts, the
readers' answers, the evals, the eval runs and the reports.

**The same history is in git.** The rebuilt versions were committed on 2026-12-03, one commit per
change, each dated when the change was made and marked as rebuilt. `git log --follow -p <file>` shows
every version of a file. The data and settings that have no earlier versions were added in separate
commits at the end, dated when they were committed.

Times are US Central. "The owner" is the person the build is for; "Claude" is the assistant doing the work.

## 1. Timeline: each decision and what it changed

### Dec 2, evening: setting up, Steps 1 to 3

| When | What happened | Who decided | What changed |
|---|---|---|---|
| 8:24 pm | The owner's instructions saved word for word as the spec. Rule set: do not look at the old build on the `test` branch. | Owner (had rejected a plan that leaned on the old build) | `docs/SPEC.md`, `CLAUDE.md` created |
| 8:33 pm | **Step 1.** The bill calculation written and checked against the 145 labels: 144 reproduce their printed prices. Spark Sure Saver 12 does not (its wording says "greater than 1,000 kWh" but its printed price at 1,000 kWh includes the credit). | Claude | `calculation.py` v1, `analysis/validate_labels.py`, `analysis/efl-findings.md`, tests |
| 8:44 pm | A label like Spark's is not settled by code: it goes to a table for a person to review. | Owner | Spec decision; the review table follows in Step 2 |
| 8:44 pm | Label delivery numbers are used only to check that label; bills use one current Oncor rate. | Claude proposed, owner accepted | Spec decision; `calculation.py` v2 |
| 8:44 pm | Shopper defaults: on autopay, credits claimed, with a disclaimer in the UI where that changes a plan. | Owner | Spec decision |
| 8:44 pm | `MonthlyData.csv` (personal usage file) kept out of git. | Owner | `.gitignore` |
| 8:47 pm | **Step 2.** The pydantic models written; the calculation rewritten to take them. | Claude | `models.py` v1, `calculation.py` v2 |
| 8:55 pm | Keep the label's own wording on every rule. Claude had proposed no free text, because three eval readers would rarely agree on quoted wording; the owner answered with a fourth agent to judge the wording. (Dropped the next day, see 2:09 pm.) | Owner | `models.py` v2 (`label_wording` on every rule) |
| 8:55 pm | Cancellation fee and renewable % come from the Power to Choose file, not the label. | Claude proposed, owner agreed | Spec decision |
| 8:55 pm | No label date stored or shown. | Owner | `models.py` v2 |
| 8:55 pm | English listings only. | Owner | Export filter in Step 3 |
| 8:58 pm | Postgres schema and the code that stores plans. | Claude | `db/schema.sql`, `daily_job/store.py`, `models.py` v3 |
| 9:06 pm | **Step 3.** The daily job: export, label download, prompt, extraction, checks, runner, all tested with the API faked. | Claude | `daily_job/*` first versions, prompt v1 and v2 |

### Dec 3, late morning: the owner's review of Step 3

The owner asked for a look at the old build on three specific points. These decisions came out of that.

| When | What happened | Who decided | What changed |
|---|---|---|---|
| 11:11 am | Label downloads name the project as the client, as the old build did. (Claude's own survey of the links had used a different client name from the job, which hid refused downloads.) | Owner | `daily_job/download.py` v3 |
| 11:11 am | Green Mountain left out: its label links do not work. The UI will say so. | Owner | `daily_job/ptc.py` v2 |
| 11:11 am | Oncor's current rate is the delivery pair on the most labels, and it needs 80% of them. | Owner | `daily_job/run_daily.py` v3 |
| 11:11 am | The utility whose section of a label is read comes from the plan's row, not hard-coded to Oncor. Claude had suggested "use the Oncor section"; the owner disagreed. | Owner | prompt v3, `daily_job/extract.py` v2, `daily_job/run_daily.py` v3 |
| 11:11 am | A failed download is tried once more. | Claude proposed, owner accepted | `daily_job/download.py` v3 |
| 11:11 am | Not taken from the old build: credits that replace each other, flat-dollar payment fees, wording on energy tiers. No label needed them. | Claude proposed, owner agreed | Nothing |
| 11:11 am | The Smart Meter Texas file is a CSV of billing periods, not calendar months. | Owner | Note for Step 7 |
| 11:11 am | Checking label prices against the export's prices: the owner doubted the export was reliable enough and asked for the evidence first. | Owner asked for evidence | Nothing yet |

### Dec 3, early afternoon: export check, delivery wording, the flag

| When | What happened | Who decided | What changed |
|---|---|---|---|
| 1:00 pm | The export price check comes back. Evidence: over three days, 140, 142 and 143 of 144 labels printed exactly the export's prices, and the export was never the wrong one. The owner challenged the GoodEnergy 24 example ("how do we know it's not the other way around"); the arithmetic showed the label was the stale one. | Owner, on the evidence | `daily_job/validate.py` v2 to v4, `daily_job/run_daily.py` v4 |
| 1:00 pm | The delivery pair must also be on at least 5 labels. | Claude, with the export check | `daily_job/run_daily.py` v4 |
| 1:00 pm | The prompt should know the real pass-through wordings and decide from what the label means, not match phrases. | Owner | prompt v4 |
| 1:00 pm | A label that never mentions delivery has none added: "do what the EFL says". Claude had read TriEagle as "delivery included"; the owner checked the label, found no bundling language, and set this rule. | Owner | prompt v4 |
| 1:11 pm | Unhandled cases are flagged for a person, then the model, calculation and prompt are extended. The flag is three fields: yes/no, a reason, and a list of the label's sentences. Claude had proposed one combined list; the owner chose all three. | Owner | `models.py` v4, prompt v5, `daily_job/validate.py` (flag check), `daily_job/run_daily.py` v5 |
| 1:51 pm | The old build's tables dropped and the three new ones created. | Owner | Database (see section 8) |
| 1:51 pm | The independent readers are only for building the evals; the daily job reads each label once. | Owner, confirming | Spec decision |

### Dec 3, mid afternoon: Step 4, the evals

| When | What happened | Who decided | What changed |
|---|---|---|---|
| 2:09 pm | Evals compare only the concrete fields (numbers, yes/no, delivery treatment, flag). Free text is not graded, so no fourth agent. Claude had proposed a judge model for the wording; the owner called that "infinitely regressive". | Owner | Spec decision; `evals/compare.py` |
| 2:12 pm | The guiding aim: everything as deterministic and constrained as possible, every nuance handled in a structured way, one issue at a time. | Owner | Spec decision |
| 2:23 pm | The eval set is not the place to save money: the three readers are Fable 5.2, Opus 5.5 and Sonnet 5.5 at high effort, over all 145 labels. Claude had first proposed cheaper readers. | Owner | `evals/read_labels.py` |
| 2:22 pm | The pipeline's model is decided in Step 5: the cheapest that passes the evals. | Claude proposed, owner accepted | Spec decision |
| 2:25 pm | The readers' instructions, the reader script and the comparison written. | Claude | `evals/reader_prompt.py` v1, `evals/read_labels.py`, `evals/compare.py`, tests |
| 2:34 pm | The reader run ran out of API credit part-way; the script was changed to stop cleanly when that happens. The owner added credit and it finished. | Claude | `evals/read_labels.py` v2 |
| about 3 pm | Result: 139 labels agree on every concrete field, 6 differ only on the flag, no reader differs on any number. | | `evals/expected/`, `evals/report.md` |
| 3:55 pm | The six differing labels settled as Claude recommended. | Owner | `evals/settled.json`, `evals/compare.py` v2 |
| 3:55 pm | A credit that must be claimed is taken as claimed as soon as it becomes available. | Owner | `models.py` v5, prompt v6, readers' instructions v2 |
| 3:55 pm | The price check follows each label's own method; anything the label leaves out of its printed prices is counted only in a shopper's bill. | Owner (already how the calculation worked) | Spec decision |
| 3:55 pm | The old build may be looked at for a specific problem. | Owner | `CLAUDE.md` rule reworded |
| 5:37 pm | The Octopus rule handled in the model: two yes/no values on the autopay credit. The old build had only assumed the answer. | Claude proposed, owner approved | `models.py` v6, `calculation.py` v4, prompt v7, readers' instructions v3 |
| 5:40 pm | The 15 labels with an autopay credit read again by the three readers. All agree; all 145 labels are evals and none is flagged. | Claude | `evals/readings/`, `evals/expected/` |

### Dec 3, evening: Steps 5 and 6

| When | What happened | Who decided | What changed |
|---|---|---|---|
| 6:04 pm | **Step 5.** A script that runs the pipeline's extraction on every eval and scores it. | Claude | `evals/run_evals.py`, `daily_job/extract.py` v3 |
| 6:10 pm | First scores: Haiku 5.5 137 of 145, Sonnet 5.5 144 of 145. Three prompt gaps fixed. | Claude | prompt v8 |
| 6:36 pm | Repeat runs showed one more gap (the underground facilities charge). | Claude | prompt v9 |
| 6:45 pm | And one more ("passed through" with the numbers printed). Haiku 5.5 then got 145 of 145 three times in a row. | Claude | prompt v10 |
| 6:54 pm | The pipeline's model set to Haiku 5.5 at medium effort, under the rule agreed at 2:22 pm. | Rule from the owner | `daily_job/extract.py` v4 |
| 7:16 pm | For values the price check cannot confirm, the evals are trusted for now. The delivery treatment is the model's judgement of what the label means. | Owner | Spec decisions |
| 7:18 pm | **Step 6.** First real run of the daily job: 145 plans, 121 stored, 24 for review (20 of them because four provider sites were down for maintenance). | Owner said to run it | Database |
| 7:45 pm | An eval is a fixed pair of a saved PDF and its model; a live run is never compared with the evals. Claude had made that comparison by hand in the Step 6 report. | Owner | Spec decision, `CLAUDE.md` |

### Open when this log was written

- Add `paperless_required` to the autopay credit, so Energy Texas and Rhythm labels have no rule without a field? (Proposed by Claude.)
- Keep yesterday's stored plan when a label cannot be downloaded today? (Proposed by Claude.)
- Run the daily job again for the 20 plans whose sites were down.
- How a person's review decision is remembered from day to day.
- Whether to check each rule's quoted wording against the PDF's text.
- Whether to commit after every change from here on.

## 2. The extraction prompt, version by version

File: `daily_job/prompt.py`. Ten versions. Versions 7 to 10 are the ones scored in Step 5; their ids
were recomputed from the rebuilt text and match the ids in `evals/results.md`, which confirms the rebuild.


### Version 1: Dec 2, 9:07 pm

The first prompt, written for Step 3 from what Step 1 found on the 145 labels.

First version, 144 lines.

<details><summary>The whole first version</summary>

```python
"""The instructions Claude is given with every label.

They cover what a label is, what the extracted values are used for, the standard rule for each
value, and the layouts and wordings found on the 145 labels analysed in Step 1
(analysis/efl-findings.md). The unit rules here are the same ones written in models.py, which
calculation.py relies on. If one changes, all three change together.
"""

PROMPT = """\
You are reading an Electricity Facts Label (EFL): the one or two page disclosure every Texas retail \
electricity provider must publish for each plan. Your job is to read one label and fill in the \
output model with the values that decide a residential customer's monthly bill.

How the output is used. A program calculates the bill for any monthly usage from your values:

    bill = base charge + energy charge + delivery charges - usage credits + minimum usage fee
           - autopay credit (or + no-autopay fee) + one-time fees - one-time credits + card fee

It first checks your values by recalculating the label's own "average price per kWh" at 500, 1,000 \
and 2,000 kWh and comparing with the printed figures. Nobody reviews your values before they are \
used, so a wrong unit or a threshold that is off by one produces wrong bills for real shoppers. \
Read the whole label, including footnotes and the paragraphs under the price table: fees and \
credits are often described only there.

Report what the label says. Do not adjust a value to make the arithmetic work, and do not guess a \
value the label does not give. If the label's wording and its printed prices seem to disagree, \
follow the wording: the check will catch the disagreement and a person will review the label.

# Standard rules for every value

Rates are cents per kWh. Many labels print cents ("8.79¢ per kWh"). Some print dollars \
("$0.0879 per kWh" or "0.0879 $/kWh"): convert those to 8.79. Keep every digit the label prints \
(6.8673, not 6.87).

Fixed amounts are dollars and always positive. The field name says whether the amount is a fee or \
a credit, so a credit printed as "-$125.00" is stored as 125.

Usage thresholds are whole kWh numbers that the program checks with "usage >= threshold". Convert \
the label's wording to that form:
- "1,000 kWh or more", ">= 1000", "equal or greater than 1000", "meets or exceeds 1,000", \
"at least 1,000" are all 1000.
- "greater than 999", "> 999", "exceeds 999", "above 999" are also 1000.
- "greater than 1,000", "> 1000", "exceeds 1,000", "more than 1,000" are 1001.
- A minimum usage fee stores the usage at which the fee stops: a fee charged for usage \
"less than 400 kWh" or "below 400" is waived at 400; a fee charged for usage "of 999 kWh or less" \
or "up to 999" is waived at 1000.

A line that prints $0.00, 0¢ or N/A is not a rule. Leave it out: no usage credit, no minimum usage \
fee, no fee of any kind for it.

Bill numbers start at 1, the first bill of the contract. Something that happens "after 6 months" \
lands on bill 7.

label_wording is the label's own sentence or line for that rule, copied exactly as printed, \
including its amounts. Copy only the part that states the rule; do not paraphrase or summarise.

# The values

Residential only. Some labels (Spark Energy, Texans Choice) print a second set of prices and \
delivery charges for small commercial customers. Ignore those.

term_months. The contract length in months. It is usually in the "Type of product / Contract term" \
rows; on some labels it appears only in the plan name or heading ("PTC 12 MONTH - POSTPAID").

printed_prices. The table "Average price per kWh" at 500, 1,000 and 2,000 kWh of monthly use, in \
cents. Some labels print whole numbers ("10¢", "12"): store 10.0 and 12.0. If the table is in \
dollars ("$0.143"), convert to cents (14.3).

base_charge_dollars. The provider's own fixed charge per bill, under names such as "Base Charge", \
"Monthly Charge", "Customer Charge" or "Monthly Service Fee". Many labels have no such line: that \
means 0. Do not put the utility's fixed delivery charge here.

energy_tiers. The provider's energy charge per kWh. Almost every label has one rate for all usage: \
one tier, from 0, with no upper limit (to_kwh null). When the rate depends on usage, give one tier \
per band, in order, each starting where the last one ended. A rate that applies only to usage \
above a level is two tiers: "The Energy Charge is only applicable to usage above 1000 kWh" with a \
14¢ rate is 0 to 1000 at 0 cents, then 1000 upward at 14.

Delivery charges are what the utility (TDU or TDSP, here Oncor Electric Delivery) charges to bring \
the power to the home: a fixed amount per bill and a rate per kWh. Labels treat them in one of \
three ways, and delivery_treatment records which:
- "printed": the label prints both numbers, for example "Oncor Electric Delivery Charges: $4.06 \
per billing cycle and 6.8673¢ per kWh". Put them in delivery_fixed_dollars and \
delivery_per_kwh_cents. The per-kWh rate is often printed in dollars ("$0.068673 per kWh"): convert it.
- "passed_through_not_printed": the label says the charges are passed through to the customer \
without mark-up but gives no numbers ("TDU charges passed through as billed"). Leave both fields null.
- "included_in_plan_charges": the label says delivery is already inside the plan's own charges \
("All delivery charges from your TDU are bundled into your Monthly Base Charge and per kWh \
rate"). Such labels may print delivery lines of $0.00. Leave both fields null.

usage_credits. A credit given on every bill where usage reaches a level ("$125 credit when usage \
is >= 1,000 kWh in a billing cycle", "Monthly Bill Credit: $125.00 Per billing cycle > 999 kWh"). \
The credit can carry a brand name ("Smart Choice Credit", "Power Perks Credit"). When a label lists \
two credits with different levels ("Residential Usage Credit 35.00 ... if usage >= 1000kWh" and \
"Additional Residential Usage Credit 15.00 ... if usage >= 2000kWh"), store them as two entries \
exactly as printed. The program adds every credit whose level is reached, so do not combine them.

minimum_usage_fee. A fee charged on bills where usage is below a level ("A Minimum Usage Fee of \
$4.99 will apply to billing cycles less than 400 kWh").

autopay_credit and no_autopay_fee. These are opposites, and a label has at most one of them. \
autopay_credit is money taken off each bill while the customer is on automatic payments ("Autopay \
Discount: $5.00 per billing cycle", "Auto Pay & Paperless Credit: $5.00 per month"). \
no_autopay_fee is money added to each bill when the customer is not on automatic payments \
("You will incur a fee of $5.00 per billing period if you are not enrolled in Autopay", \
"Autopay Breakage Fee: $5.00 per billing cycle if automatic payment is not successful or customer \
opts out").

one_time_fees. A fee charged once during the contract and required by the plan, such as a set-up \
fee at enrollment ("One-time GoodBundle set up and carbon offset purchase: $49.99"). \
label_spread_months records how the label treats it in the average prices: "1/12 of this set up \
cost is included in the average prices above" is 12. If the label does not say a share of the fee \
is in its average prices, use null.

one_time_credits. A credit given once, or a few times at stated points, during the contract, as \
opposed to every bill. Store each payment as its own entry with the bill it lands on. \
must_be_claimed is true when the customer has to do something to receive it (call, email, return \
a form). Example: "A $100 credit will reflect on the first bill after you contact SmartEnergy by \
phone or email to claim the rebate. The second $100 credit will be applied after 6 months and the \
redemption form is received" is two entries of 100, on bills 1 and 7, both claimed.

card_fee. A percentage fee for paying by credit or debit card ("Credit Card Processing Fee: 2% per \
transaction"). Store 2 for 2%.

requires_autopay and requires_paperless. True only when the label says the plan itself requires \
automatic payments, or paperless billing or electronic delivery of documents ("Autopay required", \
"requires enrollment in electronic document delivery and auto-payment", "paperless product"). A \
credit for choosing autopay does not make autopay a requirement.

# What to leave out

These appear on labels and do not belong in any field:
- Early termination or cancellation fees, deposits, late payment fees, disconnection and \
reconnection fees, returned payment fees, and other fees that depend on something going wrong.
- Taxes, and statements such as "The average price per kWh includes the PUC Assessment" or "does \
not include state and local sales tax" that give no rate.
- Optional extras the customer can decline ("JustGreen charge", bundled home-protection services \
with no price).
- Fees mentioned without an amount ("may subject customer to certain fees as described in the \
Terms of Service").
- The renewable content, the provider's contact details and the fixed-rate disclosures.
"""

USER_MESSAGE = "Read the attached Electricity Facts Label and fill in the model."

```

</details>

### Version 2: Dec 2, 9:08 pm

Two statements softened to match the labels: the per-kWh delivery rate is *sometimes* printed in dollars (not often), and a label *usually* has only one of autopay credit and no-autopay fee (not at most one).

```diff
@@ -82,5 +82,5 @@
 - "printed": the label prints both numbers, for example "Oncor Electric Delivery Charges: $4.06 \
 per billing cycle and 6.8673¢ per kWh". Put them in delivery_fixed_dollars and \
-delivery_per_kwh_cents. The per-kWh rate is often printed in dollars ("$0.068673 per kWh"): convert it.
+delivery_per_kwh_cents. The per-kWh rate is sometimes printed in dollars ("$0.068673 per kWh"): convert it.
 - "passed_through_not_printed": the label says the charges are passed through to the customer \
 without mark-up but gives no numbers ("TDU charges passed through as billed"). Leave both fields null.
@@ -99,5 +99,5 @@
 $4.99 will apply to billing cycles less than 400 kWh").
 
-autopay_credit and no_autopay_fee. These are opposites, and a label has at most one of them. \
+autopay_credit and no_autopay_fee. These are opposites, and a label usually has only one of them. \
 autopay_credit is money taken off each bill while the customer is on automatic payments ("Autopay \
 Discount: $5.00 per billing cycle", "Auto Pay & Paperless Credit: $5.00 per month"). \
```

### Version 3: Dec 3, 11:13 am

After the owner's review of Step 3. The utility to read is named in the message instead of being fixed to Oncor (the owner disagreed with "use the Oncor section"). Two lessons from the old build, which the owner accepted: a label listing only a base and energy charge has delivery included, and "price may change if TDU charges change" does not mean pass-through.

```diff
@@ -60,4 +60,8 @@
 delivery charges for small commercial customers. Ignore those.
 
+One utility only. The message with the label names the utility (the delivery company, also called \
+TDU or TDSP) this plan is listed for. Most labels cover a single utility's area. If a label has \
+sections or columns for several utilities, read every value from the named utility's section.
+
 term_months. The contract length in months. It is usually in the "Type of product / Contract term" \
 rows; on some labels it appears only in the plan name or heading ("PTC 12 MONTH - POSTPAID").
@@ -77,5 +81,5 @@
 14¢ rate is 0 to 1000 at 0 cents, then 1000 upward at 14.
 
-Delivery charges are what the utility (TDU or TDSP, here Oncor Electric Delivery) charges to bring \
+Delivery charges are what the utility (for example Oncor Electric Delivery) charges to bring \
 the power to the home: a fixed amount per bill and a rate per kWh. Labels treat them in one of \
 three ways, and delivery_treatment records which:
@@ -85,7 +89,13 @@
 - "passed_through_not_printed": the label says the charges are passed through to the customer \
 without mark-up but gives no numbers ("TDU charges passed through as billed"). Leave both fields null.
-- "included_in_plan_charges": the label says delivery is already inside the plan's own charges \
-("All delivery charges from your TDU are bundled into your Monthly Base Charge and per kWh \
-rate"). Such labels may print delivery lines of $0.00. Leave both fields null.
+- "included_in_plan_charges": delivery is already inside the plan's own charges. Either the label \
+says so ("All delivery charges from your TDU are bundled into your Monthly Base Charge and per kWh \
+rate"; such labels may print delivery lines of $0.00), or its pricing lists only the provider's \
+base charge and energy charge, with no delivery lines and no statement that delivery charges are \
+added or passed through ("Base Charge: Per Month ($) $4.95. Energy Charge: Per kWh (¢) All kWh \
+14.7000¢" and nothing else). Leave both fields null.
+Nearly every label has a general sentence that the price may change "to reflect actual changes in \
+TDU charges". On its own that sentence does not mean delivery is passed through: a label that \
+passes delivery through says so where it lists the charges.
 
 usage_credits. A credit given on every bill where usage reaches a level ("$125 credit when usage \
@@ -142,3 +152,6 @@
 """
 
-USER_MESSAGE = "Read the attached Electricity Facts Label and fill in the model."
+USER_MESSAGE = (
+    "Read the attached Electricity Facts Label and fill in the model. "
+    "This plan is listed for the utility {utility}."
+)
```

### Version 4: Dec 3, 1:04 pm

The delivery section rewritten on the owner's direction: decide from what the label means, with the real pass-through wordings as examples, and a label that never mentions delivery has nothing added (TriEagle).

```diff
@@ -82,20 +82,43 @@
 
 Delivery charges are what the utility (for example Oncor Electric Delivery) charges to bring \
-the power to the home: a fixed amount per bill and a rate per kWh. Labels treat them in one of \
-three ways, and delivery_treatment records which:
+the power to the home: a fixed amount per bill and a rate per kWh. Labels call them TDU charges, \
+TDSP charges, delivery charges, or transmission and distribution charges. Read what the label says \
+about them where it lists its charges, and in the footnotes and paragraphs under the price table, \
+and work out which of three treatments the label uses. Providers word this differently, so decide \
+from what the label means; the quotes below are examples from real labels, not a list to match \
+word for word. delivery_treatment records the answer:
 - "printed": the label prints both numbers, for example "Oncor Electric Delivery Charges: $4.06 \
 per billing cycle and 6.8673¢ per kWh". Put them in delivery_fixed_dollars and \
 delivery_per_kwh_cents. The per-kWh rate is sometimes printed in dollars ("$0.068673 per kWh"): convert it.
-- "passed_through_not_printed": the label says the charges are passed through to the customer \
-without mark-up but gives no numbers ("TDU charges passed through as billed"). Leave both fields null.
-- "included_in_plan_charges": delivery is already inside the plan's own charges. Either the label \
-says so ("All delivery charges from your TDU are bundled into your Monthly Base Charge and per kWh \
-rate"; such labels may print delivery lines of $0.00), or its pricing lists only the provider's \
-base charge and energy charge, with no delivery lines and no statement that delivery charges are \
-added or passed through ("Base Charge: Per Month ($) $4.95. Energy Charge: Per kWh (¢) All kWh \
-14.7000¢" and nothing else). Leave both fields null.
+- "passed_through_not_printed": the label says the customer pays the utility's delivery charges on \
+top of the plan's own charges, but prints no numbers for them. Where the numbers would be, there \
+is a phrase, a placeholder such as "**" or "$--", or a link to a web page with the current \
+charges. Wordings that mean this:
+  - "Monthly TDU Delivery Charges ($): ** TDU charges passed through as billed", with the note \
+"TDU Delivery Charges Per Month and TDU Delivery Charges Per kWh will be passed through to \
+customer as billed from the Transmission and Distribution Utility (TDU)."
+  - "The price you pay each month consists of the Base Charge, Energy Charge and TDSP \
+Pass-Through Charges in effect for your monthly billing cycle", with "Transmission and \
+Distribution Service Provider (TDSP) Delivery Charges will be passed through to the customer as \
+billed from TDSP without mark-up."
+  - "Your monthly electric bill is a combination of the Energy Charge, Base Charge (if \
+applicable), and current transmission and delivery charges of your utility territory", with the \
+delivery lines printed as "$--".
+  - The parts of the price given in a sentence: "(i) a Fixed Energy Charge of 5.62¢ per kWh, (ii) \
+the applicable Transmission and Distribution Service Provider ("TDU") tariff as established by \
+the Public Utility Commission of Texas".
+  Leave both fields null. The program adds the utility's current charges.
+- "included_in_plan_charges": nothing is added for delivery, and the bill is the plan's own \
+charges alone. Two kinds of label get this value, and both leave the two fields null:
+  - The label says delivery is bundled: "All delivery charges from your Transmission and \
+Distribution Service Provider ("TDU") are bundled into your Monthly Base Charge and per kWh \
+rate". Such labels may print delivery lines of $0.00.
+  - The label never mentions delivery charges where it lists its charges. Its pricing is only the \
+provider's base charge and energy charge ("Base Charge: Per Month ($) $4.95. Energy Charge: Per \
+kWh (¢) All kWh 14.7000¢" and nothing else): no delivery lines, and no statement that delivery \
+charges are added or passed through. Do not add a charge the label does not state.
 Nearly every label has a general sentence that the price may change "to reflect actual changes in \
-TDU charges". On its own that sentence does not mean delivery is passed through: a label that \
-passes delivery through says so where it lists the charges.
+TDU charges". That sentence only says the total moves when the utility's charges move. It says \
+nothing about which treatment the label uses, so do not decide from it.
 
 usage_credits. A credit given on every bill where usage reaches a level ("$125 credit when usage \
```

### Version 5: Dec 3, 1:52 pm

The flag section added. The owner chose all three: a yes/no flag, a reason, and a list of the label's sentences for rules that fit no field.

```diff
@@ -161,4 +161,34 @@
 credit for choosing autopay does not make autopay a requirement.
 
+# Flagging a label for a person
+
+Three fields send a label to a person instead of into the calculation. Use them when the fields \
+above cannot hold what the label says. Never bend a value to make a label fit: a flagged label is \
+reviewed and the model is then extended to handle it, which is the outcome we want.
+
+unhandled_rules. The label states a charge, credit or condition that changes what a customer pays \
+on an ordinary bill, and no field above can hold it, or a field can hold only part of it. Copy each \
+such sentence exactly as printed, one entry per rule. Kinds of rule that no field holds, as \
+illustrations: a card fee that is a flat amount ("A $3.95 fee applies to each credit card \
+payment"), since card_fee holds only a percentage; a credit that applies only between two usage \
+levels, since usage_credits hold only a minimum level; a fee for receiving paper bills; an energy \
+rate that changes part-way through the contract. Fill in every field that does fit as usual.
+
+flagged. Set it to true when a person should look at this label before its values are used:
+- whenever unhandled_rules is not empty;
+- when the wording can be read in more than one way that would give different bills, and you had \
+to choose one;
+- when the label states two different things about the same charge, or a part of it that matters \
+for the bill cannot be read;
+- when the label is plainly not what was asked for: it has no section for the named utility, or it \
+is not a residential plan's label.
+
+flag_reason. One or two plain sentences saying why, and where on the label. null when flagged is \
+false.
+
+Most labels need no flag. Do not flag a label because its layout is unusual when every rule fits a \
+field, or for anything listed under "What to leave out" below. Do not flag because the printed \
+average prices seem not to match your values: the program's price check handles that.
+
 # What to leave out
 
```

### Version 6: Dec 3, 3:57 pm

The owner's rule for a credit that must be claimed: taken as claimed as soon as the label allows, and not a reason to flag.

```diff
@@ -151,5 +151,8 @@
 a form). Example: "A $100 credit will reflect on the first bill after you contact SmartEnergy by \
 phone or email to claim the rebate. The second $100 credit will be applied after 6 months and the \
-redemption form is received" is two entries of 100, on bills 1 and 7, both claimed.
+redemption form is received" is two entries of 100, on bills 1 and 7, both claimed. For a credit \
+that must be claimed, the bill is the earliest one it can land on: assume the customer claims it \
+as soon as the label allows. That the real bill depends on when the customer claims is not a \
+reason to flag the label.
 
 card_fee. A percentage fee for paying by credit or debit card ("Credit Card Processing Fee: 2% per \
```

### Version 7: Dec 3, 5:38 pm

The two Octopus conditions on the autopay credit (`card_required`, `first_bill_without_autopay`), approved by the owner. **First version scored in Step 5 (id `42d0333e`): Haiku 5.5 got 137 of 145, Sonnet 5.5 got 144 of 145.**

```diff
@@ -134,5 +134,14 @@
 autopay_credit and no_autopay_fee. These are opposites, and a label usually has only one of them. \
 autopay_credit is money taken off each bill while the customer is on automatic payments ("Autopay \
-Discount: $5.00 per billing cycle", "Auto Pay & Paperless Credit: $5.00 per month"). \
+Discount: $5.00 per billing cycle", "Auto Pay & Paperless Credit: $5.00 per month"). Two yes/no \
+values record conditions some labels put on the credit; both are false when the label does not \
+state them. card_required is true when the credit is kept only while a credit or debit card is \
+registered for autopay ("To maintain this credit on subsequent invoices, a valid credit card or \
+debit card must be registered for autopay"; "bank account routing (ACH) registration is not \
+supported for initial setup"). first_bill_without_autopay is true when every new account gets the \
+credit on its first bill, on autopay or not ("All new accounts will automatically receive this \
+$5.00 credit on their initial invoice as a courtesy grace period"). A label with these conditions \
+that also lists a card fee is fully held by these values and card_fee: the program works out which \
+bills get the credit and the fee, so it is not a reason to flag. \
 no_autopay_fee is money added to each bill when the customer is not on automatic payments \
 ("You will incur a fee of $5.00 per billing period if you are not enrolled in Autopay", \
```

### Version 8: Dec 3, 6:10 pm

Three gaps the first eval runs showed: record the no-autopay fee even on a plan that requires autopay; "all documents come electronically" means paperless is required; printed prices that look wrong are never a reason to flag. **Id `63f78903`: Haiku 5.5 got 145, 144 and 144 of 145.**

```diff
@@ -147,5 +147,7 @@
 ("You will incur a fee of $5.00 per billing period if you are not enrolled in Autopay", \
 "Autopay Breakage Fee: $5.00 per billing cycle if automatic payment is not successful or customer \
-opts out").
+opts out"). Record this fee even when the plan requires autopay, and even when the sentence also \
+mentions a payment that fails or sits in a list of "other fees": it is what a customer who is not \
+on autopay pays every bill, so it is not one of the fees to leave out.
 
 one_time_fees. A fee charged once during the contract and required by the plan, such as a set-up \
@@ -171,5 +173,8 @@
 automatic payments, or paperless billing or electronic delivery of documents ("Autopay required", \
 "requires enrollment in electronic document delivery and auto-payment", "paperless product"). A \
-credit for choosing autopay does not make autopay a requirement.
+label that states documents come electronically, with no paper option, is requiring it: "You will \
+receive all contract documents and all other written communications from us via e-mail, text \
+message or other electronic means" makes requires_paperless true. A credit for choosing autopay \
+does not make autopay a requirement.
 
 # Flagging a label for a person
@@ -200,6 +205,8 @@
 
 Most labels need no flag. Do not flag a label because its layout is unusual when every rule fits a \
-field, or for anything listed under "What to leave out" below. Do not flag because the printed \
-average prices seem not to match your values: the program's price check handles that.
+field, or for anything listed under "What to leave out" below. Printed average prices that seem \
+not to match your values are never a reason to flag, alone or alongside another reason: the \
+program's price check finds that and sends the label to a person. Apply the standard rules for \
+thresholds as written; a threshold the rules settle is not an ambiguity.
 
 # What to leave out
@@ -207,5 +214,6 @@
 These appear on labels and do not belong in any field:
 - Early termination or cancellation fees, deposits, late payment fees, disconnection and \
-reconnection fees, returned payment fees, and other fees that depend on something going wrong.
+reconnection fees, returned payment fees, and other fees that depend on something going wrong. \
+(A fee per bill for not being on autopay is not one of these: it is no_autopay_fee.)
 - Taxes, and statements such as "The average price per kWh includes the PUC Assessment" or "does \
 not include state and local sales tax" that give no rate.
```

### Version 9: Dec 3, 6:36 pm

The city "underground facilities" charge (some addresses, no amount) is left out and is not a reason to flag. **Id `ef1f7427`: Haiku 5.5 got 144, 145 and 145 of 145.**

```diff
@@ -222,4 +222,8 @@
 - Fees mentioned without an amount ("may subject customer to certain fees as described in the \
 Terms of Service").
+- Charges that apply only at some addresses and carry no amount ("Some locations may be subject to \
+a TDSP Underground Facilities and Cost Recovery Charge authorized by their city that is not \
+included in the total average price shown"). These are not unhandled rules and not a reason to \
+flag.
 - The renewable content, the provider's contact details and the fixed-rate disclosures.
 """
```

### Version 10: Dec 3, 6:45 pm

A label that says delivery is "passed through" and prints the numbers is the printed treatment, not two statements. **Id `5014b7ac`: Haiku 5.5 got 145, 145 and 145 of 145. This is today's prompt.**

```diff
@@ -90,5 +90,8 @@
 - "printed": the label prints both numbers, for example "Oncor Electric Delivery Charges: $4.06 \
 per billing cycle and 6.8673¢ per kWh". Put them in delivery_fixed_dollars and \
-delivery_per_kwh_cents. The per-kWh rate is sometimes printed in dollars ("$0.068673 per kWh"): convert it.
+delivery_per_kwh_cents. The per-kWh rate is sometimes printed in dollars ("$0.068673 per kWh"): convert it. \
+Most of these labels also say the charges are "passed through" or billed "at cost". That is the \
+same treatment, not a second statement: when the numbers are printed, the answer is "printed" and \
+there is nothing to flag.
 - "passed_through_not_printed": the label says the customer pays the utility's delivery charges on \
 top of the plan's own charges, but prints no numbers for them. Where the numbers would be, there \
```

## 3. The models, version by version

File: `models.py`. Six versions.


### Version 1: Dec 2, 8:47 pm

The three models for Step 2: what is read off a label, a stored plan, and a plan priced for a shopper.

First version, 199 lines.

### Version 2: Dec 2, 8:56 pm

The owner kept free-text wording (I had proposed none): every rule beyond the basic charges gets `label_wording`. The label's date was removed on the owner's say.

```diff
@@ -1,3 +1,3 @@
-"""The pydantic models. PROPOSAL: waiting for the owner's approval before any table is created.
+"""The pydantic models. Approved by the owner on 2026-12-02; ask before changing them.
 
 Three models, as the spec asks:
@@ -20,4 +20,7 @@
 - A line that prints $0.00 or N/A is not a rule: leave it out.
 - Bill numbers start at 1 (the first bill of the term).
+- Every rule beyond the basic charges carries `label_wording`: the label's own words for it, copied
+  exactly. It is the only free text Claude writes. It is shown to people (review, disclaimers) and
+  never used in a calculation.
 """
 
@@ -66,4 +69,5 @@
     )
     amount_dollars: float = Field(description="Dollars taken off the bill, as a positive number.")
+    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")
 
 
@@ -73,4 +77,5 @@
     )
     amount_dollars: float = Field(description="Dollars added to the bill, as a positive number.")
+    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")
 
 
@@ -82,4 +87,5 @@
         "(12). null if the label does not include the fee in its average prices."
     )
+    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")
 
 
@@ -88,4 +94,20 @@
     bill_number: int = Field(description="The bill it lands on. 'After 6 months' is bill 7.")
     must_be_claimed: bool = Field(description="True when the customer has to ask for it (call, email or send a form).")
+    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")
+
+
+class AutopayCredit(BaseModel):
+    amount_dollars: float = Field(description="Dollars taken off each bill while on autopay, as a positive number.")
+    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")
+
+
+class NoAutopayFee(BaseModel):
+    amount_dollars: float = Field(description="Dollars added to each bill while NOT on autopay, as a positive number.")
+    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")
+
+
+class CardFee(BaseModel):
+    percent: float = Field(description="Fee for paying by card, as a percent of the bill: 2 for 2%.")
+    label_wording: str = Field(description="The label's own words for this rule, copied exactly.")
 
 
@@ -99,5 +121,4 @@
 
     term_months: int = Field(description="Contract term in months, as printed on the label.")
-    label_date: date | None = Field(description="The label's date or issue date. null if none is printed.")
     printed_prices: AveragePrices = Field(description="The label's average price per kWh, in cents, at 500/1000/2000.")
 
@@ -112,11 +133,11 @@
     minimum_usage_fee: MinimumUsageFee | None = Field(description="null if none, or if the fee printed is $0.")
 
-    autopay_credit_dollars: float = Field(description="Credit per bill for being on autopay. 0 if none.")
-    no_autopay_fee_dollars: float = Field(description="Fee per bill for NOT being on autopay. 0 if none.")
+    autopay_credit: AutopayCredit | None = Field(description="Credit per bill for being on autopay. null if none.")
+    no_autopay_fee: NoAutopayFee | None = Field(description="Fee per bill for NOT being on autopay. null if none.")
 
     one_time_fees: list[OneTimeFee] = Field(description="Fees charged once in the term. Empty if none.")
     one_time_credits: list[OneTimeCredit] = Field(description="Credits given once in the term. Empty if none.")
 
-    card_fee_percent: float = Field(description="Fee for paying by card, as a percent of the bill (2 for 2%). 0 if none.")
+    card_fee: CardFee | None = Field(description="Fee for paying by card. null if none.")
 
     requires_autopay: bool = Field(description="True when the label says the plan requires autopay.")
```

### Version 3: Dec 2, 8:58 pm

The export row became its own model (`PtcRow`), and a plan that fails along the way got a model for the review table (`PlanForReview`, `ReviewStage`).

```diff
@@ -6,5 +6,6 @@
    fill in, and the only model Claude sees.
 2. `Plan`: one stored plan. The Power to Choose row + the `LabelExtraction` + the price check.
-   It goes into Postgres and comes back out as the same model.
+   It goes into Postgres and comes back out as the same model. A plan that fails along the way is
+   stored as a `PlanForReview` instead.
 3. `PlanResult`: a plan with the costs calculated for one shopper. This is what the API sends the UI.
 
@@ -158,8 +159,7 @@
 
 
-class Plan(BaseModel):
-    """One plan as stored in Postgres."""
-
-    # From the Power to Choose export (column names in brackets)
+class PtcRow(BaseModel):
+    """One row of the Power to Choose export, after filtering. Column names are in brackets."""
+
     ptc_id: str  # [idKey]
     utility: str  # [TduCompanyName]
@@ -173,10 +173,28 @@
     ptc_prices: AveragePrices  # [kwh500] [kwh1000] [kwh2000], converted from dollars to cents
 
-    # From the label
+
+class Plan(PtcRow):
+    """One plan as stored in the `plans` table: the export row, what the label says, and the check."""
+
     label: LabelExtraction
-
-    # From the daily job
     price_check: PriceCheck
     extracted_at: datetime
+
+
+class ReviewStage(StrEnum):
+    """Where in the daily job a plan stopped."""
+
+    DOWNLOAD = "download"  # the label could not be downloaded
+    EXTRACTION = "extraction"  # Claude's answer could not be read into LabelExtraction
+    VALIDATION = "validation"  # the values are inconsistent, or the price check failed
+
+
+class PlanForReview(PtcRow):
+    """A plan the daily job could not store, kept in `plans_for_review` for a person to look at."""
+
+    stage: ReviewStage
+    reasons: list[str]
+    label: LabelExtraction | None  # what was extracted, when it got that far
+    price_check: PriceCheck | None
 
 
```

### Version 4: Dec 3, 1:52 pm

The three flag fields (`flagged`, `flag_reason`, `unhandled_rules`), chosen by the owner.

```diff
@@ -1,3 +1,4 @@
 """The pydantic models. Approved by the owner on 2026-12-02; ask before changing them.
+(The three flag fields at the end of `LabelExtraction` were added on the owner's say, 2026-12-03.)
 
 Three models, as the spec asks:
@@ -22,6 +23,8 @@
 - Bill numbers start at 1 (the first bill of the term).
 - Every rule beyond the basic charges carries `label_wording`: the label's own words for it, copied
-  exactly. It is the only free text Claude writes. It is shown to people (review, disclaimers) and
-  never used in a calculation.
+  exactly. It is shown to people (review, disclaimers) and never used in a calculation.
+- A label the model cannot fully hold is flagged, not forced to fit: `flagged`, `flag_reason` and
+  `unhandled_rules`. A flagged label goes to the review table and is never priced. Together with
+  `label_wording`, these are the only free text Claude writes.
 """
 
@@ -144,4 +147,10 @@
     requires_autopay: bool = Field(description="True when the label says the plan requires autopay.")
     requires_paperless: bool = Field(description="True when the label says the plan requires paperless billing.")
+
+    flagged: bool = Field(description="True when a person should review this label before its values are used.")
+    flag_reason: str | None = Field(description="Why it is flagged, in one or two plain sentences. null if not flagged.")
+    unhandled_rules: list[str] = Field(
+        description="Sentences copied exactly from the label for rules that change the bill and fit no field. Empty if none."
+    )
 
 
@@ -187,5 +196,5 @@
     DOWNLOAD = "download"  # the label could not be downloaded
     EXTRACTION = "extraction"  # Claude's answer could not be read into LabelExtraction
-    VALIDATION = "validation"  # the values are inconsistent, or the price check failed
+    VALIDATION = "validation"  # the label is flagged, its values are inconsistent, or a price check failed
 
 
```

### Version 5: Dec 3, 3:57 pm

The bill number of a credit that must be claimed is the earliest bill it can land on (the owner's rule).

```diff
@@ -1,4 +1,5 @@
 """The pydantic models. Approved by the owner on 2026-12-02; ask before changing them.
-(The three flag fields at the end of `LabelExtraction` were added on the owner's say, 2026-12-03.)
+(The three flag fields at the end of `LabelExtraction` were added on the owner's say, 2026-12-03.
+The same day the owner set the rule for a claimed credit's bill number: claimed as soon as it can be.)
 
 Three models, as the spec asks:
@@ -96,5 +97,8 @@
 class OneTimeCredit(BaseModel):
     amount_dollars: float = Field(description="The whole credit in dollars, as a positive number.")
-    bill_number: int = Field(description="The bill it lands on. 'After 6 months' is bill 7.")
+    bill_number: int = Field(
+        description="The bill it lands on. 'After 6 months' is bill 7. For a credit that must be claimed: the "
+        "earliest bill it can land on, as if the customer claims it as soon as the label allows."
+    )
     must_be_claimed: bool = Field(description="True when the customer has to ask for it (call, email or send a form).")
     label_wording: str = Field(description="The label's own words for this rule, copied exactly.")
```

### Version 6: Dec 3, 5:38 pm

`card_required` and `first_bill_without_autopay` on the autopay credit, for Octopus (approved by the owner).

```diff
@@ -1,5 +1,6 @@
 """The pydantic models. Approved by the owner on 2026-12-02; ask before changing them.
 (The three flag fields at the end of `LabelExtraction` were added on the owner's say, 2026-12-03.
-The same day the owner set the rule for a claimed credit's bill number: claimed as soon as it can be.)
+The same day the owner set the rule for a claimed credit's bill number: claimed as soon as it can be,
+and approved `card_required` and `first_bill_without_autopay` on `AutopayCredit` for the Octopus labels.)
 
 Three models, as the spec asks:
@@ -107,4 +108,12 @@
 class AutopayCredit(BaseModel):
     amount_dollars: float = Field(description="Dollars taken off each bill while on autopay, as a positive number.")
+    card_required: bool = Field(
+        description="True when the label says the credit is kept only while a credit or debit card is registered "
+        "for autopay (a bank account does not count). False when the label does not say so."
+    )
+    first_bill_without_autopay: bool = Field(
+        description="True when the label says every new account gets the credit on its first bill, on autopay or "
+        "not. False when the label does not say so."
+    )
     label_wording: str = Field(description="The label's own words for this rule, copied exactly.")
 
```

## 4. The bill calculation, version by version

File: `calculation.py`. Four versions.


### Version 1: Dec 2, 8:33 pm

Step 1: the calculation written against the hand-typed facts of the 145 labels. It reproduced the printed prices of 144.

First version, 192 lines.

### Version 2: Dec 2, 8:47 pm

Step 2: rewritten to take the pydantic models. The Step 1 table was re-run and came out the same.

Rewritten (192 lines before, 191 after); the diff is too long to be useful here.

### Version 3: Dec 2, 8:56 pm

Follows the model change that gave the autopay credit, no-autopay fee and card fee their own small models with wording.

```diff
@@ -79,6 +79,6 @@
     """Dollars added to a bill for autopay: a credit (negative) when on it, a fee when not."""
     if on_autopay:
-        return -label.autopay_credit_dollars
-    return label.no_autopay_fee_dollars
+        return -label.autopay_credit.amount_dollars if label.autopay_credit else 0.0
+    return label.no_autopay_fee.amount_dollars if label.no_autopay_fee else 0.0
 
 
@@ -186,6 +186,6 @@
         else:
             carried_credit = 0.0
-        if shopper.pays_by_card:
-            amount += amount * label.card_fee_percent / 100
+        if shopper.pays_by_card and label.card_fee:
+            amount += amount * label.card_fee.percent / 100
         bills.append(amount)
     return bills
```

### Version 4: Dec 3, 5:38 pm

The Octopus rule: who gets the autopay credit on which bill. The price check keeps assuming the credit on every bill, as the labels do.

```diff
@@ -15,4 +15,5 @@
 
 from models import (
+    AutopayCredit,
     AveragePrices,
     DeliveryCharges,
@@ -76,9 +77,26 @@
 
 
-def autopay_amount(label: LabelExtraction, on_autopay: bool) -> float:
-    """Dollars added to a bill for autopay: a credit (negative) when on it, a fee when not."""
-    if on_autopay:
-        return -label.autopay_credit.amount_dollars if label.autopay_credit else 0.0
-    return label.no_autopay_fee.amount_dollars if label.no_autopay_fee else 0.0
+def gets_autopay_credit(credit: AutopayCredit, bill_number: int, shopper: Shopper) -> bool:
+    """Whether the shopper gets the autopay credit on this bill.
+
+    Two conditions some labels add (Octopus): every new account gets the credit on the first bill,
+    and from then on it needs a card on autopay, not a bank account.
+    """
+    if bill_number == 1 and credit.first_bill_without_autopay:
+        return True
+    if not shopper.on_autopay:
+        return False
+    return shopper.pays_by_card or not credit.card_required
+
+
+def autopay_amount(label: LabelExtraction, bill_number: int, shopper: Shopper) -> float:
+    """Dollars added to a bill for autopay: a credit (negative) when the shopper gets it, and a fee
+    when the label charges one for not being on autopay."""
+    amount = 0.0
+    if label.autopay_credit and gets_autopay_credit(label.autopay_credit, bill_number, shopper):
+        amount -= label.autopay_credit.amount_dollars
+    if label.no_autopay_fee and not shopper.on_autopay:
+        amount += label.no_autopay_fee.amount_dollars
+    return amount
 
 
@@ -118,10 +136,13 @@
 
     What the labels do, found by reproducing the printed prices of 145 labels:
-    - they assume the shopper is on autopay (autopay credits are in, no-autopay fees are out);
+    - they assume the shopper gets the autopay credit on every bill (autopay credits are in,
+      no-autopay fees are out);
     - a one-time fee is spread over the number of months the label states;
     - one-time credits and card fees are left out.
     """
     delivery = delivery_for_label_check(label, current_delivery)
-    dollars = usage_charges(label, delivery, kwh) + autopay_amount(label, on_autopay=True)
+    dollars = usage_charges(label, delivery, kwh)
+    if label.autopay_credit:
+        dollars -= label.autopay_credit.amount_dollars
     for fee in label.one_time_fees:
         if fee.label_spread_months:
@@ -177,5 +198,5 @@
         amount = (
             usage_charges(label, delivery, kwh)
-            + autopay_amount(label, shopper.on_autopay)
+            + autopay_amount(label, bill_number, shopper)
             + one_time_amount(label, bill_number, shopper.claims_credits)
             + carried_credit
```

## 5. The readers' instructions (used only to build the evals)

File: `evals/reader_prompt.py`. Three versions.


### Version 1: Dec 3, 2:25 pm

Written for Step 4: the model, the unit rules and a short definition of each field, with no provider examples, so the evals are not the pipeline agreeing with itself.

First version, 108 lines.

### Version 2: Dec 3, 3:57 pm

The claimed-credit rule, the same day it went into the pipeline prompt.

```diff
@@ -78,5 +78,8 @@
 
 one_time_credits: a credit given once, or at stated points, in the contract. One entry per \
-payment, with the bill it lands on. must_be_claimed is true when the customer has to ask for it.
+payment, with the bill it lands on. must_be_claimed is true when the customer has to ask for it. \
+For a credit that must be claimed, the bill is the earliest one it can land on, as if the customer \
+claims it as soon as the label allows; that the bill depends on when they claim is not a reason to \
+flag.
 
 card_fee: a fee for paying by credit or debit card, as a percent of the payment (2 for 2%).
```

### Version 3: Dec 3, 5:38 pm

The two Octopus conditions on the autopay credit.

```diff
@@ -69,5 +69,11 @@
 at which the fee stops: "less than 400 kWh" is 400, "999 kWh or less" is 1000.
 
-autopay_credit: money taken off each bill while the customer is on automatic payments.
+autopay_credit: money taken off each bill while the customer is on automatic payments. \
+card_required is true when the label says the credit is kept only while a credit or debit card \
+(not a bank account) is registered for automatic payments. first_bill_without_autopay is true when \
+the label says every new account gets the credit on its first bill whether or not it is on \
+automatic payments. Both are false when the label does not say so. A label that sets these \
+conditions and also lists a card fee is held by these values and card_fee together; that is not a \
+reason to flag.
 
 no_autopay_fee: money added to each bill when the customer is not on automatic payments.
```

## 6. The daily job's code, version by version


## 6.1 The call to Claude: `daily_job/extract.py`


#### Version 1: Dec 2, 9:07 pm

Step 3: sends the PDF and the prompt, gets the model back. Opus 5.5 at medium effort as the starting setting.

First version, 69 lines.

#### Version 2: Dec 3, 11:13 am

The plan's utility is passed in and named in the message.

```diff
@@ -28,5 +28,7 @@
 
 
-def extract_label(client: anthropic.Anthropic, pdf: bytes) -> LabelExtraction:
+def extract_label(client: anthropic.Anthropic, pdf: bytes, utility: str) -> LabelExtraction:
+    """`utility` is the plan's utility as Power to Choose names it. A label that covers several
+    utilities' areas is read for that one."""
     try:
         response = client.messages.parse(
@@ -49,5 +51,5 @@
                             },
                         },
-                        {"type": "text", "text": USER_MESSAGE},
+                        {"type": "text", "text": USER_MESSAGE.format(utility=utility)},
                     ],
                 }
```

#### Version 3: Dec 3, 6:04 pm

Step 5: the request moved into `ask_claude`, which takes a model and effort, so the evals can try other models.

```diff
@@ -31,9 +31,15 @@
     """`utility` is the plan's utility as Power to Choose names it. A label that covers several
     utilities' areas is read for that one."""
+    return ask_claude(client, pdf, utility).parsed_output
+
+
+def ask_claude(client: anthropic.Anthropic, pdf: bytes, utility: str, model: str = MODEL, effort: str = EFFORT):
+    """Send one label and return Claude's whole response: the filled-in model is in
+    `.parsed_output`, the token counts in `.usage`. The evals call this to try other models."""
     try:
         response = client.messages.parse(
-            model=MODEL,
+            model=model,
             max_tokens=MAX_TOKENS,
-            output_config={"effort": EFFORT},
+            output_config={"effort": effort},
             output_format=LabelExtraction,
             # The prompt is the same for every label, so it is marked for caching.
@@ -69,3 +75,3 @@
     if response.parsed_output is None:
         raise ExtractionError("the answer did not contain the model")
-    return response.parsed_output
+    return response
```

#### Version 4: Dec 3, 6:54 pm

Step 5 result: the model set to Haiku 5.5.

```diff
@@ -14,6 +14,8 @@
 from models import LabelExtraction
 
-MODEL = "claude-opus-5-5"
-EFFORT = "medium"  # how hard the model thinks: low, medium, high, xhigh or max. Step 5's evals decide.
+# Chosen in Step 5: the cheapest model that got every eval right (145 of 145, three runs in a row).
+# Before changing the model, the effort or the prompt, run the evals: evals/run_evals.py.
+MODEL = "claude-haiku-5-5"
+EFFORT = "medium"  # how hard the model thinks: low, medium, high, xhigh or max
 MAX_TOKENS = 16000
 
```

## 6.2 Checks on an extraction: `daily_job/validate.py`


#### Version 1: Dec 2, 9:08 pm

Step 3: checks that need no arithmetic (term, amounts above zero, tiers in order, delivery numbers present only when printed).

First version, 88 lines.

#### Version 2: Dec 3, 1:03 pm

The export price check: the label's printed prices must be the ones Power to Choose lists.

```diff
@@ -70,4 +70,24 @@
 
 
+def export_price_problems(label: LabelExtraction, row: PtcRow) -> list[str]:
+    """One sentence for each usage level where the label's printed price is not the price Power to
+    Choose lists for the plan.
+
+    The two come from the provider separately: one is printed on the label, the other is typed into
+    Power to Choose. When they differ, the label is usually out of date or the wrong label was
+    read, so a person looks at the plan. Equal means the same number; the allowance below is only
+    for the way computers store decimals."""
+    levels = [
+        (500, label.printed_prices.kwh_500, row.ptc_prices.kwh_500),
+        (1000, label.printed_prices.kwh_1000, row.ptc_prices.kwh_1000),
+        (2000, label.printed_prices.kwh_2000, row.ptc_prices.kwh_2000),
+    ]
+    return [
+        f"at {kwh} kWh the label prints {printed}¢ but Power to Choose lists {listed}¢"
+        for kwh, printed, listed in levels
+        if abs(printed - listed) > 0.001
+    ]
+
+
 def _tier_problems(label: LabelExtraction) -> list[str]:
     """Energy tiers must start at 0, follow on from each other, and end with no upper limit."""
```

#### Version 3: Dec 3, 1:03 pm

Same change, continued.

```diff
@@ -1,6 +1,8 @@
 """Daily job, part 5a: checks on an extraction that need no arithmetic.
 
-The price check (calculation.check_prices) is the main validation. These checks come first and
-catch values that make no sense on their own, or that would make the price check meaningless.
+The price check (calculation.check_prices) is the main validation. These checks come first:
+- structure_problems: values that make no sense on their own, or that would make the price check
+  meaningless;
+- export_price_problems: the label's three printed prices against the ones Power to Choose lists.
 Each problem is a plain sentence, stored with the plan in the review table.
 """
```

#### Version 4: Dec 3, 1:52 pm

Same change, continued. (The flag check added later the same day is in the last diff below.)

```diff
@@ -4,5 +4,6 @@
 - structure_problems: values that make no sense on their own, or that would make the price check
   meaningless;
-- export_price_problems: the label's three printed prices against the ones Power to Choose lists.
+- export_price_problems: the label's three printed prices against the ones Power to Choose lists;
+- flag_problems: the extraction itself said a person should look at the label.
 Each problem is a plain sentence, stored with the plan in the review table.
 """
@@ -72,4 +73,13 @@
 
 
+def flag_problems(label: LabelExtraction) -> list[str]:
+    """The reasons the extraction gave for a person to look at this label. An empty list means it
+    raised nothing. Either the flag or a listed sentence is enough to hold the plan."""
+    problems = [f'the label has a rule that fits no field: "{sentence}"' for sentence in label.unhandled_rules]
+    if label.flagged:
+        problems.append(f"the extraction flagged this label: {label.flag_reason or 'no reason was given'}")
+    return problems
+
+
 def export_price_problems(label: LabelExtraction, row: PtcRow) -> list[str]:
     """One sentence for each usage level where the label's printed price is not the price Power to
```

## 6.3 The job, start to finish: `daily_job/run_daily.py`


#### Version 1: Dec 2, 9:08 pm

Step 3: the runner.

First version, 136 lines.

#### Version 2: Dec 2, 9:08 pm

Small tidy-up while writing its tests.

```diff
@@ -23,5 +23,5 @@
 from dotenv import load_dotenv
 
-from calculation import check_prices
+from calculation import PRICE_TOLERANCE_CENTS, check_prices
 from daily_job.download import DownloadError, label_downloader
 from daily_job.extract import ExtractionError, extract_label, make_client
@@ -61,10 +61,9 @@
         (2000, check.printed.kwh_2000, check.calculated.kwh_2000),
     ]
-    rounded = [(kwh, printed, round(calculated, 2)) for kwh, printed, calculated in levels]
     return [
-        f"at {kwh} kWh the label prints {printed}¢ but the extracted values give {calculated}¢"
-        for kwh, printed, calculated in rounded
-        if round(calculated, 1) != printed
-    ] or ["the calculated prices do not match the printed ones"]
+        f"at {kwh} kWh the label prints {printed}¢ but the extracted values give {round(calculated, 2)}¢"
+        for kwh, printed, calculated in levels
+        if abs(calculated - printed) > PRICE_TOLERANCE_CENTS
+    ]
 
 
```

#### Version 3: Dec 3, 11:13 am

After the owner's review: the delivery pair must be on at least 80% of labels; the utility comes from the plan's row.

```diff
@@ -41,6 +41,11 @@
 
 
+# The pair of delivery numbers that sets today's rate must be on at least this share of the labels
+# that print delivery numbers. Below that, the labels disagree too much to trust any one pair.
+MIN_DELIVERY_AGREEMENT = 0.8
+
+
 def current_delivery_charges(labels: list[LabelExtraction]) -> DeliveryCharges:
-    """Oncor's current delivery charges: the pair of numbers printed on the most labels today."""
+    """The utility's current delivery charges: the pair of numbers printed on the most labels today."""
     pairs = Counter(
         (label.delivery_fixed_dollars, label.delivery_per_kwh_cents)
@@ -50,5 +55,9 @@
     if not pairs:
         raise ValueError("No label printed delivery charges today, so the current charges are unknown.")
-    (fixed_dollars, per_kwh_cents), _ = pairs.most_common(1)[0]
+    (fixed_dollars, per_kwh_cents), count = pairs.most_common(1)[0]
+    if count / pairs.total() < MIN_DELIVERY_AGREEMENT:
+        raise ValueError(
+            f"Labels disagree on delivery charges: the most common pair is on only {count} of {pairs.total()}."
+        )
     return DeliveryCharges(fixed_dollars=fixed_dollars, per_kwh_cents=per_kwh_cents)
 
@@ -71,8 +80,9 @@
     rows: list[PtcRow],
     download: Callable[[str], bytes],
-    extract: Callable[[bytes], LabelExtraction],
+    extract: Callable[[bytes, str], LabelExtraction],
 ) -> tuple[list[Plan], list[PlanForReview], DeliveryCharges]:
     """Steps 2 to 6 for every plan. Returns the plans that passed, the ones for review, and the
-    delivery charges used. `download` and `extract` are passed in so tests can replace them."""
+    delivery charges used. `download(url)` and `extract(pdf, utility)` are passed in so tests can
+    replace them."""
     for_review = []
 
@@ -91,5 +101,5 @@
             continue
         try:
-            label = extract(pdf)
+            label = extract(pdf, row.utility)
         except ExtractionError as error:
             review(row, ReviewStage.EXTRACTION, [str(error)])
@@ -121,5 +131,7 @@
     client = make_client()
     with label_downloader() as download:
-        plans, for_review, delivery = process_plans(rows, download, lambda pdf: extract_label(client, pdf))
+        plans, for_review, delivery = process_plans(
+            rows, download, lambda pdf, utility: extract_label(client, pdf, utility)
+        )
 
     with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
```

#### Version 4: Dec 3, 1:03 pm

The export price check runs before the delivery rate is worked out; the pair must also be on at least 5 labels.

```diff
@@ -7,7 +7,9 @@
 3.                send the label to Claude                            (extract.py)
 4.                check the answer makes sense on its own             (validate.py)
-5. Work out Oncor's current delivery charges from today's labels
-6. Price check: recalculate each label's three printed prices         (calculation.py)
-7. Replace yesterday's rows in Postgres with today's                  (store.py)
+5.                check the label's printed prices are the ones
+                  Power to Choose lists                               (validate.py)
+6. Work out Oncor's current delivery charges from today's labels
+7. Price check: recalculate each label's three printed prices         (calculation.py)
+8. Replace yesterday's rows in Postgres with today's                  (store.py)
 
 A plan that fails at any point goes to the review table with the reason, and the job carries on
@@ -28,5 +30,5 @@
 from daily_job.ptc import ONCOR, download_export, read_export
 from daily_job.store import replace_all
-from daily_job.validate import structure_problems
+from daily_job.validate import export_price_problems, structure_problems
 from models import (
     DeliveryCharges,
@@ -44,4 +46,7 @@
 # that print delivery numbers. Below that, the labels disagree too much to trust any one pair.
 MIN_DELIVERY_AGREEMENT = 0.8
+# It must also be on at least this many labels. On a day when most labels fail, two or three that
+# happen to agree would otherwise set the rate for every plan.
+MIN_DELIVERY_LABELS = 5
 
 
@@ -59,4 +64,9 @@
         raise ValueError(
             f"Labels disagree on delivery charges: the most common pair is on only {count} of {pairs.total()}."
+        )
+    if count < MIN_DELIVERY_LABELS:
+        raise ValueError(
+            f"Too few labels to set delivery charges: the most common pair is on only {count}, "
+            f"and it takes {MIN_DELIVERY_LABELS}."
         )
     return DeliveryCharges(fixed_dollars=fixed_dollars, per_kwh_cents=per_kwh_cents)
@@ -82,5 +92,5 @@
     extract: Callable[[bytes, str], LabelExtraction],
 ) -> tuple[list[Plan], list[PlanForReview], DeliveryCharges]:
-    """Steps 2 to 6 for every plan. Returns the plans that passed, the ones for review, and the
+    """Steps 2 to 7 for every plan. Returns the plans that passed, the ones for review, and the
     delivery charges used. `download(url)` and `extract(pdf, utility)` are passed in so tests can
     replace them."""
@@ -105,5 +115,5 @@
             review(row, ReviewStage.EXTRACTION, [str(error)])
             continue
-        problems = structure_problems(label, row)
+        problems = structure_problems(label, row) + export_price_problems(label, row)
         if problems:
             review(row, ReviewStage.VALIDATION, problems, label)
```

#### Version 5: Dec 3, 1:52 pm

A flagged label goes to review.

```diff
@@ -6,5 +6,6 @@
 2. For each plan: download its label                                  (download.py)
 3.                send the label to Claude                            (extract.py)
-4.                check the answer makes sense on its own             (validate.py)
+4.                hold the plan if the answer flags the label,
+                  or does not make sense on its own                   (validate.py)
 5.                check the label's printed prices are the ones
                   Power to Choose lists                               (validate.py)
@@ -30,5 +31,5 @@
 from daily_job.ptc import ONCOR, download_export, read_export
 from daily_job.store import replace_all
-from daily_job.validate import export_price_problems, structure_problems
+from daily_job.validate import export_price_problems, flag_problems, structure_problems
 from models import (
     DeliveryCharges,
@@ -115,5 +116,5 @@
             review(row, ReviewStage.EXTRACTION, [str(error)])
             continue
-        problems = structure_problems(label, row) + export_price_problems(label, row)
+        problems = flag_problems(label) + structure_problems(label, row) + export_price_problems(label, row)
         if problems:
             review(row, ReviewStage.VALIDATION, problems, label)
```

## 6.4 Getting each label as a PDF: `daily_job/download.py`


#### Version 1: Dec 2, 9:06 pm

Step 3: plain download, then a headless browser for links that are web pages.

First version, 104 lines.

#### Version 2: Dec 2, 9:10 pm

Pages that never go quiet no longer hang the browser step.

```diff
@@ -53,5 +53,5 @@
         downloads = []
         page.on("response", lambda r: pdf_responses.append(r) if "pdf" in r.headers.get("content-type", "") else None)
-        page.on("download", downloads.append)
+        page.on("download", lambda download: downloads.append(download))
 
         main_response = None
```

#### Version 3: Dec 2, 9:16 pm

After the owner's review: the client name carries the project name (as the old build did), and a failed download is tried once more.

```diff
@@ -22,4 +22,5 @@
 DIRECT_TIMEOUT_SECONDS = 30
 BROWSER_TIMEOUT_MS = 45_000
+QUIET_TIMEOUT_MS = 15_000
 
 
@@ -57,5 +58,5 @@
         main_response = None
         try:
-            main_response = page.goto(url, wait_until="networkidle", timeout=BROWSER_TIMEOUT_MS)
+            main_response = page.goto(url, wait_until="load", timeout=BROWSER_TIMEOUT_MS)
         except BrowserError as error:
             if "Download is starting" not in str(error):
@@ -63,4 +64,10 @@
             if not downloads:
                 downloads.append(page.wait_for_event("download", timeout=BROWSER_TIMEOUT_MS))
+        else:
+            # Give the page time to fetch the PDF. Some pages never go quiet; use what has arrived.
+            try:
+                page.wait_for_load_state("networkidle", timeout=QUIET_TIMEOUT_MS)
+            except BrowserError:
+                pass
 
         # 1. A PDF the page loaded in the background.
```

#### Version 4: Dec 3, 11:13 am

Apply the approved changes to the download, export filter, runner, extraction and prompt files

```diff
@@ -8,7 +8,14 @@
 3. the page shows the label as a web page with no PDF at all (Octopus), so the page is printed to PDF.
 
-A link the site refuses (HTTP 401 or 403) is not retried any other way. It is reported as a
-download failure and the plan goes to the review table.
+The plain download names this project as the client. Several provider sites refuse the default
+Python client name, and this form ("Mozilla/5.0" followed by who we are) is the usual one.
+
+A failed download is tried once more, because timeouts, server errors and pages that print before
+their content arrives are often gone on a second try. A link the site answers with a client error
+(HTTP 4xx: refused, not found) is not tried again. A label that still cannot be had is a download
+failure, and the plan goes to the review table.
 """
+
+import time
 
 from collections.abc import Callable, Iterator
@@ -20,5 +27,7 @@
 from playwright.sync_api import Error as BrowserError
 
+USER_AGENT = "Mozilla/5.0 (texas-residential-electric-plan-analyzer)"
 DIRECT_TIMEOUT_SECONDS = 30
+RETRY_DELAY_SECONDS = 2
 BROWSER_TIMEOUT_MS = 45_000
 QUIET_TIMEOUT_MS = 15_000
@@ -26,5 +35,11 @@
 
 class DownloadError(Exception):
-    """The label could not be downloaded. The message says why, in plain words."""
+    """The label could not be downloaded. The message says why, in plain words.
+
+    `try_again` is False when a second try cannot help: the site answered with a client error."""
+
+    def __init__(self, message: str, try_again: bool = True):
+        super().__init__(message)
+        self.try_again = try_again
 
 
@@ -36,12 +51,22 @@
     """The label behind `url` as PDF bytes. Raises DownloadError when it cannot be had."""
     try:
+        return download_once(url, http, browser)
+    except DownloadError as error:
+        if not error.try_again:
+            raise
+    time.sleep(RETRY_DELAY_SECONDS)
+    return download_once(url, http, browser)
+
+
+def download_once(url: str, http: httpx.Client, browser: Browser) -> bytes:
+    try:
         response = http.get(url)
     except httpx.HTTPError:
         # Could not connect the plain way (two sites use old encryption settings). Try the browser.
         return download_with_browser(url, browser)
-    if response.status_code in (401, 403):
-        raise DownloadError(f"the site refused the request (HTTP {response.status_code})")
     if is_pdf(response.content):
         return response.content
+    if 400 <= response.status_code < 500:
+        raise DownloadError(f"the site answered HTTP {response.status_code}", try_again=False)
     return download_with_browser(url, browser)
 
@@ -88,8 +113,6 @@
         # 3. The label shown as a web page: print it to PDF.
         if main_response is None or not main_response.ok:
-            status = main_response.status if main_response else "no response"
-            if status in (401, 403):
-                raise DownloadError(f"the site refused the request (HTTP {status})")
-            raise DownloadError(f"the link did not return a label (HTTP {status})")
+            status = main_response.status if main_response else 0
+            raise DownloadError(f"the site answered HTTP {status or 'nothing'}", try_again=not 400 <= status < 500)
         if "electricity facts label" not in page.inner_text("body").lower():
             raise DownloadError("the link opens a web page that is not an Electricity Facts Label")
@@ -104,5 +127,6 @@
 def label_downloader() -> Iterator[Callable[[str], bytes]]:
     """Gives a function that downloads one label. One HTTP client and one browser serve the whole run."""
-    with httpx.Client(timeout=DIRECT_TIMEOUT_SECONDS, follow_redirects=True) as http, sync_playwright() as playwright:
+    http = httpx.Client(timeout=DIRECT_TIMEOUT_SECONDS, follow_redirects=True, headers={"User-Agent": USER_AGENT})
+    with http, sync_playwright() as playwright:
         browser = playwright.chromium.launch()
         try:
```

## 6.5 The Power to Choose export: `daily_job/ptc.py`


#### Version 1: Dec 2, 9:06 pm

Step 3: download the export and keep Oncor, fixed rate, not prepaid, not time-of-use, English.

First version, 68 lines.

#### Version 2: Dec 3, 11:13 am

Green Mountain left out on the owner's say (its label links do not work).

```diff
@@ -7,4 +7,5 @@
 - it is not time-of-use
 - the row is the English listing (every plan is listed twice, once per language, with its own id)
+- the provider is not one we leave out on purpose (EXCLUDED_PROVIDERS)
 """
 
@@ -20,4 +21,9 @@
 
 ONCOR = "ONCOR ELECTRIC DELIVERY COMPANY"
+
+# Providers left out on purpose, named as the export's [RepCompany] column gives them.
+# Green Mountain: its label links do not work, so its plans can never be checked (owner's decision,
+# 2026-12-03). The UI tells shoppers these plans are not included and why.
+EXCLUDED_PROVIDERS = {"GREEN MOUNTAIN ENERGY COMPANY"}
 
 
@@ -36,4 +42,5 @@
         and row["[TimeOfUse]"] == "False"
         and row["[Language]"] == "English"
+        and row["[RepCompany]"].strip().upper() not in EXCLUDED_PROVIDERS
     )
 
```

## 7. Every other file: when each version was made

No diffs here, to keep this readable. The rebuilt versions exist (see section 8).

| File | Version | When | What was being done |
|---|---|---|---|
| `CLAUDE.md` | 1 | Dec 2, 8:24 pm | written |
| `CLAUDE.md` | 2 | Dec 2, 8:35 pm | edited |
| `CLAUDE.md` | 3 | Dec 2, 8:49 pm | Update the findings and CLAUDE.md with today's decisions and current progress, then re-run the tests |
| `CLAUDE.md` | 4 | Dec 2, 9:18 pm | Record the latest decisions in the spec, update the project notes, and confirm tests and git state |
| `CLAUDE.md` | 5 | Dec 2, 9:18 pm | Reword the project note so the refused-links behaviour is shown as an open question, not a decision |
| `CLAUDE.md` | 6 | Dec 3, 11:15 am | Record today's decisions in the spec and project notes, and re-run the tests |
| `CLAUDE.md` | 7 | Dec 3, 1:04 pm | Record the decisions in the spec, the project notes and the findings file, then run the tests |
| `CLAUDE.md` | 8 | Dec 3, 1:05 pm | Rewrap one long line in the project notes |
| `CLAUDE.md` | 9 | Dec 3, 1:53 pm | Record the flag decision and the new tables in the spec and project notes, then rerun the tests |
| `CLAUDE.md` | 10 | Dec 3, 2:12 pm | Record the eval decision and the guiding aim in the spec and project notes |
| `CLAUDE.md` | 11 | Dec 3, 2:27 pm | Record the eval-reader decision and the new evals folder in the spec and project notes |
| `CLAUDE.md` | 12 | Dec 3, 2:34 pm | Note Step 4's partial state in the project notes |
| `CLAUDE.md` | 13 | Dec 3, 2:42 pm | Add a calculation test over every eval and update the progress notes |
| `CLAUDE.md` | 14 | Dec 3, 3:58 pm | Record today's decisions in the spec and project instructions, then re-run the tests |
| `CLAUDE.md` | 15 | Dec 3, 5:42 pm | Bring the findings file, the spec decisions and the project instructions up to date, then run the tests once more |
| `CLAUDE.md` | 16 | Dec 3, 6:54 pm | Add up the Step 5 cost, set Haiku 5.5 as the pipeline's model, record the results, and run all tests |
| `CLAUDE.md` | 17 | Dec 3, 7:39 pm | Record the Step 6 run in the project instructions and confirm the tests still pass |
| `CLAUDE.md` | 18 | Dec 3, 7:45 pm | Record that evals run only against the saved PDFs and live runs are not compared with them |
| `analysis/efl-findings.md` | 1 | Dec 2, 8:35 pm | written |
| `analysis/efl-findings.md` | 2 | Dec 2, 8:49 pm | Update the findings and CLAUDE.md with today's decisions and current progress, then re-run the tests |
| `analysis/efl-findings.md` | 3 | Dec 3, 1:04 pm | Record the decisions in the spec, the project notes and the findings file, then run the tests |
| `analysis/efl-findings.md` | 4 | Dec 3, 5:42 pm | Bring the findings file, the spec decisions and the project instructions up to date, then run the tests once more |
| `analysis/validate_labels.py` | 1 | Dec 2, 8:33 pm | written |
| `analysis/validate_labels.py` | 2 | Dec 2, 8:48 pm | written |
| `analysis/validate_labels.py` | 3 | Dec 2, 8:56 pm | Add the label's wording to every rule, remove the label date, and confirm the table and tests are unchanged |
| `analysis/validate_labels.py` | 4 | Dec 3, 1:52 pm | Add the three flag fields to the model, the prompt, the checks and the two places that build a label |
| `analysis/validate_labels.py` | 5 | Dec 3, 5:38 pm | Add the two autopay fields to the model, the calculation, the hand-typed facts and both prompts |
| `daily_job/store.py` | 1 | Dec 2, 8:58 pm | Write the schema, the store module and its tests (run in a throwaway schema of the test database), then run all tests |
| `db/schema.sql` | 1 | Dec 2, 8:58 pm | Write the schema, the store module and its tests (run in a throwaway schema of the test database), then run all tests |
| `docs/SPEC.md` | 1 | Dec 2, 8:24 pm | written |
| `docs/SPEC.md` | 2 | Dec 2, 8:46 pm | Install pydantic, keep a copy of the Step 1 table for comparison, and record today's decisions under the spec |
| `docs/SPEC.md` | 3 | Dec 2, 9:18 pm | Record the latest decisions in the spec, update the project notes, and confirm tests and git state |
| `docs/SPEC.md` | 4 | Dec 3, 11:15 am | Record today's decisions in the spec and project notes, and re-run the tests |
| `docs/SPEC.md` | 5 | Dec 3, 1:04 pm | Record the decisions in the spec, the project notes and the findings file, then run the tests |
| `docs/SPEC.md` | 6 | Dec 3, 1:53 pm | Record the flag decision and the new tables in the spec and project notes, then rerun the tests |
| `docs/SPEC.md` | 7 | Dec 3, 2:12 pm | Record the eval decision and the guiding aim in the spec and project notes |
| `docs/SPEC.md` | 8 | Dec 3, 2:27 pm | Record the eval-reader decision and the new evals folder in the spec and project notes |
| `docs/SPEC.md` | 9 | Dec 3, 3:58 pm | Record today's decisions in the spec and project instructions, then re-run the tests |
| `docs/SPEC.md` | 10 | Dec 3, 5:42 pm | Bring the findings file, the spec decisions and the project instructions up to date, then run the tests once more |
| `docs/SPEC.md` | 11 | Dec 3, 6:54 pm | Add up the Step 5 cost, set Haiku 5.5 as the pipeline's model, record the results, and run all tests |
| `docs/SPEC.md` | 12 | Dec 3, 7:16 pm | Record the two decisions in the spec |
| `docs/SPEC.md` | 13 | Dec 3, 7:45 pm | Record that evals run only against the saved PDFs and live runs are not compared with them |
| `evals/compare.py` | 1 | Dec 3, 2:26 pm | written |
| `evals/compare.py` | 2 | Dec 3, 3:58 pm | Teach the comparison to use the owner's settled answers, add tests, rebuild the evals and run all tests |
| `evals/read_labels.py` | 1 | Dec 3, 2:25 pm | written |
| `evals/read_labels.py` | 2 | Dec 3, 2:34 pm | Make the reader run stop cleanly when API credit runs out, with a test |
| `evals/read_labels.py` | 3 | Dec 3, 6:04 pm | Let the extraction be asked with another model and return token counts, without changing what the daily job calls |
| `evals/run_evals.py` | 1 | Dec 3, 6:04 pm | written |
| `evals/run_evals.py` | 2 | Dec 3, 6:30 pm | Let a run be repeated into its own folder, then run Haiku 5.5 two more times over all 145 labels (calls the Anthropic API) |
| `pyproject.toml` | 1 | Dec 2, 8:24 pm | Create the Python project and install pytest and a PDF text reader |
| `tests/conftest.py` | 1 | Dec 2, 8:58 pm | Write the schema, the store module and its tests (run in a throwaway schema of the test database), then run all tests |
| `tests/test_calculation.py` | 1 | Dec 2, 8:34 pm | written |
| `tests/test_calculation.py` | 2 | Dec 2, 8:49 pm | written |
| `tests/test_calculation.py` | 3 | Dec 2, 8:56 pm | Add the label's wording to every rule, remove the label date, and confirm the table and tests are unchanged |
| `tests/test_calculation.py` | 4 | Dec 3, 1:52 pm | Add the three flag fields to the model, the prompt, the checks and the two places that build a label |
| `tests/test_calculation.py` | 5 | Dec 3, 5:39 pm | Update the calculation tests for the new autopay rules and run the tests |
| `tests/test_download.py` | 1 | Dec 2, 9:09 pm | Write tests for label downloading and the full job, then run the whole test suite |
| `tests/test_download.py` | 2 | Dec 2, 9:10 pm | Fix the download event handler, rewrite the download tests around one shared downloader, and run all tests |
| `tests/test_download.py` | 3 | Dec 3, 11:13 am | Update the tests for the new behaviours and run the whole suite |
| `tests/test_evals.py` | 1 | Dec 3, 2:26 pm | written |
| `tests/test_evals.py` | 2 | Dec 3, 2:34 pm | Make the reader run stop cleanly when API credit runs out, with a test |
| `tests/test_evals.py` | 3 | Dec 3, 2:42 pm | Add a calculation test over every eval and update the progress notes |
| `tests/test_evals.py` | 4 | Dec 3, 3:58 pm | Teach the comparison to use the owner's settled answers, add tests, rebuild the evals and run all tests |
| `tests/test_evals.py` | 5 | Dec 3, 6:04 pm | Add tests for the scoring and run all tests |
| `tests/test_evals.py` | 6 | Dec 3, 6:30 pm | Let a run be repeated into its own folder, then run Haiku 5.5 two more times over all 145 labels (calls the Anthropic API) |
| `tests/test_extract.py` | 1 | Dec 2, 9:08 pm | Write and run tests for the export filter, structure checks and the extraction call |
| `tests/test_extract.py` | 2 | Dec 3, 11:13 am | Update the tests for the new behaviours and run the whole suite |
| `tests/test_ptc.py` | 1 | Dec 2, 9:08 pm | Write and run tests for the export filter, structure checks and the extraction call |
| `tests/test_ptc.py` | 2 | Dec 3, 11:13 am | Update the tests for the new behaviours and run the whole suite |
| `tests/test_run_daily.py` | 1 | Dec 2, 9:09 pm | Write tests for label downloading and the full job, then run the whole test suite |
| `tests/test_run_daily.py` | 2 | Dec 3, 11:13 am | Update the tests for the new behaviours and run the whole suite |
| `tests/test_run_daily.py` | 3 | Dec 3, 1:03 pm | Update the tests for the export price check and the five-label rule, then run them |
| `tests/test_run_daily.py` | 4 | Dec 3, 1:52 pm | Add tests for the flag fields and run the whole test suite |
| `tests/test_store.py` | 1 | Dec 2, 8:58 pm | Write the schema, the store module and its tests (run in a throwaway schema of the test database), then run all tests |
| `tests/test_store.py` | 2 | Dec 2, 8:58 pm | Fetch all 150 label links from today's export and report which ones do not return a PDF directly |
| `tests/test_validate.py` | 1 | Dec 2, 9:08 pm | Write and run tests for the export filter, structure checks and the extraction call |
| `tests/test_validate.py` | 2 | Dec 3, 1:03 pm | Update the tests for the export price check and the five-label rule, then run them |
| `tests/test_validate.py` | 3 | Dec 3, 1:52 pm | Add tests for the flag fields and run the whole test suite |

## 8. What is not in the sections above

**The diffs not shown here.** Every version listed in this file is a git commit: `git log --follow -p <file>`.

**Data made by running programs.** These have no version history:

- `analysis/label_facts/`: the 145 labels typed in by hand in Step 1. Changed twice since: the three flag
  defaults (in the code that reads them, not the files) and the two Octopus conditions on five files.
- `evals/readings/`: the three readers' answers. The 45 answers for the 15 labels with an autopay
  credit were replaced on Dec 3 when the model gained two fields.
- `evals/expected/`: the evals. 139 at first; 145 after the six were settled and the Octopus rule handled.
- `evals/runs/` and `evals/results.md`: every Step 5 run, kept by prompt id.

**The database** (`plan_analyzer`):

- Dec 3, about 1:50 pm: the old build's tables (`plans`, `extraction_failures`) dropped; `plans`,
  `plans_for_review` and `delivery_charges` created, empty.
- Dec 3, 7:38 pm: first rows, from the Step 6 run: 121 plans, 24 for review, one delivery rate.

**Money spent on the Anthropic API:**

| What | Cost |
|---|---|
| Step 4: three readers over 145 labels | $13.55 |
| Step 4: the 15 autopay labels read again | $2.04 |
| Step 5: ten Haiku 5.5 runs and one Sonnet 5.5 run | $2.92 |
| Step 6: the first daily run (estimated, not measured) | about $0.11 |

Step 3 also sent one label through the real extraction, and Step 5 three test labels; each cost a few cents or less.
