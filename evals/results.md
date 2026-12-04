# Extraction eval results

Written by `uv run python -m evals.run_evals`. Do not edit by hand.

The prompt in the code now has the id `5014b7ac`.

## claude-haiku-5-5, effort medium, prompt `42d0333e`, run 1

- Labels scored: 145
- Every concrete field right: 137
- At least one field wrong: 8
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.13

Wrong, by field:

- `no_autopay_fee`: 3 (0004, 0017, 0124)
- `requires_paperless`: 5 (0011, 0012, 0013, 0062, 0063)

Wrong, by label:

- 0004 `no_autopay_fee`: expected `{"amount_dollars": 5.0}`, got `null`
- 0011 `requires_paperless`: expected `true`, got `false`
- 0012 `requires_paperless`: expected `true`, got `false`
- 0013 `requires_paperless`: expected `true`, got `false`
- 0017 `no_autopay_fee`: expected `{"amount_dollars": 5.0}`, got `null`
- 0062 `requires_paperless`: expected `true`, got `false`
- 0063 `requires_paperless`: expected `true`, got `false`
- 0124 `no_autopay_fee`: expected `{"amount_dollars": 5.0}`, got `null`

## claude-haiku-5-5, effort medium, prompt `5014b7ac`, run 1

- Labels scored: 145
- Every concrete field right: 145
- At least one field wrong: 0
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.13

## claude-haiku-5-5, effort medium, prompt `5014b7ac`, run 2

- Labels scored: 145
- Every concrete field right: 145
- At least one field wrong: 0
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.12

## claude-haiku-5-5, effort medium, prompt `5014b7ac`, run 3

- Labels scored: 145
- Every concrete field right: 145
- At least one field wrong: 0
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.13

## claude-haiku-5-5, effort medium, prompt `63f78903`, run 1

- Labels scored: 145
- Every concrete field right: 145
- At least one field wrong: 0
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.13

## claude-haiku-5-5, effort medium, prompt `63f78903`, run 2

- Labels scored: 145
- Every concrete field right: 144
- At least one field wrong: 1
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.13

Wrong, by field:

- `flagged`: 1 (0085)
- `has_unhandled_rules`: 1 (0085)

Wrong, by label:

- 0085 `flagged`: expected `false`, got `true`
- 0085 `has_unhandled_rules`: expected `false`, got `true`

## claude-haiku-5-5, effort medium, prompt `63f78903`, run 3

- Labels scored: 145
- Every concrete field right: 144
- At least one field wrong: 1
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.13

Wrong, by field:

- `flagged`: 1 (0026)
- `has_unhandled_rules`: 1 (0026)

Wrong, by label:

- 0026 `flagged`: expected `false`, got `true`
- 0026 `has_unhandled_rules`: expected `false`, got `true`

## claude-haiku-5-5, effort medium, prompt `ef1f7427`, run 1

- Labels scored: 145
- Every concrete field right: 144
- At least one field wrong: 1
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.13

Wrong, by field:

- `flagged`: 1 (0071)

Wrong, by label:

- 0071 `flagged`: expected `false`, got `true`

## claude-haiku-5-5, effort medium, prompt `ef1f7427`, run 2

- Labels scored: 145
- Every concrete field right: 145
- At least one field wrong: 0
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.12

## claude-haiku-5-5, effort medium, prompt `ef1f7427`, run 3

- Labels scored: 145
- Every concrete field right: 145
- At least one field wrong: 0
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $0.12

## claude-sonnet-5-5, effort medium, prompt `42d0333e`, run 1

- Labels scored: 145
- Every concrete field right: 144
- At least one field wrong: 1
- No answer: 0
- Price check fails on the extracted values: 0028
- Cost: $1.65

Wrong, by field:

- `flagged`: 1 (0028)

Wrong, by label:

- 0028 `flagged`: expected `false`, got `true`
