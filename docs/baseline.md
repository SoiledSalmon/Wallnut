# Wallnut local development baseline

[Setup](../README.md#run-on-windows) · [Frozen scope](product.md) · [Demo](demo.md) · [Open issues](../TODO.md)

## What the team is stabilizing

The original scope freeze was recorded at `3aee6a3`. The [backlog](../TODO.md) tracks outstanding verification. Historical results below apply to their named revisions.

The [interface update](interface.md) at `6250443` introduced three saved examples for new and reset sessions. The local suite passed 143 backend tests. Chrome journeys passed sequentially at 320, 390, 1024 and 1440 CSS pixels against an isolated local server. A parallel run timed out on the blank receipt fallback at 1024 pixels. The sequential run covered that path. These checks used simulated viewports and mocked external consent flows. Live Gemini, physical device and manual accessibility reviews remain open.

Wallnut is the product name. *Buy or Wait?* and the package name `buyorwait` come from the original DBMS project. The current app starts with a populated Asha session. Older instructions to process every inbox item or rebuild the database before a demo no longer apply.

## Code map

| Responsibility | Where to look |
| --- | --- |
| Windows dependencies, local services and startup | [Wallnut.cmd](../Wallnut.cmd) and [dev.py](../dev.py). [main.py](../main.py) is the separate manually configured path. |
| Dashboard, planner, history and charts | [Page structure](../frontend/index.html), [styles](../frontend/style.css), [dashboard](../frontend/dashboard.js) and [application actions](../frontend/app.js). |
| HTTP requests and orchestration | [FastAPI](../buyorwait/api.py), [services](../buyorwait/services.py), [settings](../buyorwait/config.py) and [database connections](../buyorwait/db.py). |
| Session isolation | [Sessions](../buyorwait/sessions.py) associates each browser session with a PostgreSQL schema and a MongoDB database. [Seed data](../buyorwait/seed.py) provides the fictional scenario. |
| Evidence and review | [Transaction UI](../frontend/transactions.js), [MongoDB evidence and GridFS](../buyorwait/evidence.py), [receipt OCR](../buyorwait/receipts.py), [extraction](../buyorwait/extract.py) and [validation](../buyorwait/gate.py). |
| Authoritative financial results | [Original schema](../db/schema.sql), [daily and monthly projections](../db/outlook.sql), [payment planning](../db/planner.sql) and [transaction precedence](../db/transactions.sql). Later definitions supersede the original functions. |
| Explanations | [Insights](../buyorwait/insights.py) uses verified figures. Optional Gemini output is restricted to approved explanations. |
| Engineering showcase | [Technical UI](../frontend/showcase.js), [showcase service](../buyorwait/showcase.py) and [showcase SQL](../db/showcase.sql). |

## Financial contract

Asha uses INR on 20 November 2026. A confirmed record changes eligible cash flows once. Pending credits and unrealized gains cannot fund a purchase. Full payment takes priority when it qualifies. Split plans compete on cost and tenure. Both the minimum reserve and each covered calendar month’s savings goal matter. The acquisition deadline applies to the purchase date. The chart and cash search cover 90 days. Longer commitments are assessed through the last installment.

The [financial contract and sample outcomes](affordability.md#phase-2-implementation-rules) supersede the academic examples. In particular, the laptop now selects three ₹15,000 illustrative payments. The former gaming PC date in December is incompatible with the savings goal. A preview is hypothetical. A saved decision records a version without actually purchasing anything.

## Verification at the freeze

A separate GitHub clone at `3aee6a3` installed its dependencies on Windows x64 with Python 3.14.11, Node.js 26.12.1 and npm 12.2.2. An existing instance occupied the default ports. Only the disposable clone’s port numbers changed. The original instance was left running.

- **124 application and database tests passed with zero skips** using the [test suite](../tests). The original SQL checks now use file fingerprints.
- **Chrome passed at 1440, 1024, 390 and 320 pixels** in the [browser journey](../tests/browser.cjs). Checks included delayed startup, keyboard focus, retry, receipt OCR and correction, comparison, isolation, audit verification and reset.
- Extra probes exposed **five defects outside that suite**. See [items 01–05](../TODO.md) for inputs and expected behavior. Currency normalization for plausibility is separate from currency matching for cancellations. Extracted candidates are reviewable before posting. A faulty proposal is not evidence of automatic posting.
- Live Gemini, physical phones, comprehensive manual accessibility and interrupted-start recovery remain unverified. Local explanations and the sample presentation require no key.

## Safety notes

Use only fictional data. Tabs in the same browser profile share a session. The local default is one hour. Start Over replaces the current demo for all its tabs. Never share browser cookies, private environment files, raw logs, database directories or keys.

The Windows launcher provisions its own local storage. The [test fixture](../tests/conftest.py) drops and recreates the configured test database. Use a dedicated disposable scratch database for manual testing. The legacy seed reset can drop the public PostgreSQL schema and the selected MongoDB database. It is unnecessary for the web app. See [storage and verification](../README.md#storage-and-verification).

## Earlier verification record

At revision d66a7da a fresh Windows clone passed **124 tests with zero skips**. The public-profile capacity test started 16 separate visitors, checked their forecasts, refused a seventeenth and cleaned up expired stores. This tests the application limit, not hosted latency or memory capacity. Edge passed at 320, 390, 1024 and 1440 pixels. [Linux CI](https://github.com/SoiledSalmon/Wallnut/actions/runs/52566887650) passed the database suite, Compose and Caddy checks, Docker build, Chrome journey with Tesseract under a 512 MiB container limit and dependency audit with the documented Pillow exception.
