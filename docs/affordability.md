# Affordability and forecasting

[Wallnut](../README.md) · Release requirements

## The question

A positive balance today does not guarantee that next week’s rent is covered. Wallnut answers whether a proposed purchase fits the visitor’s finances, what it would cost, when it becomes feasible and which assumptions matter.

A purchase has an amount, description, category, proposed date and optional deadline. Asha’s profile supplies the base currency, minimum balance and monthly savings goal. The same financial facts and assumptions must yield the same figures and decision with AI enabled or unavailable.

## Financial meaning

- **Current balance** reflects eligible records up to the displayed point in time. It remains distinct from scheduled income and potential purchases.
- **Forecast** covers 90 consecutive days including the simulation date. Each day exposes expected net movement, balance, cumulative savings and the margin above the minimum. Monthly goal progress is separately labeled.
- **Safe spending capacity** is the largest immediate outflow compatible with the applicable constraints. The dashboard figure is independent of a particular purchase price. The amount shown against a request cannot exceed that price or fall below zero.
- **Minimum balance** is a floor throughout the evaluation. A later recovery does not erase an earlier breach.
- **Savings goal** is a monthly constraint. A plan that preserves the balance floor but misses the required savings cannot receive an unqualified safe recommendation.
- **Deadline** affects eligibility and the explanation. If no qualifying date fits, the answer says so. Any later possibility is clearly outside the deadline.
- **Full commitment** includes every installment, interest and fee through final payment, including dates beyond the visible 90 days. Any assumptions about later income or obligations are visible. Missing information cannot silently count as evidence of safety.

For example, with ₹45,000 today, a lowest projected balance of ₹22,000 and a ₹10,000 floor, the balance constraint alone leaves ₹12,000. A savings requirement may reduce that amount. This illustration is independent of the Asha fixture.

## Decisions

| Result | Meaning | Required explanation |
| --- | --- | --- |
| Safe Now | Full payment today satisfies all applicable constraints. | Price, remaining margin, lowest balance and date, and impact on savings. |
| Split Plan | Full payment today fails, but a qualifying installment option exists. | Why full payment fails, why this plan qualifies, alternatives, full cost and last payment date. |
| Wait | No available immediate option qualifies. | Blocking commitment, shortfall, earliest safe full-payment date if known, deadline implications and realistic alternatives. |

A future hypothetical date must be identified as such. “Earliest affordable full payment” means the earliest date a single payment would fit. “Final installment” means the last payment under a split plan. Either can occur first. Unknown dates and dates beyond the evaluated period are distinguishable.

## Comparison and what-if experience

Visitors can compare supplied and automatically suggested options for full payment, equated monthly installments (EMI) and buy now, pay later (BNPL). Generated options are illustrative, with rates and assumptions visible. Each comparison includes principal, tenure, rate, processing fees, interest, total repayment, extra cost over cash, amount due upfront, dated installments and eligibility. The payments reconcile to the displayed total in the stated currency, including rounding.

The baseline preference is eligible full payment, then lower total cost and shorter tenure among eligible split plans. A recommendation explains any trade-off and identifies unsafe alternatives. A cheaper option cannot displace one that meets the constraints unless it also qualifies.

Changes to price, date or tenure reveal the resulting decision, costs and before-and-after balance and savings curves. “What if I wait one month?” is answerable without changing actual spending. A visitor can identify the exact bill, income date, payment or goal behind a change. A suggested spending reduction names the category, amount, duration and remaining shortfall. It remains hypothetical until reflected in actual records.

## Acceptance examples

- A purchase fits today’s cash but would breach the floor on rent day. The visitor sees the date and shortfall.
- Two plans look identical through day 90. Only one survives a month-four payment. The comparison identifies the later failure.
- A plan meets the balance floor but misses the savings goal. The explanation names the affected month.
- A purchase becomes feasible after its deadline. The later date is visible without implying that the deadline was met.
- A fee changes the cheapest qualifying plan. The recommendation and itemized totals agree.
- An existing shortfall leaves zero safe capacity. The warning distinguishes the original shortfall from the additional impact of the purchase.
- Re-evaluation produces a distinct historical decision. Exploring a scenario does not silently create an expense or distort earlier forecasts.

