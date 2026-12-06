# Spec

This is the project owner's instructions, word for word and unedited (typos included). It is the
primary guide for this project. Do not reword it. If a decision changes, add a dated note at the
bottom instead of editing the text.

---

Note: I want you to plan on the best way to do this and I want you to work incrementally or in chunks that make sense

Goal: Build texas-residential-electricity-plan-analyzer, a web app designed to help Texas residential shoppers choose the electricity plan that’s best for them.

How do we define “best”? Before we define best, lets start with what “for them” means.

Every shopper has their own unique context. The input values that we will accept from shoppers to ensure that we tailor our analysis to them will be:
Smart meter texas “Monthly Billing Information” Report over a 12 month period
Address

This way, we can filter by the plans they are eligible for and calculate the total cost across the entire term as well as the specific cost for each month in the term along with a monthly average. One thing to note is for the first version of texas-residential-electricity-plan-analyzer, we will only be analyzing the following plans
The utility is Oncor
Fixed rate
Non time of use
Non pre paid

The purpose of this is to make the development of a base application simpler. Once the base application is developed and robustly tested, making additions to handle a more exhaustive variety of plans will be easier. 

“Best” simply means the cheapest plans. Given that plans vary in length, it’s difficult to find a singular best plan, so for version 1, the UI will simply show all plans, their relevant information, and calculated values in an Excel type of view, where each row is a plan, and each column is a key piece of information. Once the backend has been properly designed and tested, the UI can be revisited to determine if there’s a more user-friendly approach to displaying our tool’s analysis. 

A 3 month plan will always be cheaper than a 12 month plan in total cost. The average of a 3 month plan might be more than a 12 month plan if the 3 month plan falls within high usage months. This is why we can’t rank by a singular metric, and it’s better to just display all the tailored information, and to let the user sift through it themselves by being able to filter and sort various fields. 

_________

Now that we’ve given that context and identified our end goal concretely, the next question to ask is how are we going to calculate the total cost across an entire plan’s term as well as the cost for each month in the term given usage data. 

What we need to do is sift through a bunch of Electricity Facts Labels (EFL), understand how the monthly bill is determined based on the information in the EFL, and come up with a calculation that is applicable to all the EFL’s given the variation in how each EFL calculates the bill. 

How are we going to validate and ensure that the calculation logic we’ve come up with is correct?

Most, if not every EFL, has a table showcasing the average price per killowat hour for 3 levels of usage, 500 kwh, 1000 kwh, and 2000 kwh

What we will do is for each EFL, record
Printed-500-avg-price
Calculated-500-avg-price
Printed-1000-avg-price
Calculated-1000-avg-price
Printed-2000-avg-price
Calculated-2000-avg-price

The printed value will be extracted from the EFL and the calculated value will obviously be calculated. Then, they will both be compared. If all calculations are matching their printed counter parts, we know that the calculation logic is accurate/complete. 

The reason why it is important for us to define the calculation logic before anything else is because the calculation logic, once defined, will tell us exactly which values are mandatory to be extracted from the EFL’s and stored somewhere so they can be pulled later. 

Now is a good time to take a step back and define the whole flow. This entire tool can be broken down into 4 main components

UI to accept user inputs, call calculation API, and display calculation results
API to accept the usage data, calculate price information for each plan, and return back to UI
Daily job that extracts data from EFL’s, stores them in Postgres
Postgres database that holds raw plan information for the calculation API to select from so it can then calculate for each plan given the usage data it just received


We’ll start with the daily job since everything else is dependent

The public data source that we will use to pull plans is the CSV Export that one can get from the Power to Choose website. This is an export of all available electricity plans in Texas. It isn’t 100% confirmed to be exhaustive, but it is consistently being updated by retail electricity providers and has close to 2,000 plans, so it’s a solid starting point for a project like this



Each row in this CSV is a plan and the columns are information such as 

Utility
Retail electricity provider
Plan name
Term length
Avg Price per kwh at 500 kwh
Avg Price per kwh at 1000 kwh
Avg Price per kwh at 2000 kwh
EFL link
Etc

The point is that electricity plans in Texas are constantly being created, removed, and changed, so it’s important that we have a daily job to pull from this list, so the information that we store on Texas plans is up to date

