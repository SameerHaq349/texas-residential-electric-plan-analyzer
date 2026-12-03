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

One utility only. The message with the label names the utility (the delivery company, also called \
TDU or TDSP) this plan is listed for. Most labels cover a single utility's area. If a label has \
sections or columns for several utilities, read every value from the named utility's section.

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

Delivery charges are what the utility (for example Oncor Electric Delivery) charges to bring \
the power to the home: a fixed amount per bill and a rate per kWh. Labels treat them in one of \
three ways, and delivery_treatment records which:
- "printed": the label prints both numbers, for example "Oncor Electric Delivery Charges: $4.06 \
per billing cycle and 6.8673¢ per kWh". Put them in delivery_fixed_dollars and \
delivery_per_kwh_cents. The per-kWh rate is sometimes printed in dollars ("$0.068673 per kWh"): convert it.
- "passed_through_not_printed": the label says the charges are passed through to the customer \
without mark-up but gives no numbers ("TDU charges passed through as billed"). Leave both fields null.
- "included_in_plan_charges": delivery is already inside the plan's own charges. Either the label \
says so ("All delivery charges from your TDU are bundled into your Monthly Base Charge and per kWh \
rate"; such labels may print delivery lines of $0.00), or its pricing lists only the provider's \
base charge and energy charge, with no delivery lines and no statement that delivery charges are \
added or passed through ("Base Charge: Per Month ($) $4.95. Energy Charge: Per kWh (¢) All kWh \
14.7000¢" and nothing else). Leave both fields null.
Nearly every label has a general sentence that the price may change "to reflect actual changes in \
TDU charges". On its own that sentence does not mean delivery is passed through: a label that \
passes delivery through says so where it lists the charges.

usage_credits. A credit given on every bill where usage reaches a level ("$125 credit when usage \
is >= 1,000 kWh in a billing cycle", "Monthly Bill Credit: $125.00 Per billing cycle > 999 kWh"). \
The credit can carry a brand name ("Smart Choice Credit", "Power Perks Credit"). When a label lists \
two credits with different levels ("Residential Usage Credit 35.00 ... if usage >= 1000kWh" and \
"Additional Residential Usage Credit 15.00 ... if usage >= 2000kWh"), store them as two entries \
exactly as printed. The program adds every credit whose level is reached, so do not combine them.

minimum_usage_fee. A fee charged on bills where usage is below a level ("A Minimum Usage Fee of \
$4.99 will apply to billing cycles less than 400 kWh").

autopay_credit and no_autopay_fee. These are opposites, and a label usually has only one of them. \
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

USER_MESSAGE = (
    "Read the attached Electricity Facts Label and fill in the model. "
    "This plan is listed for the utility {utility}."
)
