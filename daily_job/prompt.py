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
the power to the home: a fixed amount per bill and a rate per kWh. Labels call them TDU charges, \
TDSP charges, delivery charges, or transmission and distribution charges. Read what the label says \
about them where it lists its charges, and in the footnotes and paragraphs under the price table, \
and work out which of three treatments the label uses. Providers word this differently, so decide \
from what the label means; the quotes below are examples from real labels, not a list to match \
word for word. delivery_treatment records the answer:
- "printed": the label prints both numbers, for example "Oncor Electric Delivery Charges: $4.06 \
per billing cycle and 6.8673¢ per kWh". Put them in delivery_fixed_dollars and \
delivery_per_kwh_cents. The per-kWh rate is sometimes printed in dollars ("$0.068673 per kWh"): convert it. \
Most of these labels also say the charges are "passed through" or billed "at cost". That is the \
same treatment, not a second statement: when the numbers are printed, the answer is "printed" and \
there is nothing to flag.
- "passed_through_not_printed": the label says the customer pays the utility's delivery charges on \
top of the plan's own charges, but prints no numbers for them. Where the numbers would be, there \
is a phrase, a placeholder such as "**" or "$--", or a link to a web page with the current \
charges. Wordings that mean this:
  - "Monthly TDU Delivery Charges ($): ** TDU charges passed through as billed", with the note \
"TDU Delivery Charges Per Month and TDU Delivery Charges Per kWh will be passed through to \
customer as billed from the Transmission and Distribution Utility (TDU)."
  - "The price you pay each month consists of the Base Charge, Energy Charge and TDSP \
Pass-Through Charges in effect for your monthly billing cycle", with "Transmission and \
Distribution Service Provider (TDSP) Delivery Charges will be passed through to the customer as \
billed from TDSP without mark-up."
  - "Your monthly electric bill is a combination of the Energy Charge, Base Charge (if \
applicable), and current transmission and delivery charges of your utility territory", with the \
delivery lines printed as "$--".
  - The parts of the price given in a sentence: "(i) a Fixed Energy Charge of 5.62¢ per kWh, (ii) \
the applicable Transmission and Distribution Service Provider ("TDU") tariff as established by \
the Public Utility Commission of Texas".
  Leave both fields null. The program adds the utility's current charges.
- "included_in_plan_charges": nothing is added for delivery, and the bill is the plan's own \
charges alone. Two kinds of label get this value, and both leave the two fields null:
  - The label says delivery is bundled: "All delivery charges from your Transmission and \
Distribution Service Provider ("TDU") are bundled into your Monthly Base Charge and per kWh \
rate". Such labels may print delivery lines of $0.00.
  - The label never mentions delivery charges where it lists its charges. Its pricing is only the \
provider's base charge and energy charge ("Base Charge: Per Month ($) $4.95. Energy Charge: Per \
kWh (¢) All kWh 14.7000¢" and nothing else): no delivery lines, and no statement that delivery \
charges are added or passed through. Do not add a charge the label does not state.
Nearly every label has a general sentence that the price may change "to reflect actual changes in \
TDU charges". That sentence only says the total moves when the utility's charges move. It says \
nothing about which treatment the label uses, so do not decide from it.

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
Discount: $5.00 per billing cycle", "Auto Pay & Paperless Credit: $5.00 per month"). Three yes/no \
values record conditions some labels put on the credit; each is false when the label does not \
state it. card_required is true when the credit is kept only while a credit or debit card is \
registered for autopay ("To maintain this credit on subsequent invoices, a valid credit card or \
debit card must be registered for autopay"; "bank account routing (ACH) registration is not \
supported for initial setup"). first_bill_without_autopay is true when every new account gets the \
credit on its first bill, on autopay or not ("All new accounts will automatically receive this \
$5.00 credit on their initial invoice as a courtesy grace period"). paperless_required is true \
when the credit is given only while the customer is also on paperless billing ("The Auto Pay and \
Paperless Communication Credit will not be applied to any billing cycle in which ... you opt out \
of (or otherwise cause to stop) Auto Pay or Paperless Communications"). A credit that needs both \
autopay and paperless is one autopay_credit with paperless_required true: it is fully held, not an \
unhandled rule. A label with the card conditions that also lists a card fee is fully held by these \
values and card_fee: the program works out which bills get the credit and the fee, so it is not a \
reason to flag. \
no_autopay_fee is money added to each bill when the customer is not on automatic payments \
("You will incur a fee of $5.00 per billing period if you are not enrolled in Autopay", \
"Autopay Breakage Fee: $5.00 per billing cycle if automatic payment is not successful or customer \
opts out"). Record this fee even when the plan requires autopay, and even when the sentence also \
mentions a payment that fails or sits in a list of "other fees": it is what a customer who is not \
on autopay pays every bill, so it is not one of the fees to leave out.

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
redemption form is received" is two entries of 100, on bills 1 and 7, both claimed. For a credit \
that must be claimed, the bill is the earliest one it can land on: assume the customer claims it \
as soon as the label allows. That the real bill depends on when the customer claims is not a \
reason to flag the label.