The way it’ll work is that we’ll store the power to choose export link https://www.powertochoose.org/en-us/Plan/ExportToCsv somewhere. This isn’t necessarily sensitive information since it is a publicly accessible link that just downloads a csv file, so we can either hardcode this or store it in environment variables.

When the job starts, it’ll
Download the csv
Apply necessary filters and only pull the rows we want (not time of use, Oncor only, not prepaid)
Then basically download all the EFL’s
Some will be direct downloads from the link (most will)
Some will require a headless browser to click a link 


Run each EFL through the Anthropic API using a prompt that 
Describes EFL’s, the nuance in them, any provider specific structure or verbiage to be aware of
A pydantic model to store information to
Standardized instructions for each vlaue it extracts (this value should always be extracted and stored in terms of cents, this should always be in dollars, this value will always be handled like “greater than or equal to”, so if we just see greater than 1000, then lets store 1001, things of that nature). Obviosuly, whatever we agree on here, the calculation logic then also needs to make sure that it calculates in these terms (it expects x value in cents, y value in dollars, its going to do a <= check on z value regardless)
Any other infromation, the point is that its supposed to basically just extract all the necessary attributes and information from an efl and map it properly a pydantic model
Once we have the extraction of information into the pydantic model, we will then perform a validation to ensure that the values were extracted correctly. This will be the same validation we perform to ensure our calculation logic works correctly where we take the printed labels, calculate, and then compare the calculated price with printed price.
Once validaiton is complete, if successful, we will convert the pydantic model into an insert statement into postgres and insert into postgres


This is where I want to take a step back. Before we do anything else, it’s important that we define our postgres database schema and pydantic model structure. The pydantic model structure is what the daily job will extract values from the EFL into. The pydantic model will be converted to an insert statement into postgres. The calculation logic is going to pull from the postgres db and then re construct it into the same pydantic model for calculations to be performed. We will also need a final pydantic model that has the base postgres information as well as fields for the relevant calculated values and any other information we may want to ultimately send structured response payloads for each plan back to the UI. 

Long story short, we need to define the postgres and pydantic model.

The postgres schema can use jsonb data type for its fields. It makes more sense to agree on a pydantic model first and then come up with the postgres schema. 

One thing to point out as well is that we are going to also need solid evals for the extraction part of our flow. This will simply be a set of pairs
PDF’s
Expected pydantic model, or expected values in pydantic model structure


That completes everything there is to be said about the daily job


Now we can move on to the calculation API

The calculation API will take in usage data and pull the plans and calculate based on usage data. Any other one time things such as a credit that needs to be claimed at a certain month or a one time initial fee or a no autopay penalty or an autopay crdit or credi tcard transaction fee should also be factored in

For all of these other nuances, we should just calculate how much the inidvidual will actually pay, but then also in the I show disclaimers such as (one time initial fee) or (credit needs to be claimed at month 6) or (autopay credit is 5 dollars per billing cycle, alsready factored into calculation, etc)

And then we just return it to teh UI

Step 1 - analyze EFL’s and develop calculation logic python code
Step 2 - based on the calculation logic, build out the pydantic models and postgres schema and postgres db
Step 3 - build out the extraction pipeline
Step 4 - build out the evals for the extraction pipeline ( I think the way we’ll do this is that we’ll have multiple separate agents all look at the same pdf, and come up with the pydantic, if like all three, lets say, come up with the same values for every pydantic field, then we can use the pdf and pydantic pair as our eval for the actual extractin pipeline, we can also use this same method to generate the validations/test for the calculation logic and run that to)
Step 5 - run the extraction pipeline against our evals and run/test the calculation logic. 
Step 6 - once the extraction pipeline has passed all the evals, and calculation lgoic has passed all its tests then lets run and test the full extraction pipeline including the last step where we validate the calculation before inserting into postgres
Step 7 - at this point, teh entire extraction pipeline will have been completed, we just need to package the calculation logic into an api then that can be called by the ui and basically will take in the usage data as input along with the start date and address, query teh db for the plans, map it to pydantic, do the calculations for each plan, then map that info to a new pydantic model ready to be sent to the ui and then sent to ui
Step 8 - build out the UI to display information in an excel grid format that is sortable, filterable, and also has disclaimers about any nuances such as autopay credit, one time fee at beginning, certain credits being claimable, etc


