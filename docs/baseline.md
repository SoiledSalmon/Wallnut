# Repository baseline and open decisions

[Wallnut](../README.md) · Historical audit of the academic prototype

This is a snapshot of observed code and test expectations. It is separate from the release requirements. The existing name *Buy or Wait?* and package name *buyorwait* refer to the same project. **Wallnut** is the public product name.

## Safety notes

**Current behavior.** The web app now creates temporary visitor stores and supports per-visitor Start Over. The startup reset and shared profile selector described below have been removed. See [local setup](../README.md#run-on-windows). Explicit resets and the PostgreSQL test fixture remain destructive.

**At the time of the audit**

When the MongoDB URL is empty, [application startup](../buyorwait/api.py) defaults to an in-memory MongoDB instance and reseeds the configured PostgreSQL database. [The reset](../buyorwait/db.py) drops the public schema and its contents. [The seed routine](../buyorwait/seed.py) also drops its selected MongoDB database on reset. [The test fixture](../tests/conftest.py) forcibly drops and recreates its configured test database. These behaviors can destroy data. Only disposable, dedicated data belongs in those environments.

The prototype has shared user selection, global audit history and a deliberate tamper action. It has no private visitor boundary. An empty MongoDB setting is not a safe public reset strategy.

## What is in the repository

| Area | Observed behavior |
| --- | --- |
| [Browser](../frontend/index.html) | One HTML page with User, Evidence inbox, Events, Requests, Decision, Audit and Inside the database. [JavaScript](../frontend/app.js) calls the API and renders a Chart.js decision chart. [CSS](../frontend/style.css) has limited responsive rules. No dedicated Asha dashboard or separate showcase exists. |
| [Application](../main.py) | Python, FastAPI and Uvicorn serve the local app. [Settings](../buyorwait/config.py) select database connections, extractor and simulation date. [Services](../buyorwait/services.py) coordinate profiles, events, requests, options, decisions, history and audit. |
| [Evidence](../buyorwait/evidence.py) | MongoDB stores raw evidence and candidates. GridFS holds sample receipt images. [Extraction](../buyorwait/extract.py) supports offline rules or Gemini. Offline receipt examples use prepared OCR text. Public image upload and editable review are absent. |
| [Validation](../buyorwait/gate.py) | Checks amounts, a 365-day date window, currencies, rates, ownership and related events. Matching uses amount, currency, merchant and a one-day date tolerance. Confidence below 0.80 can trigger a hold. Passing items enter financial records automatically. Held items can be confirmed without editing. |
| [Financial database](../db/schema.sql) | PostgreSQL selects effective events by status and source precedence, expands recurrences, converts currencies and calculates 90 daily balances. Proposed expenses stay outside ordinary spending. Purchase requests get a full-payment option. Other plans are supplied manually. |
| Decision and history | Eligible plans preserve the minimum balance over the visible horizon. Full payment has priority, followed by cost, tenure and option ID. Wait can suggest reductions of up to half of recent discretionary spending over 30–90 days. Stored versions have forecast snapshots. A global SHA-256 chain covers selected decision fields. |
| [Tests](../tests) | Coverage includes setup, extraction, validation, services, API responses, SQL and seeded flows. [SQL examples](../db/test_data.sql) and [database checks](../db/run_tests.sql) describe the historical demonstration. |

## Asha’s reference scenario

The simulation is anchored to **20 November 2026**. Asha uses INR, earns ₹60,000 monthly, pays ₹20,000 rent, maintains a ₹10,000 minimum balance and has a ₹5,000 monthly savings target. Records include dining, shopping, groceries, a foreign-currency payment, pending debits and credits, an unrealized investment, duplicate alerts, a cancellation and an amended bill.

The existing seed leaves inbox items unprocessed. [The historical flow test](../tests/test_flow.py) expects the following results after the prepared inbox is processed in order and before confirmation of the held ₹450 message. The implausible message containing instructions is rejected. New visitors should not have to reproduce that sequence.

| Purchase | Legacy expectation |
| --- | --- |
| ₹5,000 wireless headphones | Safe Now. Full payment on 20 November 2026. |
| ₹45,000 laptop | Split Plan. ₹20,010 safe today. Three installments of ₹15,649, ₹15,450 and ₹15,450, totaling ₹46,549. Final installment on 20 January 2027. |
| ₹90,000 gaming PC | Wait. ₹20,010 safe today. Earliest projected full payment on 30 December 2026. Suggested reductions of ₹2,200 dining and ₹3,000 shopping. |

These are expected legacy outputs, not independently reproduced results or immutable requirements under the expanded rules.

## Historical discrepancies

- The savings target and purchase deadline are recorded but do not affect eligibility. Plans up to 120 months can be entered while only the first 90 days affect affordability.
- The split-plan result labels the last installment as the earliest full-payment date. They answer different questions.
- The current safe amount is capped at the requested price. It cannot directly represent general dashboard spending capacity.
- A manual expense can carry a positive sign and increase the balance. Some purchase and forecast displays assume INR even when another profile currency is selected.
- Decision charts and saved versions exist. Standalone forecasting, generated comparisons, interactive scenarios, personalized AI insights and the complete technical showcase remain incomplete.
- Offline receipt text, live Gemini image interpretation and visitor file upload are distinct capabilities. Only the first is demonstrated by the offline sample.

## Release candidate verification

The original 32.5 / 100 estimate applied only to the prototype. The discrepancies above describe that version. Track the current build by reproducible checks instead of an estimated percentage.

At revision d66a7da a fresh Windows clone passed **124 tests with zero skips**. The public-profile capacity test started 16 separate visitors, checked their forecasts, refused a seventeenth and cleaned up expired stores. This tests the application limit, not hosted latency or memory capacity. Edge passed at 320, 390, 1024 and 1440 pixels. [Linux CI](https://github.com/SoiledSalmon/Wallnut/actions/runs/52566887650) passed the database suite, Compose and Caddy checks, Docker build, Chrome journey with Tesseract under a 512 MiB container limit and dependency audit with the documented Pillow exception.

| Area | Current evidence |
| --- | --- |
| Affordability and forecasting | Planner and SQL tests exercise purchase schedules, rates, savings and deadlines. |
| Transactions and receipts | API and flow tests cover review, corrections, duplicate handling and local extraction. |
| Dashboard and Under the Hood | The browser journey covers four viewport widths, keyboard focus and automated accessibility checks. |
| AI | Controlled provider responses exercise quotas and fallback. Live verification requires a free project. |
| Isolation and operations | Session tests cover reset, expiry and restart. Hosted capacity, cost and cold starts remain unverified. |

See the [release runbook](release.md) for the deployment gates.

## Open product decisions

The first four questions were subsequently addressed in the [Phase 2 rules](affordability.md#phase-2-implementation-rules). The following table records the original questions.

| Question | Why it matters |
| --- | --- |
| What counts toward monthly savings, including a partial first month and existing shortfalls? | Two plans with identical balances can affect the monthly goal differently. |
| Does a deadline mean obtaining the purchase or completing repayment? | An installment plan can satisfy one and miss the other. |
| Which rates, fee conventions, rounding rules and future income assumptions apply to generated plans? | The answer changes cost rankings and long-term eligibility. |
| Which horizon governs earliest dates and dashboard capacity when commitments exceed 90 days? | The chart window and the last payment date may differ. |
| How long does a session last, and which upload sizes, formats and AI quotas fit the budget? | Visitors need accurate expiry and availability expectations. |
| What public availability and wake-up delay are acceptable? | Free services may pause or exhaust quotas. No provider or paid plan is committed. |
| Which license and private reporting channel will the maintainers publish? | MIT and GitHub private reporting when enabled. See [SECURITY.md](../SECURITY.md). |
