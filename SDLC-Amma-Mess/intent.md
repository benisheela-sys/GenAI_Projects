# Intent: Amma Mess

Why this project exists. `docs/requirements.md` says what the system must do.

Everything here comes from the owner's first message or answers on 27 December 2026, except items marked **[A]**, which are assumptions, and the Open questions.

## Problem

Amma Mess serves 150 to 200 customers and gets 200 to 400 orders a day across breakfast, lunch, evening snacks and dinner. Every order is a WhatsApp message, and several staff read them from one number.

The owner named four problems:

- **Missed or wrong orders.**
- **Monthly bill mistakes.**
- **Unpaid money:** cash, UPI or monthly dues are not collected, or nobody is sure who has paid.
- **Delivery delays and calls** from customers asking where their food is.

## Proposed outcome

"A complete food ordering, delivery, and billing management system for Amma Mess."

1. **First:** staff tools. One order list, a kitchen screen with cooking totals, and a record of every payment and balance.
2. Riders update each delivery from their phone.
3. **Then:** customers order through a WhatsApp bot with tap menus, in Tamil and English, without staff typing the order.
4. Customers get a WhatsApp message when their food is picked up by the rider and when it is delivered.
5. Customers who pay in advance have a balance that each order is deducted from. When it is too low, advance orders stop until they top up, but they can still pay at handover.

## Affected users and systems

**Users**
- Customers: about half pay in advance, and the rest pay by cash or UPI at handover.
- Counter staff, who take orders today.
- Kitchen staff.
- The mess's own riders, and outside riders at busy times.
- The owner.

**Systems**
- The WhatsApp Business app, where orders arrive today. The bot needs Meta's WhatsApp Business Platform.
- UPI, checked by hand for now. A payment gateway may come later.

## Constraints

- Orders close at 7 AM, 11 AM, 3 PM and 7 PM for the four meals.
- The menu is the same every day.
- Customers cannot change or cancel an order after confirming it. Staff can.
- Pickup, or delivery within 5 km. The fee depends on distance, and staff set the distance once for each customer.
- The bot uses tap menus only, with no AI.
- Every staff member has their own login and sees only what their role needs.
- No GST today, but it must be possible to add later.
- Built in Python, because the project owner will maintain it.

## Not included for now

A customer mobile app, a live map of riders, automatic meal plans, automatic UPI checks, and GST bills.

## Success measure

Not decided yet. Suggested, one for each problem **[A]**:

| Problem | Possible measure |
|---|---|
| Missed or wrong orders | Number reported each week |
| Bill mistakes | Number of balances customers dispute each month |
| Unpaid money | Total dues older than 30 days |
| Delays and calls | "Where is my food" calls each day |

Counting these for a week before staff start using the system would give something to compare with.

## Open questions

1. Which success measures matter most, and what are today's numbers?
2. What are the menu, the prices and the delivery rates?
3. Should the kitchen and rider screens be in Tamil, English or both?
4. How much can be spent each month on hosting and WhatsApp messages?
5. Will the bot use a new WhatsApp number, as recommended, or the current one?
6. Are the **[A]** rules in `docs/requirements.md` right?
7. When should staff start using it?
