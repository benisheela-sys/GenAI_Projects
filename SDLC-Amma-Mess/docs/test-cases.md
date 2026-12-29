# Test cases

Last run: 27 December 2026. Every case below passed.

| Test | Where | Result |
|---|---|---|
| Full day in a real browser, phone size (360 x 640) | Temporary copy on the owner's computer, made-up data | 39 of 39 |
| Live website checks | https://amma-mess.benisheela.tech | 5 of 5 |
| Automated rule tests (pytest) | Temporary copy | 115 of 115 |

Test orders are never put in the live app, because money entries cannot be deleted.

## Run them again

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
.venv\Scripts\python tests/browser_check.py
.venv\Scripts\python tests/browser_check.py --live https://amma-mess.benisheela.tech
```

The database must be running (`docker compose up -d --wait`), and Chrome or Edge installed.

## The sample day, worked out by hand

| | Amount |
|---|---|
| Sales | 230 + 200 + 200 + 360 + 50 + 130 + 50 = ₹1220, from 7 orders |
| Cash | 230 + 50 + 50 (old due) + 200 (rider) - 100 (refund) + 70 - 70 (undone) = ₹430 |
| UPI | 500 (top-up) + 360 + 130 = ₹990 |

Two free cancellations and one order still waiting for its distance band are not sales.

## Sign-in and setup

| Case | What must happen | Result |
|---|---|---|
| S1 | Wrong password is refused; the right one opens Today | Passed |
| S2 | Owner adds the menu in English and Tamil | Passed |
| S3 | Owner sets delivery fees by distance | Passed |
| S4 | Owner adds staff; a short password is refused | Passed |
| S5 | Each person can open only their own pages | Passed |

## Orders

| Case | What must happen | Result |
|---|---|---|
| O1 | New customer, pickup order | Passed |
| O2 | New delivery customer waits for a distance band, then the fee is added | Passed |
| O3 | Advance customer: top-up, then the order comes out of the balance | Passed |
| O4 | Balance too low: refused, what was typed stays, then paid at handover | Passed |
| O5 | Double tap on Save order makes one order | Passed |
| O6 | Change an order before cooking | Passed |
| O7 | Cancel before the cut-off returns the advance | Passed |
| O8 | A new price does not change old orders | Passed |
| O9 | Find: a wrong number and an empty search explain what to do | Passed |

## Kitchen

| Case | What must happen | Result |
|---|---|---|
| K1 | Kitchen totals are right, and cooking cannot start early | Passed |
| K2 | Kitchen never receives names, phone numbers, addresses or money | Passed |
| K3 | After the cut-off, one button starts the meal; the waiting order stays | Passed |
| K4 | A late order needs a reason, and the kitchen sees only the new one | Passed |
| K5 | An out-of-date screen or a double tap does not skip a step | Passed |
| K6 | Kitchen marks every order ready | Passed |

## Handover and dues

| Case | What must happen | Result |
|---|---|---|
| H1 | Pickup: cash, UPI, and not paid | Passed |
| H2 | A due is paid later; paying too much is refused | Passed |

## Delivery and cash

| Case | What must happen | Result |
|---|---|---|
| D1 | A delivery cannot leave without a rider | Passed |
| D2 | Rider sees only the orders given to them | Passed |
| D3 | A cancelled order is announced to the rider | Passed |
| D4 | Rider delivers: cash from one, nothing from the advance customer | Passed |
| D5 | Outside rider's link works without a login, and stops when the counter stops it | Passed |
| D6 | Cash check: a wrong count needs a reason | Passed |

## Money

| Case | What must happen | Result |
|---|---|---|
| M1 | Only the owner can refund or undo; the balance follows | Passed |
| M2 | The monthly statement ends with the same balance | Passed |

## Dashboard and reports

| Case | What must happen | Result |
|---|---|---|
| R1 | Today's figures match totals worked out by hand | Passed |
| R2 | Reports match by item, meal and person, with no customer names | Passed |

## Access

| Case | What must happen | Result |
|---|---|---|
| A1 | Switching off a staff member signs them out at once | Passed |
| A2 | After sign out, Back does not show private pages | Passed |
| A3 | Five wrong passwords lock that login for five minutes | Passed |

## A busy day

| Case | What must happen | Result |
|---|---|---|
| V1 | 300 orders for one meal: totals match and pages stay quick | Passed |

## Screens

| Case | What must happen | Result |
|---|---|---|
| X1 | Every screen fits a small phone, with large buttons and clear text | Passed |
| X2 | No page had a script error | Passed |

## Privacy

| Case | What must happen | Result |
|---|---|---|
| P1 | The server's log has no phone numbers, names or private links, and no errors | Passed |

## The live website (nothing is saved)

| Case | What must happen | Result |
|---|---|---|
| L1 | The sign-in page opens over https | Passed |
| L2 | http moves to https | Passed |
| L3 | No page opens without signing in | Passed |
| L4 | A wrong private link and the programmer pages show nothing | Passed |
| L5 | Privacy settings are sent with each page | Passed |

## For you to try on your own phone

Nobody has tested these yet. A computer cannot check them.

| Case | Do this | It should |
|---|---|---|
| Y1 | Open the website on your phone and sign in | Show the page called Today |
| Y2 | Look at the kitchen page from where the cook stands | Be readable without walking closer |
| Y3 | As a rider, tap Call and Map on an order | Open the phone app, and the right place in Google Maps |
| Y4 | Send an outside rider's link to another phone on WhatsApp | Open the list without a login |
| Y5 | Print a monthly statement | Fit on the paper with nothing cut off |
| Y6 | Ask a native Tamil reader to check the item names | Read naturally |
