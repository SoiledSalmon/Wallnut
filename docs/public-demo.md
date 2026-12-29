# Public demo requirements

[Wallnut](../README.md) · Release requirements

## Availability and cost

Wallnut is a publicly reachable demo for light, intermittent traffic. Free hosting and database allowances are preferred. **₹500 per month is the maximum combined operating cost**, including hosting, databases, AI, storage, traffic and any recurring domain expense. The target is ₹0 wherever practical. An extra ₹500 per service is outside scope.

Provider choices remain open. Custom domain support is desirable. A purchased domain, paid plan and guaranteed always-on service are not prerequisites. The visitor can distinguish a sleeping service, a quota limit and an application failure. If capacity is exhausted, a clear limitation is preferable to unexpected spending or inaccurate results.

## Independent temporary sessions

- Each new visitor gets the same complete fictional starting situation. No login, real bank details or personal email are required.
- A visitor’s changes persist throughout their active demo. No profile selector, shared link, guessed record identifier or technical view exposes another visitor’s data.
- **Start Over** explains what will be lost. After confirmation it restores the original date, profile, transactions, inbox examples, purchases and plans. Visitor uploads, edits, hypothetical results, history and demonstration changes no longer appear.
- Expired sessions release their records, images and derived artifacts automatically. Expiry is understandable and a fresh demo remains available. The exact lifetime is open.
- Restarting or scaling the service cannot trigger a shared destructive reset. Unrelated records survive startup, reset, cleanup and recovery.

## Reliability and privacy

Receipts, pasted text, extracted content and generated responses are untrusted. The interface clearly requests fictional examples and discloses external AI processing before submission. A visitor can decline external processing and still use core finance features. [Security expectations](../SECURITY.md) apply throughout.

Bounded file sizes, supported formats, AI usage and public request volumes protect the shared budget. A failed operation cannot appear to have succeeded. A retry cannot double-count an expense. A partial failure between evidence and financial storage remains understandable and recoverable. Database unavailability never turns an unknown balance into zero or a purchase into a safe result.

The release has repeatable deployment, automated checks, observable availability, error and quota reporting, and a recoverable sample scenario. Operational diagnostics exclude private content. No particular cloud provider, deployment tool or implementation sequence is prescribed.

## Release acceptance

| Scenario | Required result |
| --- | --- |
| First visit from a phone and a desktop | Both open the populated dashboard with a usable checker. No manual preparation is required. |
| Two simultaneous visitors | Each can edit the same fictional purchase, process evidence and verify history independently. Reset or expiry of one leaves the other unchanged. |
| Full financial journey | A corrected transaction changes the dashboard, comparison and new decision once. Old decisions remain intelligible. |
| Long payment plan | A payment outside day 90 can disqualify an option. Costs, dates and reasons reconcile. |
| Missing AI or depleted AI quota | Core calculations, manual entry and factual explanations remain available within budget. |
| Slow start, offline chart dependency or failed request | The visitor sees an accurate state, available figures and a useful recovery option. |
| Technical exploration | The same decision is traceable through the engineering showcase without exposing another visitor. |
| Public operation | Restart, cleanup, usage limits and recovery preserve isolation. Total monthly cost stays within the cap. |

The [financial](affordability.md), [transaction](transactions.md), [experience](product.md) and [technical](under-the-hood.md) acceptance examples are part of the release target. Completion percentages do not override these outcomes.
