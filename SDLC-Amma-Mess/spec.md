# Spec: Amma Mess ordering, delivery and billing

Based on `intent.md` (why) and `docs/requirements.md` (the owner's answers). This file says what the system must do. `mock.html` shows the two pages in sections 4 and 5.

- **[A]** marks an assumption the owner has not confirmed.
- Sections 7 and 8 match the project skills `mess-ux` and `mess-privacy` (in `.claude/skills/`). Claude drafted both, and the owner has not approved them yet.
- **Built so far:** staff logins, menu, delivery fees, settings, customers, order entry, the order list, the staff update page, the kitchen screen, payments, balances, dues, statements, the rider page, cash checks, the dashboard, reports and nightly backups. Online on the owner's Hostinger server since 27 December 2026, for trial. Not built: the bot and the customer status page.

## 1. Scope

**Stage 1:** order list, kitchen screen, payments and balances, rider page, dashboard. Staff type in WhatsApp orders.
**Stage 2:** WhatsApp bot, messages to customers, and the customer status page opened from a link in those messages.
**Not included:** customer app, live rider map, automatic meal plans, automatic UPI checks, GST bills, AI.

## 2. Users

| User | Does |
|---|---|
| Customer | Orders on WhatsApp, checks status on a private link |
| Counter | Takes orders, records payments and top-ups, sets distance bands, assigns riders |
| Kitchen | Sees totals and the packing list, starts cooking, marks orders ready |
| Rider | Sees their own deliveries, marks Picked up and Delivered, records payment |
| Owner | Everything, plus menu, prices, fees, staff, reports and refunds |

## 3. Order status

```
received -> cooking -> ready -> picked up                 (customer collects)
                             -> picked up -> delivered    (rider picks up, then delivers)
```

| ID | Rule |
|---|---|
| T1 | A new customer's first delivery order is received but waits until staff set the distance band. It cannot start cooking before that. **[A]** |
| T2 | After the cut-off, one button moves all of that meal's received orders to cooking, except those waiting under T1. **[A]** |
| T3 | Ready, picked up and delivered are marked one order at a time. |
| T4 | Staff can cancel until the customer has the food. After the cut-off they choose whether to charge. **[A]** |
| T7 | Staff can change items or pickup/delivery until cooking starts. After that they cancel and add a new order. **[A]** |
| T8 | Order numbers start at 101 each day and are not reused that day. **[A]** |
| T9 | The rider marks Picked up and Delivered. The counter can also do it if a rider cannot. |
| T5 | A double tap or an out-of-date screen must not skip a step. |
| T6 | Every change records who made it and when. |

## 4. Customer status page

| ID | Rule |
|---|---|
| C1 | Opens from a private link, with no login. |
| C2 | Shows the order number, meal, pickup or delivery, status, items, delivery fee and total. |
| C3 | Each status has a headline: "We have your order", "Your food is being cooked", "Your food is ready to collect", "You have collected your food", "Your food has been delivered", "Your order was cancelled". A cancelled order also says whether anything must be paid. |
| C4 | For delivery, ready says the food is waiting for the rider, and picked up says it is on the way. No page shows a time the kitchen has not given. |
| C5 | Says how to pay. For advance customers it says "Paid from your advance" and does not show the balance. **[A]** |
| C6 | Tamil and English. It opens in the customer's saved language and has a switch. |
| C7 | Updates by itself while the order is open. |
| C8 | Has no change or cancel button, because only staff can do that. |
| C9 | A wrong or expired link shows "Order not found" and how to get help on WhatsApp. |

## 5. Staff update page

| ID | Rule |
|---|---|
| U1 | Staff find an order by its number, or open it from the order list. |
| U2 | Shows items, quantities, status, pickup or delivery, customer name and amount to collect. The kitchen's version has no name or amount. |
| U3 | One main button for the next step: Start cooking (the whole meal, with the number of orders beside it), Mark ready, then Mark picked up or Rider picked up. |
| U4 | At pickup, staff must choose Cash, UPI or Not paid. Not paid becomes a due. **[A]** Advance customers skip this. |
| U5 | For delivery, the rider records the payment. |
| U6 | An unknown number shows "Order not found" with the number typed. An empty search asks for a number. |

## 5a. Riders and cash

| ID | Rule |
|---|---|
| R1 | The counter gives orders to riders. Riders do not pick their own. **[A]** |
| R2 | An order can be given out while it is cooking or ready, and taken back until the rider has it. A delivery cannot leave without a rider. |
| R3 | Riders see their nearest deliveries first, by distance band. **[A]** |
| R4 | An outside rider gets a private link for one round. More orders can be added to it, and the counter can stop it. |
| R5 | Riders are told when an order on their list is cancelled. |
| R6 | At the cash check, the counter enters the cash counted. If it does not match what the rider collected, a reason is needed. |
| R7 | Only rounds with every order delivered or cancelled are included in the cash check. |

## 5b. Dashboard and reports (owner only)

| ID | Rule |
|---|---|
| B1 | The dashboard shows today's orders and sales, cash and UPI received, late deliveries, orders waiting for a distance band, dues and low balances. |
| B2 | A delivery is late 2 hours after the meal's cut-off. The owner can change this in Settings. **[A]** |
| B3 | Sales count every order except free cancellations and deliveries still waiting for a distance band. **[A]** |
| B4 | Reports show sales by meal, item and day, and money received by person, for any dates up to a year. They contain no customer names. |
| B5 | The dashboard warns if there has been no backup for 26 hours. |

## 6. Orders and money

| ID | Rule |
|---|---|
| O1 | Orders close at 7 AM, 11 AM, 3 PM and 7 PM. The owner can change these. |
| O2 | Counter staff can add a late order, with a reason. **[A]** |
| O5 | Staff can enter orders for today and tomorrow. **[A]** |
| O3 | Submitting twice creates one order. |
| O4 | A price change affects new orders only. |
| M1 | An advance order is deducted when confirmed, and returned if cancelled without charge. **[A]** |
| M2 | If the balance is too low, the order is not accepted as an advance order. The customer can pay at handover instead. |
| M3 | Two orders at the same moment cannot spend the same balance. |
| M4 | Unused advance carries forward. |
| M6 | The delivery fee also comes out of the advance balance. **[A]** |
| M7 | An advance delivery that waits for its distance band is deducted when the band is set. If the balance is then too low, that order is paid at handover. **[A]** |
| M8 | A new customer's first order is paid at handover, because there is no balance yet. **[A]** |
| M9 | Changing an order before cooking moves only the difference. |
| M10 | A customer who pays at handover can pay only what they owe, not extra. **[A]** |
| M11 | Only the owner can refund or undo a money entry, with a reason. **[A]** |
| M12 | A statement shows any month: starting balance, every entry and the closing balance. It can be printed or sent as a WhatsApp summary. |
| M5 | Money entries are never edited or deleted. Mistakes are reversed. Balances are always calculated. |

## 7. Ease of use (skill: `mess-ux`) [A]

| ID | Rule |
|---|---|
| X1 | Works at 360 x 640 (a 5-inch Android phone) with no sideways scrolling. |
| X2 | Buttons, inputs and choices are at least 48 px high. |
| X3 | The status headline and the staff's main button are visible without scrolling. |
| X4 | Status is always written in words, never shown by colour alone. |
| X5 | Plain, short wording. Every error says what to do next. |
| X6 | Item names appear in Tamil and English on staff pages. |
| X7 | Text contrast is at least 4.5 to 1. |
| X8 | The same status words are used on every page and message: Received, Cooking, Ready, Picked up, Delivered, Cancelled. |
| X9 | When a form is refused, what the person typed stays. Passwords are the exception. |

## 8. Privacy (skill: `mess-privacy`) [A]

| ID | Rule |
|---|---|
| P1 | The status page never shows a name, phone number, address or balance, because links can be forwarded. |
| P2 | Links are long and random, never based on the order number, and are kept out of search engines and caches. Their address is not passed to other sites. |
| P3 | A link stops working at the end of the next day. It then looks the same as a wrong link. |
| P4 | The kitchen never sees names, phone numbers, addresses or money. Packets carry only the order number (confirmed by the owner). |
| P5 | Riders see the name, phone, address and amount to collect for their own open deliveries only. An outside rider's link ends the same day. |
| P6 | Names, phone numbers, addresses, passwords and private links are never written to logs, error messages or git. |
| P7 | Only sample data is used in mocks and tests. |
| P8 | Data a person may not see is left out of the page, not just hidden. |
| P9 | Customer data goes to no outside service except WhatsApp messages to that customer, unless the owner agrees. |
| P12 | The rider's Map button sends the delivery address, without a name or phone number, to Google Maps when tapped. **[A]** |
| P10 | Only what an order needs is collected: name, phone, language, and address for delivery. |
| P11 | Backups stay out of git and public folders. |

## 9. Checks before each part is accepted

- Every rule above has a test or a noted check by hand.
- Every page is tried with every role, signed out, and with a wrong or expired link.
- The personal data in each page's HTML is compared with the table in `mess-privacy`.
- Customer pages are checked in both languages at 360 x 640. A native Tamil reader checks the wording.

## 10. Open questions

1. Are the rules in the `mess-ux` and `mess-privacy` skills right?
2. Are the **[A]** rules right, especially one Start cooking button for each meal (T2)?
3. How long should names, phone numbers and addresses be kept?
4. Do kitchen staff and riders need their buttons in Tamil?
5. Which success measures in `intent.md` matter most?
