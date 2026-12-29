---
name: mess-ux
description: Ease-of-use rules for Amma Mess screens and wording. Use when writing or changing the spec, a mock, a page, a template, an error message or a WhatsApp message for Amma Mess customers, counter staff, kitchen staff or riders.
---

# Amma Mess: ease of use

Draft by Claude from `spec.md` section 7. The owner has not approved it yet.

Staff use these screens during a meal rush. Customers open them on small Android phones, in Tamil or English.

## Screen
1. Design for 360 x 640 first. No sideways scrolling.
2. Buttons, inputs and choices are at least 48 px high.
3. The status headline and the main button are visible without scrolling.
4. One main button per screen, for the next step. It says what will happen: "Mark ready", not "Update".
5. If a button affects more than one order, say how many beside it.
6. Write status in words. Never show it by colour alone.
7. Text contrast is at least 4.5 to 1.

## Status
Use the same words everywhere: Received, Cooking, Ready, Picked up, Delivered, Cancelled.
- For pickup, Picked up means the customer has the food.
- For delivery, Picked up means the rider has it. Tell the customer it is on the way.
- Never show a time the kitchen has not given.

## Words
- Short, plain sentences. No technical words or error codes.
- Every error says what is wrong and what to do next.
- Customer text is always in Tamil and English, with a switch. A native Tamil reader checks new Tamil text.
- Item names on staff pages are in both languages.

## Mistakes
- A double tap or an out-of-date screen must not skip a step or create a second order.
- Do not show customers a change or cancel button. Only staff can do that.
- Keep what the person typed when a form is refused.

## Before finishing
1. Open every state at 360 x 640, in both languages, for pickup and delivery.
2. Include the error and "Order not found" states.
3. Report each rule that fails or was not checked. Do not say it passes without looking.
