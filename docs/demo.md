# Five-minute Wallnut demo

[Setup](../README.md#run-on-windows) · [Financial rules](affordability.md) · [Known issues](../TODO.md)

**Opening question:** “Asha has ₹33,510. How much can she spend today without missing rent, bills or her savings goal?”

Use the default local mode. No Gemini key, account, real receipt or preliminary inbox processing is needed. Launch once before presenting so the initial downloads are complete. Use a fresh browser profile or confirm **Assumptions → Start over** if the current demo can be discarded. Keep the launcher open. On a phone, **More** contains Planner, History, Assumptions and Under the Hood.

## 1. Explain the dashboard

The simulation date is **20 November 2026**. Asha earns ₹60,000 monthly and pays ₹20,000 rent. She wants a ₹10,000 reserve and ₹5,000 in monthly savings. Her opening dashboard shows ₹33,510 on hand, ₹30,010 projected November savings and **₹20,010 safe to spend**.

Open **Why ₹20,010 instead of ₹33,510?** and point to the ₹3,500 AirNet bill on 28 November. It brings the projected balance to ₹30,010 before salary. Subtract the ₹10,000 reserve to explain the ₹20,010 limit. The planner also checks the monthly goal.

## 2. Compare all three answers

On **Overview**, select each saved purchase and choose **Check affordability**. Return to Overview between examples. These checks save decisions. They do not spend money.

| Sample | Expected answer | What to point out |
| --- | --- | --- |
| Laptop · ₹45,000 | Split Plan | Three illustrative interest-free BNPL payments of ₹15,000. The final payment is 20 January 2027. No lump sum qualifies in the 90-day search. |
| Headphones · ₹5,000 | Safe Now | The forecast stays above the reserve. The lowest balance is ₹25,010. |
| Gaming PC · ₹90,000 | Wait | Cash misses the reserve by ₹69,990 on 28 November. Compare the shortfall with suggested cuts. Cuts are hypothetical. |

Choose **Inspect 90-day impact** for Headphones or **Try what-if or wait** for Laptop to inspect a day and compare balances with and without the purchase. Explain that the chart covers 90 days while installment eligibility covers the full commitment.

## 3. Change the decision without spending money

In **Forecast**, select Laptop, enter **30000** for the price and choose **Wait one month**. Choose **View comparison** and expect **Fits on selected date** for 20 December. This changes both price and date. The original laptop decision remains ₹45,000 in History. **Preview** evaluates temporary terms. In Planner, **Re-decide** saves a new version at the original price for today.

## 4. Show the database behind the result

Reopen the saved laptop decision in **History** and choose **Inspect math**. Use a saved decision for the audit exercise. A preview has no saved audit entry.

- In the decision breakdown, point out the limiting day, financial events and selected schedule.
- In **Evidence**, show how the AirNet amendment replaces ₹3,000 with ₹3,500. MongoDB preserves the original message. PostgreSQL determines which amount counts.
- In **Data model** and **Queries**, inspect a relationship and a predefined query with its actual execution plan. Timings vary by machine.
- In **Audit**, choose **Verify chain**, **Test integrity**, then **Verify chain** again. Show the failed check. Choose **Restore amount** and verify again. This illustrates modification detection for selected fields only.

## 5. Correct a receipt and reset

Do this last because it changes the starting figures. Open **Scan**, choose **Receipt image**, select [the bundled StyleHub receipt](../buyorwait/seed_assets/receipt_stylehub.png) and choose **Extract for review**. Leave external processing off.

The sample reads ₹6,000. Correct it to **₹600**, use **Test receipt** as the description, and confirm it as a separate expense. If OCR is unavailable, enter a cleared INR expense for ₹600 dated 14 November 2026 manually. Use only one entry.

Expect **₹32,910 current balance** and **₹19,410 safe to spend**. For an imported receipt, **Records → Details → Source** shows the original evidence. A separate browser profile should still show ₹33,510 and ₹20,010.

Finish with **Assumptions → Start over** and confirm. The dashboard returns to the initial amounts and the three original decisions are restored. Stop with **Ctrl+C** when finished.

## If something looks wrong

Check the demo date, active browser profile and prior edits. The default session lasts one hour. After expiry, reopen a fresh demo. If an example still differs, capture the input, expected figure and observed figure before resetting. Review the [known defects](../TODO.md). Never use real banking information or the destructive seed command during a presentation.
