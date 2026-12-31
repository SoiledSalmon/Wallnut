# Wallnut

**Can I afford this purchase, and when?** Wallnut is a personal finance simulator for exploring that question with fictional money. A visitor can see what rent, bills, a savings goal and an installment plan mean for the same purchase.

[Run locally](#run-on-windows) · [Five-minute demo](docs/demo.md) · [Architecture](docs/baseline.md#code-map) · [Interface guide](docs/interface.md) · [Contribute](CONTRIBUTING.md)

**Use fictional data only.** Wallnut runs a temporary simulation. The default setup works without an AI account. The browser uses plain HTML, CSS and JavaScript served by FastAPI. PostgreSQL computes affordability and MongoDB stores the evidence behind the ledger.

The [local scope](docs/product.md) is frozen while verification continues. [Open work](TODO.md) covers live Gemini checks, physical devices and manual accessibility testing.

## Run on Windows

On **Windows x64**, install [Git](https://git-scm.com/downloads/win), [Python](https://www.python.org/downloads/windows/) and [Node.js with npm](https://nodejs.org/en/download). Make sure the commands below work in a new PowerShell window. The verified versions were Python 3.14.11 and Node.js 26.12.1. Allow internet access for the first run.

```powershell
git --version
python --version
node --version
npm.cmd --version
git clone https://github.com/SoiledSalmon/Wallnut.git
Set-Location Wallnut
.\Wallnut.cmd
```

Already cloned? Open the repository folder and double-click **[Wallnut.cmd](Wallnut.cmd)**. It provisions Python packages, PostgreSQL 16 and MongoDB 8, prepares fictional data and opens [http://127.0.0.1:8000](http://127.0.0.1:8000). No separate database installation, manual seed, Docker, API key or `.env` is required for this path.

**Check the first screen.** Asha should have ₹33,510 in current balance and ₹20,010 safe to spend on 20 November 2026. Choose **Check affordability** for the laptop. Expect **Split Plan**. If someone has already changed the demo, **Assumptions → Start over** clears this browser profile’s demo, including other tabs.

Keep the terminal open. To stop, press **Ctrl+C**, wait for shutdown and answer **Y** if Windows asks to terminate the batch job. Stop the current launcher before running another mode.

### Local commands

From PowerShell in the repository, run one command at a time. Browser checks require installed Chrome by default. Leave `WALLNUT_TEST_URL` unset for local checks.

| Command | Purpose |
| --- | --- |
| `.\Wallnut.cmd` | Start Wallnut and open the browser |
| `.\Wallnut.cmd serve` | Start without opening a browser |
| `.\Wallnut.cmd test` | Run pytest in a dedicated local scratch database and temporary MongoDB |
| `.\Wallnut.cmd browser` | Run the mobile and desktop journeys in installed Chrome. Screenshots go in `.wallnut` |

The launcher binds to loopback ports 8000 (app), 55927 (PostgreSQL) and 27927 (MongoDB). If a port is occupied, stop the previous launcher first. The app defaults to local extraction rules. Database files, logs and local passwords live in the ignored `.wallnut` directory. Keep it private and keep its keys together with its data. Python packages and the cached MongoDB runtime live in `.venv`. When `requirements.txt` changes, the launcher runs pip again and records the file contents after installation succeeds. It also checks the installed versions of PostgreSQL, Playwright and axe-core.

To repeat the browser checks in Firefox, run the default browser check first to install the local tools. Then run these commands in PowerShell.

```powershell
node .wallnut/node_modules/playwright-core/cli.js install firefox
$previousBrowser = $env:WALLNUT_BROWSER
$env:WALLNUT_BROWSER = 'firefox'
try { .\Wallnut.cmd browser } finally { $env:WALLNUT_BROWSER = $previousBrowser }
```

The narrow browser windows simulate touch input. Physical phone checks remain separate.

Use a separate browser profile or private window for a second visitor. Tabs in one profile share the demo. The simulation uses 20 November 2026, with a one-hour session by default. Start Over asks for confirmation. Expired sessions are inaccessible and cleaned up every minute while the app runs.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| A version command fails | Check that the corresponding program is on PATH, reopen PowerShell and retry the version command. |
| First launch takes time | Leave the terminal open for downloads. If a download fails, restore network access and rerun the launcher. |
| The browser stays closed | Wait for the server to start, then open the loopback URL above. |
| Port occupied, PostgreSQL already running or log locked | Check for an existing Wallnut terminal. Stop that instance normally before retrying. Preserve the database directory and keys. |
| Receipt text is missing | Use manual review. The [demo guide](docs/demo.md) includes an example that works without OCR. |
| A dependency is missing after pulling changes | Stop the app, refresh the Python packages using the command above and restart. |

### Try a transaction

Choose **Records → Add transaction** for manual entry or **Scan** for receipts and messages. Use only fictional data. Paste an SMS or email, or upload a single PNG or JPEG up to 5 MB and 12 megapixels. Try `buyorwait/seed_assets/receipt_stylehub.png`. Windows OCR reads images locally when available. On other systems or if OCR fails, enter the details alongside the image. Prepared samples have labeled text. Sending a new import to Gemini requires a configured extractor and an explicit choice for that import.

Review the amount, direction and date. Choose whether a match is the same purchase or a separate one. Confirming ₹600 instead of ₹6,000 on the sample reduces Asha’s initial balance to ₹32,910. Open **Details → Source** in Records to see the original evidence. Use **Edit** or **Remove** to update the forecast. A recurring change applies from the start of the series, with a preview of the next 90 days. Removal excludes the entire linked group. Original evidence and saved decision snapshots remain until reset or expiry.

### Financial insights

**Spending insights** compares two weeks of recorded outflows, summarizes the current month and identifies a discretionary expense to review. The planner explains the selected commitment or the shortfall after hypothetical cuts. New sessions and Start Over include saved checks for Laptop, Gaming PC and Headphones. Use **Forecast** to preview changes against the original request on the current ledger. Choose **View comparison** to see the result without saving. Saved decisions retain their original analysis.

The local explanation needs no key. To enable **Ask Gemini to explain**, set `EXTRACTOR=gemini` and `GEMINI_API_KEY` in a private `.env` and restart. Only an explicit click sends the approved explanation choices and fictional figures to Gemini. It can order the points and select their wording. The server rejects incomplete or unexpected selections and never displays arbitrary generated claims. External evidence extraction has its own consent control.

`AI_SESSION_LIMIT=5` and `AI_DAILY_LIMIT=25` are shared by external explanations and extraction. A zero limit disables both. Each attempted external call consumes one slot, including failures. The daily count spans sessions and resets at UTC midnight. Start Over cannot reset the shared counter. Local explanations remain available without spending a slot. These are request caps, not a guarantee of provider cost. Keep external access disabled unless the provider budget is configured.

### Explore Under the Hood

Open **Under the Hood → Evidence** to compare the prepared AirNet email with the ₹3,500 amendment that replaces the ₹3,000 bill. **Process PaperWorks SMS** creates a local proposal. Review it to see the effect on the balance. From the dashboard, check the laptop, then follow **Inspect math** on the result to inspect that version’s ledger, tightest day, schedules, daily margins and linked audit entry.

**Data model** reads relationships and constraints from the current demo’s PostgreSQL catalog. **Queries** runs predefined read-only statements and shows live EXPLAIN ANALYZE measurements using the normal planner. The older `/api/users/1/explain` endpoint remains an explicit index illustration with sequential scans discouraged.

**Audit → Test integrity** temporarily changes the sealed amount for a single decision. Verify the chain, then use **Restore amount** to recover it and verify again. This exercise covers selected decision fields only. New decisions retain their ledger inputs. Older decisions without this snapshot still show their saved forecasts. Evidence links open the original document alongside the current ledger, which may have changed since the decision.

### Hosted release

A [dedicated remote server](docs/release.md#separate-linux-server-option) can run the app, PostgreSQL, MongoDB and HTTPS gateway together. Use the [release runbook](docs/release.md) for the Docker entry point, deployment automation, monitoring, budget controls and rollback. The hosted profile requires persistent databases, [disables external AI by default](docs/release.md#optional-gemini-verification), and uses a 30-minute demo lifetime in the Blueprint. Run the browser checks with WALLNUT_TEST_URL set only for a deployed HTTPS origin.

### Bring your own databases

For a manually configured server, install `requirements.txt`, copy `.env.example` to `.env`, set `POSTGRES_URL` and `MONGO_URL`, and run `python main.py`. This path supports a custom `SESSION_MINUTES` lifetime. Database setup applies `db/schema.sql`, `db/outlook.sql`, `db/planner.sql`, `db/transactions.sql` and `db/showcase.sql` in that order. The launcher manages its own connections independently.

### Storage and verification

- PostgreSQL needs permission to create schemas and temporary tables. Use direct connections with session affinity. The app stores expiry metadata in `wallnut.sessions` and creates one private schema per demo. Each schema has a matching MongoDB database for evidence, candidates and GridFS files.
- A blank `MONGO_URL` is for single-process local use only. Evidence disappears on exit. For restart continuity and multiple workers, use the same persistent MongoDB server and PostgreSQL database across all instances. The MongoDB role needs to create and drop the app’s `wn_` databases. Use dedicated demo storage and HTTPS. Provisioning and cleanup costs under public traffic remain unverified.
- `POST /api/session` opens or resumes the demo with an HttpOnly cookie. Data routes reject missing, retired or expired sessions with HTTP 410. `POST /api/session/reset` requires JSON `{"confirm": true}`. Creating a replacement leaves the old session active until the new sample is ready.
- **Destructive tests.** Set `TEST_POSTGRES_URL` only to a disposable scratch database. The fixture drops and recreates it. Run `python -m pytest tests/test_sessions.py` for isolation, expiry and recovery checks. The old standalone seed CLI targets the academic prototype and its `--reset` option destroys the public schema and the `buyorwait` MongoDB database. It is unnecessary for the web demo.

## Project documentation

| Document | Question it answers |
| --- | --- |
| [Product and experience](docs/product.md) | Who is Wallnut for, what should a visit feel like, and where does the release stop? |
| [Affordability and forecasting](docs/affordability.md) | What do the three decisions mean, and what must each comparison explain? |
| [Transactions and AI](docs/transactions.md) | What happens to receipts, messages, corrections, recurring payments and AI suggestions? |
| [Under the Hood](docs/under-the-hood.md) | What can visitors inspect and verify in their own session? |
| [Public demo requirements](docs/public-demo.md) | What must hold for privacy, reliability, cost and release readiness? |
| [Demo walkthrough](docs/demo.md) | Which actions demonstrate each result and how can I recover between presentations? |
| [Interface guide](docs/interface.md) | How do the screens, saved versions and temporary previews fit together? |
| [Development baseline](docs/baseline.md) | Which code owns each behavior and what has been verified? |
| [Local backlog](TODO.md) | What is still broken or unverified, and what counts as fixed? |
| [Contribution expectations](CONTRIBUTING.md) | What evidence belongs with a proposed change? |
| [Security and data handling](SECURITY.md) | What information must stay private? |

The product, affordability, transactions and Under the Hood documents define local acceptance. The baseline describes observed behavior. The backlog tracks gaps. Public operation and the release runbook are separate references outside this milestone.

## Project boundaries

- Purchase affordability is the primary workflow. The dashboard gives context for the decision.
- PostgreSQL owns financial calculations and recommendations. MongoDB preserves source evidence. AI extracts and explains information.
- The public demo uses fictional data in separate temporary sessions. It has a combined operating ceiling of **₹500 per month**, with free tiers preferred.
- Wallnut simulates outcomes. It does not move money, issue credit or connect to real bank accounts.

## Origin and license

Wallnut grew from *Buy or Wait?*, a DBMS Lab project at RV College of Engineering (CD252IA) by Ananth G Karanth, Anurag G Kharvi and Manoj Gupta D B.

The locally bundled [Wix Madefor Display](frontend/fonts/wix-madefor-display-LICENSE.txt), [Radio Canada Big](frontend/fonts/radio-canada-big-LICENSE.txt) and [Spline Sans Mono](frontend/fonts/spline-sans-mono-LICENSE.txt) typefaces are distributed under the SIL Open Font License.

Wallnut software is distributed under the [MIT License](LICENSE).
