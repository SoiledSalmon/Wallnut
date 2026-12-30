# Wallnut local stabilization backlog

[Frozen scope](docs/product.md) · [Audit baseline](docs/baseline.md) · [How to verify](README.md#local-commands) · [Contribution guide](CONTRIBUTING.md)

**4 open · 14 completed.** P0 protects financial correctness, P1 covers reliability and integration, and P2 covers usability and maintainability. Items 01–05 were reproduced at `3aee6a3`. Item 06 was subsequently reproduced in a regression test. The others are verification or maintenance work. Checkboxes track completion. Keep each ID stable and include the evidence when closing it.

## P0 · Financial correctness

- [x] **01 · Match cancellation and amendment currencies.** A USD 3,500 AirNet cancellation dated 28 November matched Asha’s INR 3,500 bill. A different currency must never cancel or amend that bill. A valid same-currency match must still work. [Target resolution](buyorwait/gate.py#L42)
- [x] **02 · Recognize unsuccessful payments.** “INR 500 payment failed at FreshMart on 18-11-2026. Amount not debited.” produced a cleared expense at 95% confidence. Failed, declined and explicitly negated debits must not be presented as successful. Distinguish actual debits followed by reversals. [Extraction](buyorwait/extract.py#L111)
- [x] **03 · Preserve refund direction.** “INR 500 credited as refund for your bill on 19-11-2026.” became a scheduled −₹500 bill during validation. The reviewed and confirmed credit must increase the balance by ₹500 once. Genuine bills remain outflows. [Classification](buyorwait/extract.py#L130) · [Validation](buyorwait/gate.py)
- [x] **04 · Count recurring outflows in spending suggestions.** In the modified dining fixture, ₹3,400 of eligible spending yielded a ₹1,250 reduction instead of the ₹1,700 half-spend cap for a sufficiently large shortfall. Reconcile occurrences in the preceding 30 days, currency conversion, exclusions and the remaining gap. [Planner](db/planner.sql#L86)
- [x] **05 · Preserve explicit transaction dates.** “You spent Rs. 1,000 at FreshMart on 19/10/2026.” received the demo date of 20 November. Recognize the intended 19 October date. Clearly flag ambiguous or invalid dates for review. Preserve the documented fallback for missing dates. [Date parser](buyorwait/extract.py#L66)
- [x] **06 · Resolve ambiguous targets.** With two matching same-currency purchases near the stated date, cancellation or amendment must not silently select the first record. The intended target must be clear before confirmation. [Matching](buyorwait/gate.py#L42)
- [x] **07 · Retain regression coverage for 01–06.** Each fix has a failing-before, passing-after example, a valid control and a check of the final ledger or forecast where relevant. Include both accepted and discarded proposals. [Tests](tests)

## P1 · Functional completeness and reliability

- [ ] **08 · Verify live Gemini extraction.** With authorized credentials and fictional inputs, verify consent, SMS, email, receipt, correction, duplicate review and fallback. Confirm no external call occurs without consent.
- [ ] **09 · Verify live Gemini explanations.** Compare dashboard, purchase and scenario explanations against PostgreSQL facts. Check invalid replies, outages and shared quotas. No change to decision, ledger or history is allowed.
- [x] **10 · Broaden receipt and message coverage.** Include unfamiliar layouts, discounts, GST, subtotal versus total, change returned, multiple dates, blurred photos and blank images. Uncertain fields remain correctable before posting.
- [x] **11 · Verify launcher recovery.** Cover first start, second launch, occupied ports, locked logs, interrupted shutdown and restart. A running copy and its data must survive. The audit encountered a port conflict in a restricted environment.
- [x] **12 · Expand financial edge cases.** Check combined reversals, recurring edits, currency dates, month-end rounding, missed goals, deadlines and payments after day 90 against hand-calculated expectations.
- [x] **13 · Reconcile every view after edits.** After a correction, removal or changed goal, compare dashboard, forecast, insights, a new decision and Under the Hood. Saved decisions retain their original inputs. Retrying an interrupted action must not duplicate it.

## P2 · Usability and maintainability

- [ ] **14 · Verify physical devices and browser engines.** Repeat the finance journey on a physical phone and another browser engine. Include touch chart inspection, file selection, editing, history and reset. Record device and browser versions.
- [ ] **15 · Complete manual accessibility review.** Check keyboard-only navigation, focus return, screen-reader labels, zoom, contrast, reduced motion and text alternatives for financial charts.
- [x] **16 · Verify repeatable local dependencies.** Compare a fresh install and an existing installation after pulling dependency changes. Both should run the same checks without relying on developer-specific files or stale installation markers.
- [x] **17 · Improve merchant and category recognition.** Check unfamiliar merchants, case, punctuation and Indian amount formats. Uncertain classifications must remain easy to identify and correct.
- [x] **18 · Publish the current handoff.** The [README](README.md), [demo](docs/demo.md), [baseline](docs/baseline.md) and this backlog capture the scope freeze, clone instructions, constraints, test results and known defects.

## Local verification · 29–30 December 2026

`Wallnut.cmd test` passed **143 tests** on the existing Windows installation and a fresh Python 3.14.11 environment. Both used dedicated test databases. Browser and recovery checks used isolated loopback ports because an existing instance occupied port 8000.

| IDs | Evidence and remaining work |
| --- | --- |
| 01, 06 | [Gate tests](tests/test_gate.py) reproduced both wrong matches. Cross-currency changes and multiple matches now leave the ledger untouched. Edit the intended transaction directly when matching is ambiguous. Same-currency amendments and cancellations still link. |
| 02, 03 | [Extraction](tests/test_extract.py) and [ledger](tests/test_gate.py) tests reject unsuccessful payments. A combined debit and reversal asks for separate checks. Separate entries net to zero. Discarding a refund posts nothing. Confirmation changes the balance by +500 instead of -500, even after a retry. |
| 04, 12 | [Planner tests](tests/test_planner.py) verify the 30-day dining cap rose from 1,250 to 1,700 on 3,400 of spending. They cover occurrence-date exchange rates, exclusions, remaining shortfall, month ends, rounding, savings gaps, deadlines and commitments beyond day 90. [Series edits](tests/test_api.py) change and remove projected payments. |
| 05, 07 | Thirteen new examples failed before the fixes. [Parser tests](tests/test_extract.py) preserve 19 October, keep the received date for missing dates and flag ambiguous, invalid or conflicting dates. [Browser tests](tests/browser.cjs) check the date stays blank for correction. [API tests](tests/test_api.py) cover confirmation, correction, discard and duplicate review. |
| 08, 09 | [Local provider tests](tests/test_insights.py) cover opt-in, local retry, invalid replies, outages, quotas, saved decisions and comparisons to database facts. [Fake extraction](tests/test_extract.py) covers image input. On 29 December 2026 the project owner chose to defer live Gemini checks. Keep 08 and 09 open until authorized credentials are configured and fictional inputs can be verified against the live service. No live requests were sent. |
| 10, 17 | [Message and receipt tests](tests/test_extract.py) cover lowercase currency, Indian grouping, mixed-case and unfamiliar merchants, punctuation, discounts, GST, subtotal, final total and change. [Browser tests](tests/browser.cjs) check blank and blurred uploads, editable amounts and corrections. Unclassified merchants prompt category review. |
| 11 | The second launch refused occupied port 8000. A separate Windows run of [launcher](dev.py) database contexts initialized both stores, reused PostgreSQL, refused an occupied app port and failed safely with an exclusively locked PostgreSQL log. After unlocking, an injected KeyboardInterrupt and restart preserved sentinel records in both stores. |
| 13 | [API reconciliation](tests/test_api.py) compares spending, forecast balance, insights, counted records and a new decision after confirmation, edit and removal. The saved analysis stays unchanged. Goal changes and retries have separate tests. |
| 14 | [Browser journey](tests/browser.cjs) passed on Chrome 159.0.8154.113 and Firefox 162.0.1 at 320, 390, 1024 and 1440 CSS pixels, including simulated touch, receipt selection, history and reset. Windows reported no connected phone. On 30 December the project owner chose to leave the physical phone and screen-reader checks open. |
| 15 | At 200% Chrome zoom, a 1280 × 880 window showed a 640 × 440 CSS viewport with no horizontal overflow on Forecast. Keyboard checks covered menu navigation, Escape returning focus to the menu and Add transaction, and moving the chart slider to the final day. Its text reported 17 February 2027, balance ₹1,50,010 and savings ₹1,16,500. Reviewed forced colors, reduced motion and accessibility tree labels. NVDA was unavailable, so spoken labels and announcements remain unverified. |
| 15 | The [browser regression](tests/browser.cjs) failed before the [contrast fix](frontend/style.css). Field borders improved from 1.43:1 to 3.67:1 and the savings line over the darkest chart shading from 2.45:1 to 3.78:1. Both must stay at or above 3:1. |
| 16 | [Launcher](Wallnut.cmd) compares installed requirements with the current file. [Version checks](tests/test_setup.py) exercise missing and stale Node packages. On 30 December a stale Python requirements snapshot triggered one pip run. The next launch skipped installation. The first uncached download stalled, then a retry with a 45-second network inactivity timeout downloaded and extracted MongoDB 8.0.4 into the fresh environment. All 143 tests passed there in 105.81 seconds. See the [local commands](README.md#local-commands) for the browser checks. |

Deployment and new features are outside this list.