React UI

FastAPI python api

---

# Decisions made after the spec was written

Dated notes from the owner. The text above is never edited; where a note differs from it, the note wins.

**2026-12-02**

- A label whose wording and arithmetic disagree is not settled by code. Example: Spark Sure Saver 12 says its credit applies when usage is "greater than 1,000 kWh" (stored as 1001 under the standard rule), but its printed price at 1,000 kWh includes the credit. Cases like this are stored in a table for a person to review.
- Delivery charges: the numbers printed on a label are used only to check that label. A shopper's bill uses one current Oncor rate for every plan.
- Shopper assumptions: on autopay, and credits that must be claimed are claimed. The UI shows a disclaimer on each plan where these assumptions change the numbers.
- The pydantic models in `models.py` are approved. Every rule beyond the basic charges keeps the label's own wording (`label_wording`). In the Step 4 evals, three agents must agree exactly on every other field, and a fourth agent judges whether the wordings mean the same thing.
- Cancellation fee and renewable percentage come from the Power to Choose file, not the label. The label link is sent to the UI so shoppers can read those details on the label itself.
- The label's date is not stored or shown. The daily job keeps plans current, and a date would only confuse shoppers.
- Only the English listings in the Power to Choose file are used. Spanish listings are filtered out.

**2026-12-03**

