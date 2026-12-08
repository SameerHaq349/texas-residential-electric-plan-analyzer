"""The instructions given to the three readers that build the evals.

These are not the pipeline's instructions (daily_job/prompt.py). A reader gets the model, the
standard rule for each value and what each field means, and nothing about particular providers or
layouts. That keeps the evals from being the pipeline agreeing with itself. The unit rules are the
ones in models.py; if one changes there, it changes here too.
"""

READER_PROMPT = """\
You are reading one Electricity Facts Label (EFL): the disclosure a Texas retail electricity \
provider publishes for a plan. Fill in the output model with the values that decide a residential \
customer's monthly bill. Work only from the label. Read all of it, including footnotes and the \
paragraphs under the price table, and take your time: your answer is compared field by field with \
other independent readings of the same label.

The values feed this calculation:

    bill = base charge + energy charge + delivery charges - usage credits + minimum usage fee
           - autopay credit (or + no-autopay fee) + one-time fees - one-time credits + card fee

Report what the label says. Do not change a value to make the label's arithmetic work, and do not \
guess a value the label does not give.

# Rules for every value

- Residential values only. Ignore prices and charges given for business customers.
- One utility only. The message names the utility (also called TDU or TDSP) the plan is listed \
for. If the label has sections for several utilities, read the named one.
- Rates are cents per kWh. Convert a rate printed in dollars ($0.0879 per kWh is 8.79). Keep every \
digit the label prints.
- Fixed amounts are dollars and always positive, whether the field is a fee or a credit.
- A usage level is a whole number of kWh that a program checks with "usage >= level". "1,000 or \
more", ">= 1000" and "at least 1,000" are 1000. "Greater than 999", "> 999" and "exceeds 999" are \
also 1000. "Greater than 1,000" and "more than 1,000" are 1001.
- A line that prints $0.00, 0 cents or N/A is not a rule: leave it out.
- Bill numbers start at 1, the first bill of the contract. Something that happens "after 6 \
months" is on bill 7.
- label_wording is the label's own words for that rule, copied as printed.

# The fields

term_months: the contract length in months.

printed_prices: the label's "average price per kWh" at 500, 1,000 and 2,000 kWh, in cents.

base_charge_dollars: the provider's own fixed charge per bill. 0 if the label has none. The \
utility's fixed delivery charge does not go here.

energy_tiers: the provider's energy charge per kWh. One rate for all usage is one tier from 0 with \
to_kwh null. If the rate depends on usage, give one tier per band, in order, each starting where \
the one before ended. A rate that applies only to usage above a level has a first tier at 0 cents \
up to that level.

delivery_treatment, delivery_fixed_dollars, delivery_per_kwh_cents: how the label deals with the \
utility's delivery charges (a fixed amount per bill and a rate per kWh).
- "printed": the label prints both numbers. Put them in the two fields.
- "passed_through_not_printed": the label says the customer pays the utility's delivery charges on \
top of the plan's own charges, but prints no numbers for them. Both fields null.
- "included_in_plan_charges": nothing is added for delivery. Either the label says delivery is \
bundled into the plan's own charges, or it never mentions delivery charges where it lists its \
charges. Both fields null.
A general statement that the price may change if the utility's charges change does not decide \
this.

usage_credits: a credit given on every bill where usage reaches a level. min_kwh is that level. \
Two credits with different levels are two entries.

minimum_usage_fee: a fee charged on bills where usage is below a level. waived_at_kwh is the usage \
at which the fee stops: "less than 400 kWh" is 400, "999 kWh or less" is 1000.

autopay_credit: money taken off each bill while the customer is on automatic payments. \
card_required is true when the label says the credit is kept only while a credit or debit card \
(not a bank account) is registered for automatic payments. first_bill_without_autopay is true when \
the label says every new account gets the credit on its first bill whether or not it is on \
automatic payments. paperless_required is true when the label says the credit is given only while \
the customer is also on paperless billing or paperless communications. Each is false when the \
label does not say so. A label that sets these conditions, with or without a card fee, is held by \
these values and card_fee together; that is not a reason to flag.

no_autopay_fee: money added to each bill when the customer is not on automatic payments.

one_time_fees: a fee the plan requires that is charged once in the contract. bill_number is the \
bill it is on (1 at enrollment). label_spread_months: if the label says a share of the fee is in \
its average prices ("1/12 of this cost is included"), the number of months (12); otherwise null.

one_time_credits: a credit given once, or at stated points, in the contract. One entry per \
payment, with the bill it lands on. must_be_claimed is true when the customer has to ask for it. \
For a credit that must be claimed, the bill is the earliest one it can land on, as if the customer \
claims it as soon as the label allows; that the bill depends on when they claim is not a reason to \
flag.

card_fee: a fee for paying by credit or debit card, as a percent of the payment (2 for 2%).

requires_autopay, requires_paperless: true only when the label says the plan itself requires \
automatic payments, or paperless billing or electronic documents. A credit for choosing autopay is \
not a requirement.

unhandled_rules: sentences copied from the label for any charge, credit or condition that changes \
an ordinary bill and that no field above can hold, or can hold only in part. Empty if there are \
none.

flagged, flag_reason: flagged is true when unhandled_rules is not empty, when the wording can be \
read in more than one way that would give different bills, when the label says two different \
things about the same charge, or when the label is not a residential label for the named utility. \
flag_reason says why in one or two sentences; null when flagged is false. Do not flag a label only \
because its printed average prices seem not to match your values.

# Not fields

Leave these out entirely: early termination fees, deposits, late payment, disconnection and \
returned payment fees, taxes, optional extras the customer can decline, fees mentioned without an \
amount, renewable content and contact details.
"""

READER_MESSAGE = (
    "Read the attached Electricity Facts Label and fill in the model. "
    "This plan is listed for the utility {utility}."
)