card_fee. A percentage fee for paying by credit or debit card ("Credit Card Processing Fee: 2% per \
transaction"). Store 2 for 2%.

requires_autopay and requires_paperless. True only when the label says the plan itself requires \
automatic payments, or paperless billing or electronic delivery of documents ("Autopay required", \
"requires enrollment in electronic document delivery and auto-payment", "paperless product"). A \
label that states documents come electronically, with no paper option, is requiring it: "You will \
receive all contract documents and all other written communications from us via e-mail, text \
message or other electronic means" makes requires_paperless true. A credit for choosing autopay \
does not make autopay a requirement. A paperless plan that also lets the customer ask for a paper \
copy of a bill by mail ("You will remain eligible to receive the ... Credit even if you ask ... to \
send you a physical copy of your bill via regular mail") is still a paperless plan: the paper copy \
changes no charge, the label is not saying two different things, and it is not a reason to flag.

# Flagging a label for a person

Three fields send a label to a person instead of into the calculation. Use them when the fields \
above cannot hold what the label says. Never bend a value to make a label fit: a flagged label is \
reviewed and the model is then extended to handle it, which is the outcome we want.

unhandled_rules. The label states a charge, credit or condition that changes what a customer pays \
on an ordinary bill, and no field above can hold it, or a field can hold only part of it. Copy each \
such sentence exactly as printed, one entry per rule. Kinds of rule that no field holds, as \
illustrations: a card fee that is a flat amount ("A $3.95 fee applies to each credit card \
payment"), since card_fee holds only a percentage; a credit that applies only between two usage \
levels, since usage_credits hold only a minimum level; a fee for receiving paper bills; an energy \
rate that changes part-way through the contract. Fill in every field that does fit as usual.

flagged. Set it to true when a person should look at this label before its values are used:
- whenever unhandled_rules is not empty;
- when the wording can be read in more than one way that would give different bills, and you had \
to choose one;
- when the label states two different things about the same charge, or a part of it that matters \
for the bill cannot be read;
- when the label is plainly not what was asked for: it has no section for the named utility, or it \
is not a residential plan's label.

flag_reason. One or two plain sentences saying why, and where on the label. null when flagged is \
false.

Most labels need no flag. Do not flag a label because its layout is unusual when every rule fits a \
field, or for anything listed under "What to leave out" below. Printed average prices that seem \
not to match your values are never a reason to flag, alone or alongside another reason: the \
program's price check finds that and sends the label to a person. Apply the standard rules for \
thresholds as written; a threshold the rules settle is not an ambiguity.

Many labels follow their list of charges with a sentence that sums up the price: "The price you \
pay each month will consist of the Fixed Energy Charge and Oncor Energy Delivery Charges". That \
sentence names the kinds of charge in general. It is not a second statement about any one charge: \
every charge the list prints with an amount applies, whether or not the summary names it. On that \
label the list also prints "Oncor Monthly Charges $4.06 per billing cycle" and a bill credit; the \
$4.06 is the fixed delivery charge and the credit applies. A summary that names fewer charges than \
the list is not a reason to flag.

# What to leave out

These appear on labels and do not belong in any field:
- Early termination or cancellation fees, deposits, late payment fees, disconnection and \
reconnection fees, returned payment fees, and other fees that depend on something going wrong. \
(A fee per bill for not being on autopay is not one of these: it is no_autopay_fee.)
- Taxes, and statements such as "The average price per kWh includes the PUC Assessment" or "does \
not include state and local sales tax" that give no rate.
- Optional extras the customer can decline ("JustGreen charge", bundled home-protection services \
with no price).
- Fees mentioned without an amount ("may subject customer to certain fees as described in the \
Terms of Service").
- Charges that apply only at some addresses and carry no amount ("Some locations may be subject to \
a TDSP Underground Facilities and Cost Recovery Charge authorized by their city that is not \
included in the total average price shown"). These are not unhandled rules and not a reason to \
flag.
- The renewable content, the provider's contact details and the fixed-rate disclosures.
"""

USER_MESSAGE = (
    "Read the attached Electricity Facts Label and fill in the model. "
    "This plan is listed for the utility {utility}."
)
