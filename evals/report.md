# Eval build report

Written by `uv run python -m evals.compare`. Do not edit by hand.

- Labels: 145
- All three readers agree on every concrete field: 140
- Readers differed, settled by the owner: 5
- Readers differ, not settled: 0
- Not yet read by all three: 0
- Agreed, but different from the Step 1 hand-typed values: 10

Readers, in order: claude-fable-5-2, claude-opus-5-5, claude-sonnet-5-5.

## Readers differed, settled by the owner

- 0028 (Spark Energy / Sure Saver 12): `flagged` = `false`. Spark Sure Saver 12. One reader flagged it because the printed price looks wrong against the charges. That is the price check's job, not the flag's. Owner, 2026-12-03.
- 0032 (SmartEnergy / SmartGreen 9): `flagged` = `false`. SmartEnergy SmartGreen 9. One reader flagged it because the bill a claimed credit lands on depends on when it is claimed. The rule: a claimed credit is taken as claimed as soon as the label allows. Owner, 2026-12-03.
- 0033 (SmartEnergy / SmartGreen 12): `flagged` = `false`. SmartEnergy SmartGreen 12. Same as 0032. Owner, 2026-12-03.
- 0034 (SmartEnergy / SmartGreen 24): `flagged` = `false`. SmartEnergy SmartGreen 24. Same as 0032. Owner, 2026-12-03.
- 0086 (Payless Power / PTC 3 MONTH - POSTPAID): `flagged` = `false`. Payless PTC 3 Month. One reader flagged it for 'The price may change at the sole discretion of Payless Power'. The same sentence is on the other two Payless labels, which no reader flagged. Owner, 2026-12-03.


## Agreed, but different from Step 1

### 0009 (Abundance Energy / Confident Renter 6)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

### 0010 (Abundance Energy / Confident Renter 12)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

### 0011 (Abundance Energy / Straight Forward 12)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

### 0012 (Abundance Energy / Straight Forward 24)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

### 0013 (Abundance Energy / Straight Forward 36)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

### 0023 (Varsity Energy / TOUCHDOWN 24)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

### 0043 (Varsity Energy / TOUCHDOWN 12)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

### 0062 (Think Energy / Think Clean 12)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

### 0063 (Think Energy / Think Clean 24)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

### 0064 (Think Energy / Think Basic 3)

- `requires_paperless`
  - readers: `true`
  - step 1: `false`