- Label downloads name this project as the client, the way the earlier build did: `Mozilla/5.0 (texas-residential-electric-plan-analyzer)`. Several provider sites refuse the default Python client name.
- Green Mountain is left out altogether, because its label links do not work. The UI carries a disclaimer saying its plans are not included for that reason.
- Oncor's current delivery charges are the pair of numbers printed on the most labels that day, and that pair must be on at least 80% of the labels that print delivery numbers.
- Which utility's section of a label is read is not hard-coded to Oncor. The daily job passes each plan's utility to the extraction, and the app works out the shopper's utility from their address. Version 1 only has Oncor plans.
- A failed label download is tried once more.
- The Smart Meter Texas file is a CSV whose rows are billing periods, not calendar months.
- Not taken from the earlier build: credits that replace each other instead of adding, flat-dollar payment fees, and wording on energy tiers. No label has needed them.
- The daily job compares each label's three printed prices with the three prices Power to Choose lists for the plan. A plan where they differ goes to the review table. This was decided after checking three days of exports against the labels: 140, 142 and 143 of 144 labels printed exactly the export's prices, and each difference was the label being out of date or the label and the export being fetched at different times. The export was never the wrong one.
- The pair of delivery numbers that sets Oncor's current rate must also be on at least 5 labels.
- A label that lists only its own base charge and energy charge, and never mentions delivery charges, has no delivery charge added. We do what the label says. (TriEagle Simple Savings 12 is the one such label.)
- The extraction prompt carries the real wordings labels use for delivery that is passed through without numbers, and is told to decide from what the label means, not from matching those wordings.
- How unhandled cases are dealt with: the model holds what we handle. A label with something it cannot hold is flagged for a person to review. The model, the calculation and the prompt are then extended to handle that case, and the tests, evals and validations are re-run to confirm the new case works and nothing else broke.
- How a label is flagged: the extraction model has a yes/no flag, a reason for the flag, and a list of the label's own sentences for rules that change the bill and fit no field. A label with the flag set, or with any sentence in the list, goes to the review table and is not priced. If this turns out to be more than is needed, Step 5 will show it.
- The tables from the earlier build (`plans`, `extraction_failures`) were dropped and the three new tables created in the `plan_analyzer` database.
- The agents that read each label independently are only for building the evals (Step 4). The daily job reads each label with one extraction.
- The guiding aim, restated by the owner: make everything as deterministic and constrained as possible, and handle every nuance in a structured way (a field, a rule in the calculation, a check in code). Issues are taken one at a time and fixed by iterating on the model, the prompt and the evals.
- The evals compare only the concrete fields: every number, every yes/no, the delivery treatment, whether the label is flagged, and whether it lists any rule that fits no field. Lists are compared regardless of order. The free text (`label_wording`, `flag_reason`) is not graded, so the fourth agent decided on 2026-12-02 is not needed. Checking the wording that shoppers see is left for later.
- The eval set is not the place to save money. The three readers are the three strongest Claude models (Fable 5.2, Opus 5.5 and Sonnet 5.5), each at high effort, over all 145 labels. Each reader sees only the label, the model and the unit rules: not the pipeline's prompt, not the other readers, not the Step 1 values.
- Which model the daily job uses is decided in Step 5: the cheapest one that passes the evals. Opus 5.5 is the starting setting.
- A person's review of a plan should happen once. Today the review table is replaced every day and remembers no decision, so the same plans would be flagged again each morning. This needs a design; not built yet.
- The six labels the three readers differed on are settled (recorded in `evals/settled.json`): Spark Sure Saver 12, SmartEnergy SmartGreen 9, 12 and 24 and Payless PTC 3 Month are not flagged; Octopus Octo Simple 14 was settled as flagged, and then stopped needing it once the Octopus rule was handled (below). All 145 labels are now evals.
- A credit that must be claimed is taken as claimed as soon as it becomes available. Its bill number is the earliest bill it can land on. That the real bill depends on when the customer claims is not a reason to flag a label.
- The price check follows each label's own method for its printed average prices. Something the label leaves out of those prices (a one-time fee it does not spread, a one-time credit, a card fee) is left out of the check and counted only in the bills calculated for a shopper.
- The evals are about extracting the right values from a label. Whether a label's values reproduce its printed prices is a separate check.
- The Octopus rule is handled in the model, not left flagged. The autopay credit has two yes/no values: `card_required` (the credit is kept only with a credit or debit card on autopay) and `first_bill_without_autopay` (every new account gets the credit on its first bill). The bill calculation gives the credit on the first bill if either applies, and on later bills only to a shopper on autopay by card when a card is required. The price check is unchanged. For the default shopper (on autopay, by card) an Octopus bill has $5 off and the 2% card fee. The 15 labels with an autopay credit were read again by the three readers; all agree, and the five Octopus labels are no longer flagged.
- The old build on the `test` branch may be looked at when it helps with a specific problem. It is still not the guide.
- Step 5 result: the daily job uses Claude Haiku 5.5 at medium effort, the cheapest model that passes the evals. With the final prompt it got every concrete field right on all 145 evals in three runs in a row, at about $0.13 a run. Sonnet 5.5 got 144 of 145 with the first prompt for $1.65; Opus 5.5 was not run because a cheaper model passed.
- Four gaps in the extraction prompt were found by the evals and fixed: a fee for not being on autopay is recorded even on a plan that requires autopay; a label that says all documents come electronically requires paperless; a charge that applies only at some addresses and has no amount (the underground facilities charge) is left out and is not a reason to flag; a label that says delivery is "passed through" and prints the numbers is the printed treatment, not a contradiction.
- Before the model, the effort or the prompt is changed, the evals are run again (`evals/run_evals.py`).
- For the values the price check cannot confirm (a fee for not being on autopay, a card fee, a one-time credit, whether autopay or paperless is required), the evals are trusted for now. If a problem shows up later, it is handled by adding evals or changing the prompt.
- The delivery treatment is decided by the model's judgement of what the label means. The prompt explains each treatment well enough to tell them apart; it is not a list of phrases to match.
- An eval is a fixed pair: a label PDF saved in `evals/pdfs/` and the model for that PDF. The evals are only ever run against those saved PDFs. A label downloaded by the daily job is a different file, so a live run is not compared with the evals; it is judged by the job's own checks (the flag, the export prices, the price check).
- From here on, every change the owner has approved is committed when it is approved, one commit per change. Nothing had been committed during the first two days, so the history up to this point was rebuilt from the session transcript (`docs/CHANGELOG.md`). Nothing is pushed unless the owner says so.

**2026-12-04**

