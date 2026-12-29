# Contributing to Wallnut

The [local feature scope](docs/product.md) is frozen. Pick an open [TODO](TODO.md) item and reference its ID in the pull request. New features and changes to agreed financial meaning require an explicit scope decision. The [baseline](docs/baseline.md) maps the code and verification evidence.

For a defect, capture the failing example and its expected result in a regression test. Run the [local checks](README.md#local-commands) relevant to the change. Include results and any skipped checks. Mark a task complete only when its acceptance criteria hold and link the evidence. Keep the [demo walkthrough](docs/demo.md) aligned with any intentional change to sample results.

## Issues and proposals

A helpful issue names the visitor goal, expected outcome, observed behavior and a small fictional example. For display issues, include the affected device or viewport. For financial discrepancies, include the simulation date, relevant obligations, currency, payment terms and expected amounts. Sensitive concerns belong in [private reporting](SECURITY.md).

## Pull requests

A reviewable contribution connects its changes to an agreed outcome, identifies user-visible effects, records verification and calls out anything unverified. Financial changes need examples that make the old and new results comparable. Interface changes need evidence for relevant screen sizes and accessible interactions. Session changes need evidence of isolation. Documentation should distinguish current behavior from intended behavior.

Only fictional data belongs in examples and test evidence. Database checks in this repository can destroy the configured test database. The [baseline safety notes](docs/baseline.md) describe the current hazards.

## Participation

Respect contributors, explain disagreements with evidence and keep feedback focused on the work. Contributions are covered by the [MIT License](LICENSE).
