# Step 1 findings: what the labels contain and how the bill is calculated

Source: the 145 label PDFs in `/Users/sameerhaq/Documents/vua/EFLS` (38 providers, terms from 3 to
60 months, label dates from 23 Sep to 1 Dec 2026). Every label was read and its values typed into
`analysis/label_facts/NNNN.json`.

## Result

| Check | Result |
|---|---|
| Labels whose three printed prices are reproduced by the calculation | **144 of 145** |
| Labels held for human review | **1** (Spark Sure Saver 12, see the decisions below) |
| Example bills printed on labels ("If you use 300 kWh, you will be billed $44.57") reproduced to the cent | **30 of 30** |

The full table, with your six columns per label, is `analysis/validation.csv`. To rebuild it:
`uv run python -m analysis.validate_labels`.

A price matches when the calculated value rounds to the printed one (printed prices have one
decimal, so within 0.05¢). Many labels sit right on a rounding edge: about 20 land on x.x499 at
2,000 kWh (Reliant, Direct Energy, Cirro, Discount Power), and one lands exactly on a half
(Texas Instant 12: 13.75, printed 13.8).

## The calculation

One formula covers every label. For one bill:

```
bill = base charge
     + energy charge            (rate x kWh; one label has two tiers)
     + delivery charge          (fixed amount + rate x kWh)
     - usage credits            (when usage reaches the credit's minimum)
     + minimum usage fee        (when usage is below the fee's limit)
     - autopay credit           (when on autopay)   or   + no-autopay fee (when not)
     + one-time fees and credits that fall on this bill
     + card fee                 (a percentage of the bill, when paying by card)
```

The label's printed average price is the same formula divided by kWh, with these assumptions,
which I found by reproducing the printed prices:

- The shopper is on autopay. Autopay credits are included; no-autopay fees are not.
- A one-time fee is spread over the number of months the label states (1/12 per month).
- Credits the shopper must claim are left out.
- Card fees are left out.

The code is `calculation.py`: `label_average_price_cents` for the label's version and `term_bills`
for what a shopper is billed each month of a term.

## Every kind of charge, credit and fee found

| What | Labels | Providers | In printed prices? | Example wording |
|---|---|---|---|---|
| Energy charge, one rate | 144 | all | yes | "Energy Charge: 5.0296¢ per kWh" |
| Energy charge, two tiers | 1 | Texans Choice (0040) | yes | "*The Energy Charge is only applicable to usage above 1000 kWh in a billing cycle." |
| Base charge above $0 | 44 | 12 providers; $2.00, $4.00, $4.95, $5.00, and $135.00 on 0040 | yes | "Base Charge: $5.00 per billing cycle" |
| Delivery, numbers printed | 116 | 31 providers | yes | "Oncor Electric Delivery Delivery Charges: $4.06 per billing cycle and 6.8673¢ per kwh" |
| Delivery, passed through but no numbers printed | 27 | Cirro, Discount Power, Express, Veteran, Southern Federal, Ranchero, Constellation (0121) | yes | "TDU charges passed through as billed" |
| Delivery bundled into the plan's own charges, and the label says so | 1 | Texans Choice (0040) | yes | "All delivery charges from your TDU are bundled into your Monthly Base Charge and per kWh rate." |
| Delivery never mentioned among the charges, so none is added | 1 | TriEagle (0089) | yes | "Base Charge: Per Month ($) $4.95" and "Energy Charge: Per kWh (¢) All kWh 14.7000¢", and nothing else |
| Usage credit | 12 | Express (0002, 0031), Spark (0028), Budget Power (0029), Chariot (0037), Constellation (0038, 0141), AP G&E (0074, 0077), Just Energy (0127), Amigo (0131), Tara (0133) | yes | "$125 credit when usage is >= 1,000 kWh in a billing cycle" |
| Two usage credits that add together | 2 | Constellation (0038, 0141) | yes | "Residential Usage Credit 35.00 ... if usage >= 1000kWh" and "Additional Residential Usage Credit 15.00 ... if usage >= 2000kWh" |
| Autopay credit | 15 | Octopus (5), Energy Texas (5), Rhythm (5) | yes | "Auto Pay & Paperless Credit: $5.00 per month" |
| Fee when not on autopay | 15 | Direct Energy (5), Infuse (5), Revolution (5) | no | "You will incur a fee of $5.00 per billing period if you are not enrolled in Autopay." |
| Minimum usage fee | 3 | Just Energy (0127), Amigo (0131), Tara (0133) | cannot tell | "A Minimum Usage Fee of $4.99 will apply to billing cycles less than 400 kWh." |
| One-time fee | 3 | Just Energy (0145), Tara (0132), Amigo (0135) | 1/12 of it | "One-time GoodBundle set up and carbon offset purchase: $49.99. For purposes of this EFL, 1/12 of this set up cost is included in the average prices above." |
| One-time credits the shopper must claim | 3 | SmartEnergy (0032, 0033, 0034) | no | "A $100 credit will reflect on the first bill after you contact SmartEnergy ... The second $100 credit will be applied after 6 months and the redemption form is received" |
| Card processing fee | 5 | Octopus (5) | no | "Credit Card Processing Fee: 2% per transaction" |

96 of the 145 labels are the plain case: one energy rate, a base charge (often $0) and delivery,
with nothing else.

## What the printed prices cannot confirm

These values do not change the price at 500, 1,000 or 2,000 kWh, so the check above says nothing
about whether they were read correctly. They are covered by unit tests with hand-worked numbers,
and they are what the Step 4 evals need to cover.