- Everything committed so far is pushed to GitHub, and from here on every commit is pushed when it is made. This replaces "nothing is pushed unless the owner says so" from the day before.
- The Energy Texas and Rhythm credit is handled in the model, not left to the flag. Their "Auto Pay & Paperless Credit" needs paperless billing as well as autopay, and no field held that, which is why the extraction flagged Energy Texas No Bull 12 on the first daily run. The autopay credit has a third yes/no value, `paperless_required`, and the shopper assumptions gain "on paperless" (yes by default). The bill calculation gives the credit only to a shopper who is on both. The price check is unchanged. The prompt also says that an offer to mail a paper copy of a bill does not contradict a paperless plan and is not a reason to flag.
- The 15 labels with an autopay credit were read again by the three readers ($1.97). All three agree: `paperless_required` is true on the ten Energy Texas and Rhythm labels and false on the five Octopus labels. All 145 labels are still evals and none is flagged. Haiku 5.5 was then run against the evals three times ($0.37): 145, 145 and 144 of 145. The ten Energy Texas and Rhythm labels were right every time. The one miss was Budget Power Prime 12 (0029), flagged once for wording about its $4.06 delivery charge; its values were right.
- An eval run made before a field was added to the model cannot be scored again, because its saved answers no longer fit the model. `evals/results.md` lists such runs without scores; their scores are in that file's git history and in `docs/CHANGELOG.md`.
- A plan whose label cannot be downloaded today keeps its stored version, when it has one. The earlier reading of its label stands in for today's and goes through the same checks against today's export row: the term, the three prices the export lists, and the price check. If it passes, the plan stays in `plans` with today's export details and the date its label was read; it is also listed in `plans_for_review` with the download error, so a person can see the download failed. If it does not pass, or the plan was never stored, it goes to review only, as before. Labels kept this way do not count towards Oncor's current rate, which comes only from labels downloaded that day. There is no limit on how many days a plan can be kept this way; the date its label was read shows how old it is. A stored plan saved before a field was added to the model cannot be kept, because it no longer fits the model.
- The daily job was run again on the morning of 2026-12-04, with the owner's say: 145 plans in the export, 140 stored, 5 for review. The 20 plans whose sites were down the evening before are all stored, and so are the ten Energy Texas and Rhythm plans, none of them flagged.
- Every table has a `record_create_timestamp` column: when the row was inserted, set by Postgres. The daily job deletes and inserts every row on each run, so it is the time of the run that wrote the row. On `plans`, `extracted_at` is still when the label was read, which is earlier than the row for a kept plan. It replaces `created_at` on `plans_for_review` and `updated_at` on `delivery_charges`; the delivery row is now deleted and inserted like the others.
- `plans_for_review` has a yes/no column `kept_in_plans`. It is true when the plan is also in `plans` because its label did not download and the earlier reading is kept; false for a plan that is in review only.
- A fifth gap in the extraction prompt, found by the owner reading Budget Power Prime 12: the label lists "Oncor Monthly Charges $4.06 per billing cycle" among its charges, and then sums up the price as "The price you pay each month will consist of the Fixed Energy Charge and Oncor Energy Delivery Charges". Haiku once flagged that as unclear. The prompt now says such a sentence names the kinds of charge in general, that every charge the list prints with an amount applies, and that a summary naming fewer charges is not a reason to flag. 45 of the 145 labels have a sentence of this kind. With the new prompt Haiku 5.5 got all 145 evals right in three runs in a row ($0.37).
- The review table is no longer emptied each day. The owner's point: every row carries `record_create_timestamp`, so today's rows can be told from earlier ones without deleting anything. Each run adds its rows to `plans_for_review` and none is removed, so a plan held on three days has three rows, each with that day's reasons. The table's key is now the plan id together with the timestamp. The latest run's rows are the ones stamped with the same time as the rows in `plans` (one run writes everything in one transaction, so its rows share one time). `plans` and `delivery_charges` still hold the latest run only. The rows from the first run on 2026-12-03 were deleted by the second run before this change and are not in the table. This keeps the history; where a person records a decision about a held plan is still to be designed.
- Step 7, the API's inputs: the shopper's utility comes from the meter id (ESIID) in their Smart Meter Texas file, not from an address. This replaces the 2026-12-03 note that the app works out the utility from the address. Version 1 does not ask for an address. A file whose meter is not Oncor's is refused with a plain message that says this version only covers homes served by Oncor.
- A plan's bills are whole billing periods from the shopper's file. Bill 1 is the period the start date falls in, moved forward by whole years; the periods that follow come in order, going round again after the twelfth. A term of N months is N bills, each priced on that period's kWh as the file gives it. A plan that starts part-way through a period still gets a whole first bill.
- The shopper is always priced paying by card. (The alternative considered, pricing whichever of card or not-card is cheaper over the term, was turned down.) For Octopus this means $5 off and the 2% card fee on every bill.
- The shopper assumptions are not inputs to the API: on autopay, on paperless, paying by card, credits claimed. Disclaimers are sentences built by code from the label's values with fixed wording, one for each: an autopay credit, a fee avoided by being on autopay, a card fee, a one-time fee, a one-time credit, a usage credit and how many bills earn it, a minimum usage fee and how many bills pay it, a term longer than 12 bills, and a label read on an earlier day than the latest run.
- The API stores and logs nothing from the shopper's file. Each bill is rounded to cents and a plan's total is the sum of its rounded bills.
- The Step 7 models were approved as proposed: `BillingPeriod` (one row of the shopper's file), `Bill` (in place of the draft `MonthlyCost`: bill number, the period's dates, kWh, cost), `PlanResult` (now with `requires_autopay`, `requires_paperless` and the date the label was read) and `CalculationResponse`.
- Step 8, the UI: one row per plan in a grid where every column sorts and filters. The owner looked at the page and asked for one addition: clicking a plan opens an area below it that shows the price for each month's billing period. It lists every bill of the term with its period, kWh and cost; clicking the plan again closes it. The columns as built: provider, plan, term, total, monthly average, the shopper's price per kWh, each bill (hidden until the cost group is opened), the label's three printed prices, the plan's disclaimers, requires autopay, requires paperless, cancellation fee, renewable %, and links to the label and to sign up.
- The grid no longer has a column for each bill. The row that opens below a clicked plan shows the bills.
- Version 1 has no place to record a person's decision about a held plan. Review is manual: a person looks at the review table, and once an edge case is handled in the model, the prompt or the calculation, its plans stop appearing there. A plan whose own label is wrong or out of date (Spark Sure Saver 12, a label whose prices differ from the export's) stays in the review table each day until its provider fixes it; it is not priced meanwhile.
- Recognising Oncor by the one meter-id prefix is accepted for version 1, without checking that every Oncor-served home has it.
- The wording check is not part of version 1. It was built and turned on (each rule's quoted `label_wording` had to be in the text inside the label's PDF, or the plan went to review), then taken out the same day at the owner's word: it is not needed for now and can be added later. The code is in git commit `633e21d`. What was measured on saved answers before building it: all 366 wordings in the evals, the Fable 5.2 and Sonnet 5.5 readings and three Haiku 5.5 runs were found in their labels' text once spaces and line breaks were ignored; in the Opus 5.5 readings 14 of 61 were not, because Opus joined a line and a sentence from separate places into one quote.
- Octopus Octo Simple 14 is left as it is: Power to Choose's English listing links to the Spanish label page, so the plan stays in the review table until the link is fixed.
- `kept_in_plans` is left as it is: true only for a plan that is in `plans` today from an earlier day's reading of its label.
- Hosting, which the spec does not cover. The app is for anyone to use, so its four parts are hosted. Claude proposed these and the owner said go:
  - The database: Neon's free plan. It goes idle after 5 minutes without use and takes about half a second to wake (Neon's own figure), so the first calculation after a quiet spell takes about 1 second instead of 0.3.
  - The API and the page: one Render web service that serves both, on the free plan while testing and the paid always-on plan (about $7 a month) before the link is shared. The free plan sleeps after 15 minutes without visitors and takes about a minute to wake.
  - The daily job: a Render cron job (about $1 a month), early morning Central. GitHub Actions was turned down: its run logs are public for a public repository, and it switches a schedule off after 60 days without activity. Whether provider sites refuse downloads from a data centre is not known until one trial run is made, with the owner's say; the owner's own computer is the fallback.
  - Left out of version 1: a limit on how often someone can call the API (a call takes 0.3 seconds and spends nothing on the Anthropic API), and a web address of the owner's own.
  - Render's and the other hosts' prices came from third-party guides and are to be confirmed on the hosts' own pages before signing up.
