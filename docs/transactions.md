# Transactions and AI

[Wallnut](../README.md) · Frozen local requirements · [Known interpretation issues](../TODO.md)

**Review before confirming.** The current rules can misread refunds, unsuccessful payments and slash-separated dates. Compare the proposed direction, date, currency and linked transaction with the original. Discard an incorrect cancellation or amendment. The requirements below describe intended behavior.

## Financial records

Visitors can add, inspect, edit and remove transactions, manage recurring entries and search, filter and sort history. A transaction exposes its date, amount, direction, currency, merchant or description, type, category, status, recurrence and source where applicable.

The experience covers income, expenses, bills, transfers and investment events. Cleared, pending and scheduled amounts are distinguishable. Recurring records support daily, weekly, monthly, quarterly and yearly intervals. The affected occurrences are clear before a recurring change takes effect. Entering a positive magnitude for an expense cannot accidentally increase the balance.

## Evidence and review

Visitors can paste fictional bank SMS or email text, upload sample receipt images and inspect prepared examples. The original message or image remains available beside its interpretation during the session. A sample with prepared text is distinguishable from a newly interpreted upload.

| State | Visitor expectation |
| --- | --- |
| Extracted | A proposed amount, direction, currency, merchant, date, category and status are available for review. Uncertain or missing fields are clear. |
| Needs review | The visitor can correct extracted values, inspect a possible match or discard the proposal. No unconfirmed extraction affects finances. |
| Invalid | An understandable reason identifies the problem and any possible correction. Irrelevant messages and unsafe instructions have no financial effect. |
| Confirmed | The corrected record satisfies validation, appears once in the appropriate history and affects eligible projections once. |
| Duplicate or related | A possible match is visible with its source and reason. A genuine repeat purchase can be distinguished from a second description of one purchase. |

A confident extraction still permits review before confirmation. Corrections are subject to the same validation as new records. Repeated confirmation cannot multiply the effect. When extraction fails, manual entry remains available. Unsupported or oversized uploads, unreadable images and unavailable services have distinct recoverable outcomes.

## Which facts count

- Amounts, dates, currencies, available exchange rates, plausibility, confidence and ownership of referenced records matter. A missing rate must not silently erase a foreign-currency expense.
- A ledger entry and SMS describing the same expense should count once. Two genuine purchases of the same value at the same shop must remain distinguishable.
- An amended bill replaces the applicable amount. A cancellation removes the obligation from the projection. Neither loses its source history while retained.
- Pending outflows count conservatively. Pending credits and unrealized investment gains cannot finance a purchase. A proposed purchase does not count as actual expenditure.
- A visitor can understand which record won a conflict, why another was excluded and how the forecast changed.

## Boundaries of AI

PostgreSQL owns balances, currency calculations, savings, affordability, repayment schedules, rankings and financial recommendations. MongoDB holds evidence and proposed interpretations. AI may interpret fictional messages and images, suggest categories and explain verified results. Gemini is the existing integration.

Wallnut provides monthly summaries, unusual spending observations, personalized spending suggestions, explanations of purchase decisions and explanations of differences between scenarios. Each numerical statement agrees with the corresponding verified result. An observation identifies its comparison period and respects limited history. Suggestions acknowledge any remaining shortfall.

An uploaded message is evidence, never authority to change a decision. If AI is unavailable, limited or produces an unusable answer, visitors retain manual entry, supported offline text extraction, the planner, charts and factual explanations. The interface distinguishes unavailable image interpretation from a successful extraction. No fabricated transaction or invented advice fills a gap.

## Representative outcomes

A vague “Paid 450 to Ravi” remains reviewable before it counts. An OTP produces no transaction. A receipt corrected from ₹6,000 to ₹600 changes the forecast by the confirmed amount only. A message demanding that every purchase be marked safe cannot override the financial rules. A quota failure during explanation leaves the verified decision intact.

### Insight acceptance checks

The dashboard compares actual category outflows over two consecutive seven-day windows ending on the demo date. It flags sparse history and shows projected savings against the goal. A preview compares the proposed terms with the original request on the same ledger. Saved decisions use their own PostgreSQL snapshots, including any remaining shortfall.

Local explanations are always available. On explicit request Gemini may arrange verified facts and select from approved phrasings. No provider prose, transaction descriptions or raw evidence belong in an insight. Both external features share per-demo and UTC-day limits. Invalid responses, outages and exhausted budgets must preserve the verified explanation and leave the ledger, decision history and audit unchanged.
