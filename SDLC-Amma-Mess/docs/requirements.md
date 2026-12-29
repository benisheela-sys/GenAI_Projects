# Requirements: Amma Mess

From the owner's answers on 27 December 2026. **[A]** marks an assumption the owner has not confirmed.

## Business today
- 150 to 200 customers and 200 to 400 orders a day.
- Several staff read orders from one WhatsApp Business app number.
- Problems: missed or wrong orders, billing mistakes, unpaid money, delivery delays and calls.

## Orders
| ID | Requirement |
|---|---|
| O1 | Every customer orders each day. There is no automatic meal plan. |
| O2 | Meals and cut-offs: breakfast 7 AM, lunch 11 AM, evening snacks 3 PM, dinner 7 PM. |
| O3 | The menu is the same every day. |
| O4 | Customers cannot change or cancel after confirming. Staff can. |
| O5 | Counter staff can add an order after the cut-off, with a reason. **[A]** |
| O6 | When staff cancel after the cut-off, they choose whether to charge. **[A]** |
| O7 | The kitchen sees total quantities and a packing list on a screen, and marks orders ready. |

## Delivery
| ID | Requirement |
|---|---|
| D1 | Customers collect, or get delivery within 5 km by own riders or outside help. |
| D2 | The fee depends on distance. The owner sets the rates in the app. |
| D3 | Staff set each customer's distance band once. |
| D4 | A new customer's first delivery order waits for D3. Until then it is flagged and not cooked. **[A]** |
| D5 | Riders tap Picked up and Delivered on a phone page. Outside riders use a private link. |

## Money
| ID | Requirement |
|---|---|
| M1 | About half the customers pay per order, by cash or UPI at handover. |
| M2 | About half pay in advance. Each order is deducted from their balance. |
| M3 | If the balance is too low, advance orders stop. The customer can still pay at handover. |
| M4 | Unused advance carries forward. |
| M5 | Advance money is deducted when the order is confirmed, and returned if staff cancel without charging. **[A]** |
| M6 | Food handed over unpaid becomes a due on the customer's account. **[A]** |
| M7 | Staff or riders mark UPI as paid. A payment gateway may come later. |
| M8 | No GST now. It must be possible to add later. |

## WhatsApp bot (stage 2)
| ID | Requirement |
|---|---|
| W1 | Tap menus only, in Tamil and English. No AI. |
| W2 | The bot offers today's open meals. After 7 PM it offers tomorrow's. **[A]** |
| W3 | Customers get a message when food is picked up by the rider and when it is delivered. |

## Staff and running
| ID | Requirement |
|---|---|
| S1 | Each person has their own login, as owner, counter, kitchen or rider. |
| S2 | The app records who took each order and payment. |
| S3 | Staff tools go live first, then the bot. |
| S4 | The project owner maintains it, in Python. |

## Open questions
1. Are the **[A]** items right?
2. What are the menu, the prices and the delivery rates?
3. Do kitchen staff or riders need their screens in Tamil?
4. What is the monthly running budget?
