# Contributing to Wallnut

The [local feature scope](docs/product.md) is frozen. Pick an open [TODO](TODO.md) item and reference its ID in the pull request. New features and changes to agreed financial meaning require an explicit scope decision. The [baseline](docs/baseline.md) maps the code and verification evidence.

For a defect, capture the failing example and its expected result in a regression test. Run the [local checks](README.md#local-commands) relevant to the change. Include results and any skipped checks. Mark a task complete only when its acceptance criteria hold and link the evidence. Keep the [demo walkthrough](docs/demo.md) aligned with any intentional change to sample results.

## Development workflow

1. Fork the repository, clone your fork and create a branch from current `main`. Follow the [Windows setup](README.md#run-on-windows) and reproduce the issue with fictional inputs.
2. Use the [code map](docs/baseline.md#code-map) and [interface guide](docs/interface.md) to locate the relevant calculation, API, screen and tests. Keep financial rules in PostgreSQL.
3. Stop the local server. Run `.\Wallnut.cmd test` and, for browser or API changes, `.\Wallnut.cmd browser`. Use the managed scratch databases. Keep `WALLNUT_TEST_URL` unset.
4. Run `git diff --check`, inspect the staged diff and open a pull request against `main`. Include the original failure, expected outcome, checks run and remaining limitations. Review the [CI results](.github/workflows/release.yml) before merging.

Report sensitive issues using the [security policy](SECURITY.md). Keep credentials, generated screenshots, personal reports and local tool settings out of commits.

## Issues and proposals

A helpful issue names the visitor goal, expected outcome, observed behavior and a small fictional example. For display issues, include the affected device or viewport. For financial discrepancies, include the simulation date, relevant obligations, currency, payment terms and expected amounts. Sensitive concerns belong in [private reporting](SECURITY.md).

## Pull requests

A reviewable contribution connects its changes to an agreed outcome, identifies user-visible effects, records verification and calls out anything unverified. Financial changes need examples that make the old and new results comparable. Interface changes need evidence for relevant screen sizes and accessible interactions. Session changes need evidence of isolation. Documentation should distinguish current behavior from intended behavior.

Only fictional data belongs in examples and test evidence. Database checks in this repository can destroy the configured test database. The [baseline safety notes](docs/baseline.md) describe the current hazards.

## Participation

Respect contributors, explain disagreements with evidence and keep feedback focused on the work. Contributions are covered by the [MIT License](LICENSE).
