# Wallnut

**Can I afford this purchase, and when?** Wallnut is a personal finance simulator for exploring that question with fictional money. A visitor can see what rent, bills, a savings goal and an installment plan mean for the same purchase.

**Status — in development.** The web app opens on Asha’s dashboard with an affordability checker, interactive forecast, saved decisions, editable goals and isolated temporary sessions. Transactions, spending insights and optional Gemini briefings are available locally. Under the Hood is available in the demo. The [release runbook](docs/release.md) covers the free-tier deployment and public verification. No public URL has been verified.

## Run on Windows

Double-click **[Wallnut.cmd](Wallnut.cmd)**. The launcher starts local PostgreSQL and MongoDB and opens [Wallnut](http://127.0.0.1:8000) in your browser. Keep the terminal open. To stop, press **Ctrl+C**, wait for the server to stop and answer **Y** if Windows asks to terminate the batch job.

The launcher uses Windows x64, Python and Node.js with npm. The first run on a new machine needs internet access for Python packages, the PostgreSQL binary and the cached MongoDB runtime. The local setup was tested with Python 3.14, Node.js 26, PostgreSQL 16 and MongoDB 8. No database service, API key, manual seed or .env file is needed. Use only fictional data.

From PowerShell in the repository, run one command at a time.

| Command | Purpose |
| --- | --- |
| `.\Wallnut.cmd` | Start Wallnut and open the browser |
| `.\Wallnut.cmd serve` | Start without opening a browser |
| `.\Wallnut.cmd test` | Run pytest in a dedicated local scratch database and temporary MongoDB |
| `.\Wallnut.cmd browser` | Run the mobile and desktop journeys in installed Chrome. Screenshots go in `.wallnut` |

The launcher binds to loopback ports 8000 (app), 55927 (PostgreSQL) and 27927 (MongoDB). If a port is occupied, stop the previous launcher first. The app defaults to local extraction rules. Database files, logs and local passwords live in the ignored `.wallnut` directory. Keep it private and keep its keys together with its data. Python packages and the cached MongoDB runtime live in `.venv`. For dependency changes run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.

Use a separate browser profile or private window for a second visitor. Tabs in one profile share the demo. The simulation uses 20 November 2026, with a one-hour session by default. Start Over asks for confirmation. Expired sessions are inaccessible and cleaned up every minute while the app runs.

### Try a transaction

Open **Transactions** and choose **Add transaction** or **Import evidence**. Use only fictional data. Paste an SMS or email, or upload a single PNG or JPEG up to 5 MB and 12 megapixels. Try `buyorwait/seed_assets/receipt_stylehub.png`. Windows OCR reads images locally when available. On other systems or if OCR fails, enter the details alongside the image. Prepared samples have labeled text. Sending a new import to Gemini requires a configured extractor and an explicit choice for that import.

Review the amount, direction and date. Choose whether a match is the same purchase or a separate one. Confirming ₹600 instead of ₹6,000 on the sample reduces Asha’s initial balance to ₹32,910. **Source** shows the original evidence. Use **Edit** or **Remove** to update the forecast. A recurring change applies from the start of the series, with a preview of the next 90 days. Removal excludes the entire linked group. Original evidence and saved decision snapshots remain until reset or expiry.

### Financial insights

**Spending insights** compares two weeks of recorded outflows, summarizes the current month and identifies a discretionary expense to review. The planner explains the selected commitment or the shortfall after hypothetical cuts. A scenario compares against the original request on the current ledger. Saved decisions retain their original analysis.

The local explanation needs no key. To enable **Ask Gemini to explain**, set `EXTRACTOR=gemini` and `GEMINI_API_KEY` in a private `.env` and restart. Only an explicit click sends the approved explanation choices and fictional figures to Gemini. It can order the points and select their wording. The server rejects incomplete or unexpected selections and never displays arbitrary generated claims. External evidence extraction has its own consent control.

`AI_SESSION_LIMIT=5` and `AI_DAILY_LIMIT=25` are shared by external explanations and extraction. A zero limit disables both. Each attempted external call consumes one slot, including failures. The daily count spans sessions and resets at UTC midnight. Start Over cannot reset the shared counter. Local explanations remain available without spending a slot. These are request caps, not a guarantee of provider cost. Keep external access disabled unless the provider budget is configured.

### Explore Under the Hood

Open **Under the Hood → Evidence** to compare the prepared AirNet email with the ₹3,500 amendment that replaces the ₹3,000 bill. **Process sample SMS** creates a local proposal. Review it to see the effect on the balance. From the dashboard, check the laptop, then follow **Under the Hood** on the result to inspect that version’s ledger, tightest day, schedules, daily margins and linked audit entry.

**Data model** reads relationships and constraints from the current demo’s PostgreSQL catalog. **Queries** runs predefined read-only statements and shows live EXPLAIN ANALYZE measurements using the normal planner. The older `/api/users/1/explain` endpoint remains an explicit index illustration with sequential scans discouraged.

**Audit → Edit for demo** temporarily changes the sealed amount for a single decision. Verify the chain, then use **Restore amount** to recover it and verify again. This exercise covers selected decision fields only. New decisions retain their ledger inputs. Older decisions without this snapshot still show their saved forecasts. Evidence links open the original document alongside the current ledger, which may have changed since the decision.

### Hosted release

A [dedicated remote server](docs/release.md#separate-linux-server-option) can run the app, PostgreSQL, MongoDB and HTTPS gateway together. Use the [release runbook](docs/release.md) for the Docker entry point, deployment automation, monitoring, budget controls and rollback. The hosted profile requires persistent databases, [disables external AI by default](docs/release.md#optional-gemini-verification), and uses a 30-minute demo lifetime in the Blueprint. Run the browser checks with WALLNUT_TEST_URL set only for a deployed HTTPS origin.

### Bring your own databases

For a manually configured server, install `requirements.txt`, copy `.env.example` to `.env`, set `POSTGRES_URL` and `MONGO_URL`, and run `python main.py`. This path supports a custom `SESSION_MINUTES` lifetime. Database setup applies `db/schema.sql`, `db/outlook.sql`, `db/planner.sql`, `db/transactions.sql` and `db/showcase.sql` in that order. The launcher manages its own connections independently.

### Storage and verification

- PostgreSQL needs permission to create schemas and temporary tables. Use direct connections with session affinity. The app stores expiry metadata in `wallnut.sessions` and creates one private schema per demo. Each schema has a matching MongoDB database for evidence, candidates and GridFS files.
- A blank `MONGO_URL` is for single-process local use only. Evidence disappears on exit. For restart continuity and multiple workers, use the same persistent MongoDB server and PostgreSQL database across all instances. The MongoDB role needs to create and drop the app’s `wn_` databases. Use dedicated demo storage and HTTPS. Provisioning and cleanup costs under public traffic remain unverified.
- `POST /api/session` opens or resumes the demo with an HttpOnly cookie. Data routes reject missing, retired or expired sessions with HTTP 410. `POST /api/session/reset` requires JSON `{"confirm": true}`. Creating a replacement leaves the old session active until the new sample is ready.
- **Destructive tests.** Set `TEST_POSTGRES_URL` only to a disposable scratch database. The fixture drops and recreates it. Run `python -m pytest tests/test_sessions.py` for isolation, expiry and recovery checks. The old standalone seed CLI targets the academic prototype and its `--reset` option destroys the public schema and the `buyorwait` MongoDB database. It is unnecessary for the web demo.

## Trying the planner

Choose **Check affordability** on the dashboard to save a decision for the sample laptop. For a read-only comparison, open Purchase planner, select Laptop and choose Preview. Try a price of ₹30,000 and Wait one month to compare full payment after November. Preview leaves the ledger and history unchanged. Decide saves a version of the original purchase. See [the financial rules and reference results](docs/affordability.md#phase-2-implementation-rules).

## The first visit

A visitor lands on Asha’s populated dashboard with a purchase checker ready to try. They compare paying for a laptop today, splitting the cost or waiting for salary. They can change the date, inspect the resulting balance and see which commitment changed the answer. Start Over restores Asha’s original situation for that visitor alone.

A curious visitor can open **Under the Hood** from that same decision and trace it back to the messages, verified transactions, queries and stored decision that produced it.

## Project documentation

| Document | Question it answers |
| --- | --- |
| [Product and experience](docs/product.md) | Who is Wallnut for, what should a visit feel like, and where does the release stop? |
| [Affordability and forecasting](docs/affordability.md) | What do the three decisions mean, and what must each comparison explain? |
| [Transactions and AI](docs/transactions.md) | What happens to receipts, messages, corrections, recurring payments and AI suggestions? |
| [Under the Hood](docs/under-the-hood.md) | What can visitors inspect and verify in their own session? |
| [Public demo requirements](docs/public-demo.md) | What must hold for privacy, reliability, cost and release readiness? |
| [Repository baseline](docs/baseline.md) | What exists, what was checked, and what decisions remain open? |
| [Contribution expectations](CONTRIBUTING.md) | What evidence belongs with a proposed change? |
| [Security and data handling](SECURITY.md) | What information must stay private? |

The five product documents define the agreed release. The baseline describes the earlier implementation. Where they differ, the product documents define success. Open questions are explicitly marked. No prior chat, course handout or external design brief is required.

## Project boundaries

- Purchase affordability is the primary workflow. The dashboard gives context for the decision.
- PostgreSQL owns financial calculations and recommendations. MongoDB preserves source evidence. AI extracts and explains information.
- The public demo uses fictional data in separate temporary sessions. It has a combined operating ceiling of **₹500 per month**, with free tiers preferred.
- Wallnut simulates outcomes. It does not move money, issue credit or connect to real bank accounts.

## Origin and license

Wallnut grew from *Buy or Wait?*, a DBMS Lab project at RV College of Engineering (CD252IA) by Ananth G Karanth, Anurag G Kharvi and Manoj Gupta D B.

The locally bundled [Fraunces](frontend/fonts/fraunces-LICENSE.txt) and [Manrope](frontend/fonts/manrope-LICENSE.txt) typefaces are distributed under the SIL Open Font License.

Wallnut software is distributed under the [MIT License](LICENSE).
