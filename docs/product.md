# Product and experience

[Wallnut](../README.md) · Frozen local scope · [Open work](../TODO.md)

## Scope freeze

The current milestone covers the finance experience below, [financial rules](affordability.md), [transaction and AI behavior](transactions.md), [Under the Hood](under-the-hood.md) and isolated local sessions. The reference environment is Windows x64. The default demo must work without an AI account after installation. The simulation uses Asha, INR and 20 November 2026. Separate browser profiles have independent temporary data. Start Over restores one profile’s demo. Expired sessions cannot be resumed.

Allowed work includes correcting behavior, regression tests, reliability, accessibility, verification and documentation within these boundaries. Additional features and deployment work are deferred. A milestone is complete when the agreed workflows meet their acceptance examples, the [local backlog](../TODO.md) is resolved and the [demo](demo.md) is reproducible on a fresh clone. A percentage alone is insufficient.

## Audience and promise

The primary visitor wants to know whether they can afford something without missing an upcoming obligation or savings goal. A second audience includes students, evaluators, recruiters and engineers who want to see the database work behind the answer. Both audiences share one simulation. Technical exploration is optional.

## First visit and navigation

The first screen is Asha’s ready-to-use dashboard. No account, landing page, inbox processing or mandatory tour stands between the visitor and a purchase check. A discreet demo indicator identifies fictional data and the simulation date. “Today” always refers to that displayed date. The visitor can try a prepared purchase or enter a new one.

| Destination | Visitor outcome |
| --- | --- |
| Overview | Understand current finances, spot a near-term risk and check a purchase immediately. |
| Purchase planner | Compare full payment, EMI, buy now pay later and waiting. Explore changes without committing a transaction. |
| Records | Find, enter, correct and manage records and recurring obligations. |
| Scan | Import a receipt or message, compare extracted details with the original and confirm corrections. |
| Forecast | Explore daily balances and savings with or without a proposed purchase. |
| History | Revisit previous decisions, their inputs, selected plan, explanation and earlier versions. |
| Assumptions | Understand and adjust demo preferences, including the minimum balance and monthly savings goal. Start Over is easy to find throughout the experience. |
| Under the Hood | Explore the current session’s database activity, including the exact decision being viewed. |

See the [interface guide](interface.md) for navigation, layout and the distinction between saved decisions and previews.

## What the dashboard must answer

| Visitor question | Required information |
| --- | --- |
| What do I have? | Current balance, currency, simulation date, minimum reserve and available spending capacity. Distinguish available capacity from total balance. |
| How am I doing this month? | Income, expenditure, a comparison chart, category breakdown, progress toward the monthly savings goal and any shortfall. Identify actual and projected figures. |
| What is coming up? | Dated bills, recurring payments, scheduled income and warnings about low balances or missed goals. |
| What changes over time? | Interactive 90-day balance and savings projection with a visible minimum balance and inspectable daily values. |
| Can I buy this? | A quick checker, sample purchases, latest decisions and access to full comparisons. |
| What deserves attention? | Plain-language insights tied to specific amounts, dates or spending patterns. |

A confirmed change is reflected consistently across the dashboard, transaction list, forecast and new decisions. Historical decisions retain their original context. An empty period is distinguishable from unavailable data.

## Visual identity

Use **Wallnut** consistently. The intended character is warm, premium and approachable. A distinctive wordmark, a subtle walnut motif, warm ivory surfaces, walnut brown and forest green are the visual direction. Muted sage and amber can support the hierarchy. Clear typography, aligned monetary values, generous spacing and restrained motion keep the figures easy to compare. A visitor should notice the purchase question and its answer before decorative details.

The voice is calm, specific and nonjudgmental. A warning names the obligation, date and consequence. “Rent on 2 December would leave you ₹1,200 below your minimum” is more useful than “Poor financial health.” Example wording illustrates tone only.

## Devices and accessibility

Finance features have equal capability on mobile and desktop, including uploads, corrections, plan comparisons, forecast inspection, history and reset. Touch users can reach details available to pointer users. Keyboard navigation, visible focus, descriptive control labels, readable contrast and text equivalents for chart outcomes are expected. Color alone never conveys a recommendation. Reduced motion preserves meaning.

Under the Hood is optimized for desktop. Its content remains reachable and readable on smaller devices. Long queries and wide diagrams must not disrupt the financial workspace.

## Outside this release

Permanent accounts, saved cross-visit portfolios, live bank integrations, payments, PDF statements, bulk CSV or spreadsheet imports, multiple account reconciliation, category budgets, multiple independent savings goals, debt and investment portfolios, net worth and historical reporting suites are outside scope. The same applies to multi-purchase optimization, inflation and income-risk models, credit scores, a general chatbot and an editable SQL laboratory.
