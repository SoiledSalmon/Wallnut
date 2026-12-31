# Wallnut interface guide

[Run locally](../README.md#run-on-windows) · [Demo](demo.md) · [Code map](baseline.md#code-map)

The purchase question drives the layout. Asha has ₹33,510 on 20 November 2026. The ₹3,500 AirNet bill brings the projected low to ₹30,010. Keeping ₹10,000 in reserve leaves **₹20,010 safe to spend**. A different ledger or savings goal can change that answer. Read the [affordability rules](affordability.md) before changing how the figures are presented.

## Follow a purchase

1. **Overview** (`#dashboard`) shows the available amount before the purchase form. Expand the explanation to inspect the limiting obligation. Choose a saved purchase or enter an item and price. **Check affordability** saves a decision without posting a transaction.
2. **Decision** (`#decision`) shows the result for the selected version or preview. Open the comparison rows for eligibility and cost details. The result depends on the current page state. To find a saved result after a reload, use History.
3. **Forecast** (`#forecast`) starts with the ledger projection when no purchase is selected. Inspect a day, switch between balance and savings or select a purchase and change price, date or term. **Preview** recalculates against the current ledger. **View comparison** opens the temporary result.
4. **More → Planner** (`#planner`) manages purchase requests and payment options. **More → History** (`#history`) reopens saved versions. Saving a new check preserves earlier versions.

| Original example | Lead with | Next detail |
| --- | --- | --- |
| Headphones · ₹5,000 | Safe Now, pay in full | ₹25,010 low balance and the forecast impact |
| Laptop · ₹45,000 | Split Plan, three ₹15,000 BNPL payments | Repayment dates, reserve margin and alternative costs |
| Gaming PC · ₹90,000 | Wait, ₹69,990 cash reserve gap | Split-payment gap, potential cuts and a later date to test |

## Follow the data

- **Scan** (`#inbox`) presents receipt or message evidence alongside proposed fields. Check direction, amount, date and possible matches before confirming. Preserve the original evidence when correcting a field. See [transaction rules](transactions.md).
- **Records** (`#transactions`) shows which events count. Expand **Details** for the source and available edits. Recurring changes affect the whole series, including dates outside the forecast window.
- **More → Assumptions** (`#profile-page`) adjusts the reserve and savings goal. Start Over replaces this session across tabs and recreates the original examples. Use a separate browser profile to compare an untouched session.
- **More → Under the Hood** (`#technical`) exposes evidence, database queries, calculation details and audit verification. Enter through **Inspect math** on a result to retain the decision context. See the [technical walkthrough](under-the-hood.md).

## Implementation boundaries

[Session setup](../buyorwait/sessions.py) prepares evidence and calls the same decision service used by the application for each original example. Existing sessions keep their previous history. The [API](../buyorwait/api.py) separates POST `/api/requests/{rid}/preview` from POST `/api/requests/{rid}/decide`. Only the saved decision has a version and linked audit entry. GET `/api/users/{uid}/history` supplies the history list. Keep previews out of that list.

The [HTML](../frontend/index.html) and [stylesheet](../frontend/style.css) are the maintained design reference. The layout originated in Google Stitch. Running and testing the app requires no exported prototypes or design service. Use the shared ivory background, white surfaces, brown action color and green savings color. Pair status colors with text. Wix Madefor Display sets headings, Radio Canada Big sets body copy and Spline Sans Mono sets technical output. Use Indian digit grouping for displayed INR amounts and send ungrouped numeric values to the API.

When changing the layout, run the [browser journeys](../tests/browser.cjs). Check that the verdict and dated schedule stay together, navigation leaves actions reachable, keyboard focus reaches scrollable receipt text, and long technical output stays inside its panel. Verify that replacing ₹45,000 with ₹30,000 produces exactly ₹30,000 in the preview and leaves the saved version unchanged.