| Value | Why it is invisible |
|---|---|
| Minimum usage fee ($4.99 below 400 kWh) | 500 kWh is already above the limit |
| Fee when not on autopay | Labels assume autopay |
| Credits the shopper must claim | Labels leave them out |
| Card processing fee | Labels leave it out |
| The exact minimum of a usage credit | Any minimum between 501 and 1,000 gives the same three prices |

One partial exception: the Infuse and Revolution labels print three example bills each (at 300,
900 and 1,400 or 1,776 kWh). These confirmed that their no-autopay fee is not part of a normal bill.

## Decisions (owner, 2026-12-02)

1. **A label whose wording and arithmetic disagree goes to human review.** Spark Sure Saver 12
   (0028) says its $100 credit applies when usage is "greater than 1,000 kWh", which the standard
   rule stores as 1001. But its printed price at exactly 1,000 kWh (7.8¢) only works if the credit
   applies at 1,000; following the wording gives 17.76¢. The wording is followed, the price check
   fails, and the label is stored in a review table instead of the plans table. With 1000 in place
   of 1001 it matches, which is how the Step 1 table first reached 145 of 145.
2. **Delivery charges.** The numbers printed on a label are used only to check that label. A
   shopper's bill uses one current Oncor rate for every plan, except the two with delivery inside
   their own charges. The labels are a snapshot: 110 print 6.8673¢, Octopus prints 6.97¢ on all
   five of its labels, and GoodEnergy 24 (0112, dated 23 Sep) prints 6.0295¢.
3. **Shopper assumptions.** On autopay, and credits that must be claimed are claimed. The UI shows
   a disclaimer on each plan where these change the numbers.

**Octopus's autopay credit and card fee** (handled in the model, 2026-12-03). Every new account
gets the $5 credit on the first bill. From the second bill it needs a credit or debit card
registered for autopay (a bank account is not accepted at setup), and the label lists a 2% credit
card fee. The autopay credit carries two yes/no values for this (`card_required`,
`first_bill_without_autopay`) and the bill calculation applies them. For the default shopper (on
autopay, by card) every bill has $5 off and the 2% fee: about $2.40 a month at 1,000 kWh. The fee
is more than the credit on a bill over $250; whether to price the cheaper choice is for Step 7.

**Energy Texas's and Rhythm's autopay and paperless credit** (handled in the model, 2026-12-04).
The $5 credit is not applied in a billing cycle where the customer has stopped autopay or
paperless communications. The autopay credit carries a third yes/no value for this
(`paperless_required`), the shopper is assumed to be on paperless, and the bill calculation gives
the credit only when both hold. The label also lets the customer ask for a paper copy of a bill
by mail without losing the credit; that changes no charge.

## What the extraction will have to cope with (for the Step 3 prompt)

- **Rates printed in dollars per kWh**, not cents: Atlantex, AE Texas, Southern Federal, Ranchero
  (14 labels). "$0.0879 per kWh" is 8.79¢.
- **Zero-dollar and N/A lines are not rules.** Spark and Texans Choice print "Minimum Usage Fee
  $0.00 ... if usage < 1000 kWh" on every label; Texas Instant prints two $0.00 usage credits;
  Chariot prints "N/A"; Constellation 0121 has "A Minimum Usage Fee of $ 0".
- **No base charge line at all** on Frontier, Companion, Gexa, Just Energy, Tara, Amigo and
  Constellation labels. That means $0.
- **Thresholds are worded many ways** for the same thing: "> 999 kWh", "exceeds 999 kWh",
  ">= 1000 kWh", "equal or greater than 1000 kWh", "meets or exceeds 1,000 kWh". All are 1000.
- **Small-commercial numbers on residential labels.** Spark and Texans Choice print a second set
  of prices and delivery charges for small commercial customers.
- **Garbled text.** The Atlantex and AE Texas PDFs lose letters when their text is pulled out
  ("lectricit Fact Lael"); the page itself reads fine. AP G&E, Southern Federal and Ranchero put
  the values far from their labels in the text. The PDF itself should go to the model, not the
  extracted text.
- **One Spanish label** in the set: Octopus Octo Simple 14 (0054).
- **The provider or term is sometimes not in the heading.** Payless Power labels are headed only
  "PTC 12 MONTH - POSTPAID"; Atlantex and AE Texas plan names do not include the term.
- **Requirements that are not charges:** autopay required (12 labels: Direct Energy, CleanSky,
  Varsity, Think), paperless required (28 labels), not available through brokers (7 labels).
- **Prices printed without a decimal:** "10¢" on 0145, "12" on 0106.
- **"The average price per kWh includes the PUC Assessment"** appears on 18 labels (Direct
  Energy, BKV, AP G&E, Champion) with no rate given. All 18 match without adding anything for it.
- **Add-ons with no price:** Constellation 0141 bundles home-protection services; the Just Energy
  family mentions an optional "JustGreen charge" that is not in the price.

## What Step 2 needs from this

The calculation uses exactly these values, so these are what must be extracted and stored:

- base charge (dollars)
- energy charge tiers: from kWh, to kWh, rate (cents)
- delivery: how the label treats it (numbers printed, passed through without numbers, or inside
  the plan's charges), fixed amount (dollars), rate (cents per kWh)
- usage credits: minimum kWh, amount (dollars)
- minimum usage fee: the kWh at which it stops applying, amount (dollars)
- autopay credit (dollars per bill) and no-autopay fee (dollars per bill)
- one-time items: amount, which bill it falls on, whether it must be claimed, and how many months
  the label spreads it over
- card fee (percent)
- the three printed average prices, for the validation check

Also worth storing because a shopper needs to see them, though no bill depends on them: term,
label date, requirements (autopay, paperless), and the early termination fee.
