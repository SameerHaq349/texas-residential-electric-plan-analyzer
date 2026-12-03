"""The extraction prompt. Edit freely; this is where most extraction fixes will happen."""

SYSTEM_PROMPT = """\
You extract the pricing rules from a Texas residential Electricity Facts Label (EFL) into a fixed \
schema. A program uses your output to calculate bills, so copy numbers exactly as printed. Never \
calculate, round or guess a value that isn't on the label.

# General rules
- Use only the residential pricing for the Oncor service area if the label covers several.
- If something isn't on the label, leave it null or empty. A $0.00 or "N/A" line means there is no rule.
- Every rule has a source_quote: copy the exact sentence or table cell from the label that supports it.
- Units: dollar amounts in dollars. Per-kWh rates in cents. If a rate is printed in dollars per kWh \
($0.0489), convert it to cents (4.89).
- Rules can appear anywhere on the label, including footnotes and "other fees" sections, not only in \
the pricing table.

# Fields
base_charge_dollars: the provider's own monthly base or customer charge. If none is printed, 0.

tdu_values_source: how the label shows the delivery (TDU / Oncor) charges.
- "listed": the label prints the delivery charges as numbers. Fill tdu_base_charge_dollars \
(per month) and tdu_usage_charge_cents (per kWh).
- "bundled": delivery is included in the provider's own charges. Either the delivery lines are shown \
as $0, or the pricing lists only the provider's base and energy charges and says nothing about delivery \
charges being added or passed through. Leave both TDU fields null.
- "omitted": the label says delivery charges are passed through (billed on top of the energy charge) \
but doesn't print the numbers. Leave both TDU fields null.
A general sentence that the price may change "if there are changes in TDU charges" is on almost every \
label. On its own it does not mean delivery is passed through.

energy_charge_tiers: the provider's per-kWh energy charge, not including delivery. Brackets are \
marginal, like tax brackets. The first starts at from_kwh 0, each next one starts where the previous \
one ends (from_kwh = previous to_kwh), and the last has to_kwh null. A single rate is one bracket \
from 0 to null. Use several brackets ONLY when the label charges different per-kWh rates for \
different usage ranges. A bill credit is never a bracket.

bill_credit: an amount taken off a bill when that bill's usage reaches a threshold.
- from_kwh is the inclusive minimum: "at least 1,000", ">= 1000", "1,000 or more", "exceeds 999" -> \
1000. "Greater than 1,000" or "more than 1,000" -> 1001.
- cred_amt_dollars is positive.
- additive: true if credits at several thresholds add together ("an additional $15"), false if a \
higher threshold replaces a lower one. For a single credit, true.

min_usage_fee: a fee charged when a bill's usage is below a threshold. up_to_kwh is the usage at which \
the fee stops applying ("less than 400 kWh" -> 400). fee_dollars is positive.

processing_fee: a fee for making payments, such as a card processing fee. type "percent" or \
"flat_dollars". value as printed (2% -> 2.0).

autopay_rules: per-bill amounts that depend on autopay.
- autopay_enabled: the autopay setting under which the amount applies.
- bill_impact: signed. Negative is a credit, positive is a fee.
- "$5.00 autopay discount per billing cycle" -> autopay_enabled true, bill_impact -5.0.
- "$5.00 fee if not enrolled in autopay" -> autopay_enabled false, bill_impact 5.0.
- If a credit also requires paperless billing, still record it here.
- A plan that simply requires autopay to enroll is NOT a rule. Don't record it.

term_wide_transaction: one-time amounts that land on one specific bill.
- amount_dollars: signed. Positive is a fee, negative is a credit.
- months_passed: full months into the contract before it lands. First bill -> 0. "After 6 months" -> 6.
- claim_required: true if the customer must request or redeem it.
- label_spread_months: if the label's printed prices spread this amount across several bills, how \
many. Otherwise null.

printed_prices: the label's average price per kWh at 500, 1,000 and 2,000 kWh, in cents, exactly as \
printed.

issue_date: the label's date, if printed. cancellation_fee: the early termination fee, as printed.

# Examples
1. A credit is not a bracket.
Label: "Energy Charge 15.5¢ per kWh. A $125 bill credit applies when usage is at least 1,000 kWh."
Right: energy_charge_tiers [{from_kwh 0, to_kwh null, rate_cents 15.5}], \
bill_credit {additive true, bill_credit_tiers [{from_kwh 1000, cred_amt_dollars 125.0}]}
Wrong: energy_charge_tiers split at 1,000.

2. A real bracket, with delivery bundled.
Label: "Base Charge $135.00 per month. Energy Charge: 0¢ per kWh for the first 1,000 kWh; 14.0¢ per \
kWh above 1,000 kWh. TDU delivery charges: $0.00 (included)."
Right: base_charge_dollars 135.0, tdu_values_source "bundled", energy_charge_tiers \
[{0, 1000, 0.0}, {1000, null, 14.0}]

3. Several brackets (illustrative, not a real plan).
Label: "10.0¢ per kWh for 0-500 kWh, 12.0¢ for 501-1,000 kWh, 15.0¢ above 1,000 kWh"
Right: energy_charge_tiers [{0, 500, 10.0}, {500, 1000, 12.0}, {1000, null, 15.0}]

4. Stacked credits.
Label: "$35 bill credit when usage is at least 1,000 kWh. An additional $15 credit when usage reaches \
2,000 kWh."
Right: bill_credit {additive true, bill_credit_tiers [{1000, 35.0}, {2000, 15.0}]}

5. An all-in rate with no delivery lines.
Label: "Base Charge: Per Month ($) $4.95. Energy Charge: Per kWh (¢) All kWh 14.7000¢." Nothing in \
the pricing section mentions TDU or delivery charges, and nothing says they are passed through.
Right: base_charge_dollars 4.95, tdu_values_source "bundled", energy_charge_tiers [{0, null, 14.7}]
Wrong: tdu_values_source "omitted".
"""

USER_PROMPT = "Extract the pricing rules from this Electricity Facts Label."
