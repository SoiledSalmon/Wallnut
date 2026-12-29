# Wallnut local stabilization backlog

[Frozen scope](docs/product.md) · [Audit baseline](docs/baseline.md) · [How to verify](README.md#local-commands) · [Contribution guide](CONTRIBUTING.md)

**17 open · 1 completed at handoff.** P0 protects financial correctness, P1 covers reliability and integration, and P2 covers usability and maintainability. Items 01–05 were reproduced at `3aee6a3`. Item 06 is a code-review concern. The others are verification or maintenance work. Checkboxes track completion. Keep each ID stable and include the evidence when closing it.

## P0 · Financial correctness

- [ ] **01 · Match cancellation and amendment currencies.** A USD 3,500 AirNet cancellation dated 28 November matched Asha’s INR 3,500 bill. A different currency must never cancel or amend that bill. A valid same-currency match must still work. [Target resolution](buyorwait/gate.py#L42)
- [ ] **02 · Recognize unsuccessful payments.** “INR 500 payment failed at FreshMart on 18-11-2026. Amount not debited.” produced a cleared expense at 95% confidence. Failed, declined and explicitly negated debits must not be presented as successful. Distinguish actual debits followed by reversals. [Extraction](buyorwait/extract.py#L111)
- [ ] **03 · Preserve refund direction.** “INR 500 credited as refund for your bill on 19-11-2026.” became a scheduled −₹500 bill during validation. The reviewed and confirmed credit must increase the balance by ₹500 once. Genuine bills remain outflows. [Classification](buyorwait/extract.py#L130) · [Validation](buyorwait/gate.py)
- [ ] **04 · Count recurring outflows in spending suggestions.** In the modified dining fixture, ₹3,400 of eligible spending yielded a ₹1,250 reduction instead of the ₹1,700 half-spend cap for a sufficiently large shortfall. Reconcile occurrences in the preceding 30 days, currency conversion, exclusions and the remaining gap. [Planner](db/planner.sql#L194)
- [ ] **05 · Preserve explicit transaction dates.** “You spent Rs. 1,000 at FreshMart on 19/10/2026.” received the demo date of 20 November. Recognize the intended 19 October date. Clearly flag ambiguous or invalid dates for review. Preserve the documented fallback for missing dates. [Date parser](buyorwait/extract.py#L66)
- [ ] **06 · Resolve ambiguous targets.** With two matching same-currency purchases near the stated date, cancellation or amendment must not silently select the first record. The intended target must be clear before confirmation. [Matching](buyorwait/gate.py#L42)
- [ ] **07 · Retain regression coverage for 01–06.** Each fix has a failing-before, passing-after example, a valid control and a check of the final ledger or forecast where relevant. Include both accepted and discarded proposals. [Tests](tests)

## P1 · Functional completeness and reliability

- [ ] **08 · Verify live Gemini extraction.** With authorized credentials and fictional inputs, verify consent, SMS, email, receipt, correction, duplicate review and fallback. Confirm no external call occurs without consent.
- [ ] **09 · Verify live Gemini explanations.** Compare dashboard, purchase and scenario explanations against PostgreSQL facts. Check invalid replies, outages and shared quotas. No change to decision, ledger or history is allowed.
- [ ] **10 · Broaden receipt and message coverage.** Include unfamiliar layouts, discounts, GST, subtotal versus total, change returned, multiple dates, blurred photos and blank images. Uncertain fields remain correctable before posting.
- [ ] **11 · Verify launcher recovery.** Cover first start, second launch, occupied ports, locked logs, interrupted shutdown and restart. A running copy and its data must survive. The audit encountered a port conflict in a restricted environment. Ordinary Windows behavior still needs confirmation.
- [ ] **12 · Expand financial edge cases.** Check combined reversals, recurring edits, currency dates, month-end rounding, missed goals, deadlines and payments after day 90 against hand-calculated expectations.
- [ ] **13 · Reconcile every view after edits.** After a correction, removal or changed goal, compare dashboard, forecast, insights, a new decision and Under the Hood. Saved decisions retain their original inputs. Retrying an interrupted action must not duplicate it.

## P2 · Usability and maintainability

- [ ] **14 · Verify physical devices and browser engines.** Repeat the finance journey on a physical phone and another browser engine. Include touch chart inspection, file selection, editing, history and reset. Record device and browser versions.
- [ ] **15 · Complete manual accessibility review.** Check keyboard-only navigation, focus return, screen-reader labels, zoom, contrast, reduced motion and text alternatives for financial charts.
- [ ] **16 · Verify repeatable local dependencies.** Compare a fresh install and an existing installation after pulling dependency changes. Both should run the same checks without relying on developer-specific files or stale installation markers.
- [ ] **17 · Improve merchant and category recognition.** Check unfamiliar merchants, case, punctuation and Indian amount formats. Uncertain classifications must remain easy to identify and correct.
- [x] **18 · Publish the current handoff.** The [README](README.md), [demo](docs/demo.md), [baseline](docs/baseline.md) and this backlog capture the scope freeze, clone instructions, constraints, test results and known defects.

Deployment and new features are outside this list.