The rules below define the frozen financial behavior. See the [baseline](baseline.md) for verification history and [open financial defects](../TODO.md) for known deviations.

## Phase 2 implementation rules

The [planner migration](../db/planner.sql) runs after [the original schema](../db/schema.sql) and [the shared outlook functions](../db/outlook.sql). It upgrades existing temporary demos under their session lock. Historical decisions made before the upgrade retain their original snapshots and summaries. Their missing comparisons are not reconstructed.

### Calendar and available cash

- The simulation starts on 20 November 2026. The chart and earliest full-payment search cover days 0–89 inclusive. A null earliest date means no date qualified in that window. Eligibility after it is unknown. A date that qualifies financially after the acquisition deadline is shown separately.
- Use effective events, including conservative pending debits. Expand recurring events from their original day, clamping to shorter months. Convert each occurrence at the latest available rate on or before the earlier of the occurrence date and simulation date. Round each movement to cents. A missing rate stops the calculation.
- Current cash excludes scheduled credits due today. The projected balance includes scheduled movements. Check the opening reserve and every projected daily closing balance before, during and after payment. Existing breaches disqualify the scenario. The period ends on the later of day 89 and the option’s last payment.
- Cumulative savings starts at zero before the first forecast day. Monthly savings is eligible net movement from the first to the last calendar day, including past activity in the first month, projected activity in the last month, fees and installments. Every touched month must meet the goal. No surplus carries forward to cover a different month. Only recorded recurrences continue. No additional salary is inferred.
- Immediate capacity is zero if the baseline already fails. Otherwise take the least of current reserve headroom, minimum daily headroom and first-month savings above target. Cap the request figure at its price and set it to zero for an expired deadline. The dashboard figure is price independent.

### Payment conventions

The purchase date must meet the deadline. Repayment may finish later. A cash purchase has no financing cost. For illustrative comparisons, use three monthly payments at 12% nominal annual interest with a 199 base-currency fee for EMI, or three interest-free payments without fees for BNPL. These examples are adjustable simulations, not offers. Equivalent supplied terms take precedence. Eligible cash wins, then lowest total repayment, shortest tenure and lowest option ID.

The first installment and entire fee are due at purchase. Interest starts on the remaining principal after that payment. For monthly rate `i = annual basis points / 120000`, principal `P` and `n` payments, the regular advance installment is `P × i / ((1 + i) × (1 − (1 + i)^(-n)))`, or `P / n` at zero interest. Round regular installments and monthly interest to cents, reserve at least one cent of principal for each remaining installment, and clear the exact outstanding balance on the final date. A price below one cent per installment is ineligible for that term.

A Wait result preserves the baseline in stored forecast snapshots. Its comparison chart also shows the hypothetical impact of paying cash. Suggested discretionary reductions are limited to half the preceding 30 days’ eligible category outflows per 30-day period for up to 90 days. Remaining shortfall measures the larger cash reserve or savings gap less these hypothetical reductions. It does not establish that cuts arrive in time.

### Reproduce the reference decisions

Run `python -m pytest tests/test_planner.py tests/test_sql.py tests/test_flow.py` on a disposable database as described in the [setup instructions](../README.md#storage-and-verification). The standalone forecast is available at `GET /api/users/1/forecast`. Use `POST /api/requests/2/preview` with `{"price":"30000.00","proposed_date":"2026-12-20","tenure_months":5}` to compare a hypothetical laptop. A preview is read-only. `POST /api/requests/2/decide` versions the original request and saves its terms, comparisons, daily projections and explanations. The existing audit hash covers selected decision fields only.

| Original purchase | Phase 2 result | Reason |
| --- | --- | --- |
| ₹5,000 headphones | Safe Now | The minimum projected balance is ₹25,010. November savings fall to ₹25,010. |
| ₹45,000 laptop | Split Plan | Three illustrative ₹15,000 BNPL payments end on 20 January 2027. The lowest balance is ₹15,010. No full-payment date meets the savings target within 90 days. |
| ₹90,000 gaming PC | Wait | Cash misses the reserve by ₹69,990 on 28 November. The illustrative BNPL payment also exceeds capacity. The previously suggested December cash date would violate the monthly goal. |
