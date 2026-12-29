# Design: Amma Mess

One FastAPI application with Jinja2 pages and PostgreSQL (SQLAlchemy, Alembic). When online: Docker behind Caddy with https.

## Order status
```
received -> cooking -> ready -> picked up                 (customer collects)
                             -> picked up -> delivered    (rider)
(staff can cancel until the customer has the food; details in ../spec.md)
```

## Tables
| Table | Contents | Step |
|---|---|---|
| `staff` | name, login, password hash, role, active | 1 |
| `meals` | names, cut-off time, active | 1 |
| `menu_items`, `menu_item_meals` | names, price, available; which meals offer the item | 1 |
| `fee_bands` | label, up to km, fee | 1 |
| `settings` | UPI ID and name, low-balance level | 1 |
| `customers` | name, phone, address, pay type, fee band, active (language is added in step 6) | 2 |
| `orders`, `order_items`, `order_events` | the order, its items with names and prices as ordered, who changed what and when | 2 |
| `ledger` | charges, returns, payments, top-ups, refunds and reversals; a database trigger blocks edits and deletes | 3 |
| `delivery_runs`, `cash_checks` | rider or outside rider and private link; cash expected and counted | 4 |
| `wa_messages`, `bot_sessions` | message IDs, delivery status, bot step | 6 |

## Rules for the code
- Money is in whole rupees.
- `ledger` rows are never edited or deleted. Mistakes are fixed with a reversal.
- Balances, dues and paid status are calculated, never stored.
- Only `app/rules/` changes data.

## WhatsApp
- A new number for the bot, connected directly to Meta's Cloud API. The current number stays for staff chats.
- List messages hold about 10 rows, so longer menus are paged.
- The webhook checks Meta's signature and ignores repeated messages.
- Check Meta's current India rate card before step 6. Working limit: about ₹5,200 a month (400 orders x 3 messages x 30 days x ₹0.145).