- The API serves the built page, so the page and `/calculate` share one address and one service. A `Dockerfile` builds that service: it builds the page, installs the Python packages, and copies in only the code the API imports. No secret is in the image; the host supplies the database address.

**2026-12-05**

- Hosting, step 2: the database is on Neon, in AWS US East 2 (Ohio), so the Render service goes in Ohio too. The three tables were created there from `db/schema.sql`, and the latest run (140 plans, 5 for review, the Oncor delivery rate) was copied from the owner's local database so the hosted service can be checked with real plans before the daily job runs there. The rows read back from Neon are identical to the local ones.
- The owner pasted Neon's own setup steps, which are written for JavaScript apps. Two were not run as written: `neon deploy` writes `DATABASE_URL` into `.env`, which would have pointed the local app, the tests and the daily job at the hosted database; and `neon init` adds JavaScript files to the project root and installs Neon's plugin into coding agents. Neither is needed: the app already reads its database address from `DATABASE_URL`. Neon's command-line tool is signed in on the owner's machine and was used only to fetch the database address, which was kept in memory.
- The local `.env` keeps the local database's address. The Neon address is not in `.env`, the repository or the Docker image; the host is given it in its own settings.
- Hosting, step 3: the owner created the Render web service, and the site is live at https://texas-residential-electric-plan-analyzer.onrender.com/ on the free plan. Checked from outside with a made-up usage report (not the owner's file): the page loads, a calculation returns the same 140 priced plans as the local database, a report from a meter that is not Oncor's is refused with the plain message, and plain HTTP is sent on to HTTPS. Render compresses the page's script on the way out (0.4 MB sent instead of 1.4 MB), so the API needs no compression of its own. The web service is given only the database address; the Anthropic key is not needed there, because only the daily job calls the Anthropic API.
- Hosting, step 4, first part: `Dockerfile.daily_job` builds the daily job as a hosted scheduled job. It holds the job's code and one windowless browser for the label links that are web pages, and runs as an ordinary user. Tested on the owner's machine without calling the Anthropic API or writing to a database: the job's code loads and reads the 140 stored plans from Neon, and every label link in the day's export (146 plans) was tried inside the container under a 512 MB memory limit. 128 downloaded. The 18 that failed also fail outside the container, so the provider sites were the cause that day: AP Gas & Electric refused the request (5 plans, HTTP 403), the label sites of Just Energy, Tara and Amigo did not answer (12 plans), and Octopus Octo Simple 14 is the known Spanish link. The container used up to 471 MB of the 512 MB, which is too close, so the hosted job gets a larger size. The downloads alone took 29 minutes, because each link to a site that does not answer waits out two 45-second tries.
- Hosting, step 4, the trial run: the owner created the Render cron job and started one run by hand on the evening of 2026-12-05. (A first try stopped at its first step, before any label or Anthropic call, because the job had been given the local database's address; the owner corrected it to Neon's.) The run took 38 minutes and wrote to Neon: 146 plans in the export, 143 stored, 20 review rows.
  - Render downloaded the same 128 labels the owner's machine did that day, and failed on the same 18. No provider site refused Render that had answered the owner's machine.
  - The keep-the-stored-plan rule was used for real for the first time: the 17 plans whose labels did not download (AP Gas & Electric, Just Energy, Tara, Amigo) were kept from their 2026-12-04 reading, are listed for review with the download error, and carry the note on the site that their label could not be downloaded on the latest update.
  - The other three review rows: Octopus Octo Simple 14 (the Spanish link), GoodEnergy 24 (label prices differ from the export's) and Spark Sure Saver 12 (price check). SmartGreen 9 and SmartGreen 24, held on 2026-12-04, are now stored.
  - The hosted site serves the 143 plans.
- Hosting, step 5: the owner turned the daily schedule on (the Render cron job runs at 11:00 UTC every day, which is 5 am Central in winter and 6 am in summer) and moved the web service to the paid always-on plan, both on the evening of 2026-12-05. The first scheduled run is due on the morning of 2026-12-06.

**2026-12-06**

- The first scheduled run of the daily job ran by itself at 5:00 am Central and wrote its results at 5:41 am: 146 plans in the export, 143 stored, 25 review rows. 121 labels were read that morning. 22 plans were kept from an earlier reading because their labels did not download: the same 17 as the evening before (AP Gas & Electric, Just Energy, Tara, Amigo), and Reliant's 5, whose links opened a web page that was not a label during the run. A Reliant label downloaded normally from the owner's machine four hours later, and from Render the evening before, so that looks like a passing condition on Reliant's site at that hour; one run is not enough to say. The three plans held and not priced are unchanged: Octopus Octo Simple 14, GoodEnergy 24 and Spark Sure Saver 12.

