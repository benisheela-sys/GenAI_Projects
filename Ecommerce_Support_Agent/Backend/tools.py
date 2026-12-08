import os
import re
import uuid
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import pandas as pd
from crewai.tools import tool
from dotenv import load_dotenv
from Backend.db import get_conn
from Backend.rag import search_faq_semantic

load_dotenv()

OUTPUT_DIR = "Backend/Data/Output"


def _get_last_order(session_id: str) -> str:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT order_id FROM last_orders WHERE session_id = ?", (session_id,)
        ).fetchone()
    return row["order_id"] if row else ""


def _set_last_order(session_id: str, order_id: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO last_orders (session_id, order_id) VALUES (?, ?)",
            (session_id, order_id),
        )


def _format_cart_table(cart: list[dict]) -> str:
    header = (
        "| Product Name | Unit Price | Qty | Total |\n"
        "| :--- | :---: | :---: | :---: |"
    )
    rows = [
        f"| {i['ProductName']} | ₹{i['UnitPrice']:.2f} | {i['Quantity']} | ₹{i['TotalAmount']:.2f} |"
        for i in cart
    ]
    cart_total = sum(i["TotalAmount"] for i in cart)
    return f"{header}\n" + "\n".join(rows) + f"\n\n**Cart Subtotal:** ₹{cart_total:.2f}"


def _calc_expected_delivery(order_date_val) -> str:
    try:
        dt = pd.to_datetime(order_date_val)
        start_date = (dt + pd.offsets.BDay(2)).strftime("%d %b %Y (%A)")
        end_date = (dt + pd.offsets.BDay(3)).strftime("%d %b %Y (%A)")
        return f"{start_date} to {end_date} (2 to 3 business working days from order date)"
    except Exception:
        return "2 to 3 business working days from the order date"


def _send_order_confirmation_email(
    customer_name: str,
    customer_email: str,
    order_id: str,
    grand_total: float,
    bill_path: str,
    is_update: bool = False,
) -> bool:
    sender = (os.getenv("SMTP_EMAIL") or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or "").replace(" ", "").strip()
    if not sender or not password or not customer_email:
        return False

    action = "Updated" if is_update else "Confirmed"
    msg = MIMEMultipart()
    msg["Subject"] = f"Order {action} - {order_id}"
    msg["From"] = sender
    msg["To"] = customer_email

    body = (
        f"Hi {customer_name},\n\n"
        f"Your order ({order_id}) has been {action.lower()}!\n"
        f"Grand Total: ₹{grand_total:.2f}\n"
        f"Expected Delivery: 2 to 3 business working days.\n\n"
        f"Your billing sheet is attached to this email.\n\n"
        f"Thank you for shopping with us!"
    )
    msg.attach(MIMEText(body, "plain"))

    if os.path.exists(bill_path):
        with open(bill_path, "rb") as f:
            part = MIMEBase("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f'attachment; filename="{order_id}.xlsx"')
        msg.attach(part)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender, password)
            server.sendmail(sender, [customer_email], msg.as_string())
        return True
    except Exception as e:
        print(f"[SMTP ORDER EMAIL ERROR] {e}")
        return False


def _load_cart_items(session_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT product_id, product_name, unit_price, quantity, total_amount FROM carts WHERE session_id = ?",
            (session_id,),
        ).fetchall()
    return [
        {
            "ProductID": r["product_id"],
            "ProductName": r["product_name"],
            "UnitPrice": float(r["unit_price"]),
            "Quantity": int(r["quantity"]),
            "TotalAmount": float(r["total_amount"]),
        }
        for r in rows
    ]


def get_cart_data(session_id: str) -> dict:
    cart = _load_cart_items(session_id)
    subtotal = round(sum(i["TotalAmount"] for i in cart), 2)
    return {"items": cart, "subtotal": subtotal}


def clear_session_cart(session_id: str) -> str:
    with get_conn() as conn:
        conn.execute("DELETE FROM carts WHERE session_id = ?", (session_id,))
    return "Your shopping cart has been cleared."


@tool("Get Product Categories")
def get_product_categories() -> str:
    """Returns the unique list of cosmetic product categories from the store inventory."""
    with get_conn() as conn:
        rows = conn.execute("SELECT DISTINCT category FROM products ORDER BY category ASC").fetchall()
    if not rows:
        return "No product categories found."
    return "Available Categories:\n" + "\n".join(f"- {r['category']}" for r in rows)


@tool("Check Product Stock")
def check_product_stock(query: str = "") -> str:
    """Fetches cosmetic products from the store inventory. Pass a Category name (e.g., 'Face Care') or a product keyword (e.g., 'serum', 'hair oil') to filter results."""
    with get_conn() as conn:
        df = pd.read_sql_query(
            "SELECT product_id AS ProductID, category AS Category, product_name AS 'Product Name', price AS Price, quantity AS Quantity FROM products",
            conn,
        )

    q = query.strip().lower()
    if not q or q in {"all", "products", "list", "catalog"}:
        return df.to_string(index=False)

    cat_match = df[df["Category"].astype(str).str.strip().str.lower() == q]
    if not cat_match.empty:
        return cat_match.to_string(index=False)

    keywords = [w for w in re.findall(r"\w+", q) if len(w) > 2]
    mask = (
        df["Product Name"].astype(str).str.lower().str.contains(q, na=False)
        | df["Category"].astype(str).str.lower().str.contains(q, na=False)
    )
    if not mask.any() and keywords:
        for kw in keywords:
            mask |= (
                df["Product Name"].astype(str).str.lower().str.contains(kw, na=False)
                | df["Category"].astype(str).str.lower().str.contains(kw, na=False)
            )

    matched = df[mask]
    if matched.empty:
        return f"No products found matching '{query}'."
    return matched.to_string(index=False)


def set_cart_items_bulk(session_id: str, items: list[dict]) -> str:
    """Adds/updates multiple selected products in the SQLite cart, returns a Markdown table, and suggests a complementary item."""
    selected = [i for i in items if int(i.get("quantity", 0)) > 0]
    if not selected:
        return "Please select a quantity greater than 0 for at least one product before adding to cart."

    errors = []
    added_names = []
    last_category = ""

    with get_conn() as conn:
        for req in selected:
            pid_in = str(req.get("product_id", "")).strip().upper()
            pname_in = str(req.get("product_name", "")).strip()
            qty = int(req.get("quantity", 0))

            row = conn.execute(
                "SELECT * FROM products WHERE UPPER(product_id) = ? OR LOWER(product_name) = ?",
                (pid_in, pname_in.lower()),
            ).fetchone()

            if not row:
                errors.append(f"Product '{pname_in or pid_in}' not found.")
                continue

            if qty > int(row["quantity"]):
                errors.append(f"Insufficient stock for **{row['product_name']}**.")
                continue

            total_amt = round(float(row["price"]) * qty, 2)
            conn.execute(
                """
                INSERT INTO carts (session_id, product_id, product_name, unit_price, quantity, total_amount)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id, product_id) DO UPDATE SET
                    quantity = excluded.quantity,
                    total_amount = excluded.total_amount
                """,
                (session_id, row["product_id"], row["product_name"], float(row["price"]), qty, total_amt),
            )
            added_names.append(f"{row['product_name']} (Qty: {qty})")
            last_category = row["category"]

    cart = _load_cart_items(session_id)

    recommendation = ""
    if last_category and cart:
        cart_pids = [c["ProductID"] for c in cart]
        placeholders = ",".join("?" for _ in cart_pids)
        with get_conn() as conn:
            rec = conn.execute(
                f"""
                SELECT product_name, price FROM products
                WHERE category = ? AND quantity > 0 AND product_id NOT IN ({placeholders})
                LIMIT 1
                """,
                [last_category, *cart_pids],
            ).fetchone()
        if rec:
            recommendation = (
                f"💡 **You might also like ({last_category}):** "
                f"**{rec['product_name']}** — ₹{float(rec['price']):.2f}"
            )

    parts = []
    if added_names:
        parts.append("**Added to cart:** " + ", ".join(added_names))
    if errors:
        parts.append("**Notes:** " + " ".join(errors))
    if cart:
        parts.append(f"**Current Cart:**\n\n{_format_cart_table(cart)}")
        if recommendation:
            parts.append(recommendation)
        parts.append("Would you like to add any other products, or are you ready to generate the bill?")
    else:
        parts.append("Your shopping cart is currently empty.")

    return "\n\n".join(parts)


def get_session_tools(session_id: str):
    """Returns thread-safe cart tools permanently bound to the active session_id."""

    @tool("View Cart")
    def view_cart() -> str:
        """Shows all products currently in the user's shopping cart."""
        cart = _load_cart_items(session_id)
        if not cart:
            return "The shopping cart is currently empty."
        return f"**Current Cart:**\n\n{_format_cart_table(cart)}"

    @tool("Remove From Cart")
    def remove_from_cart(product_name_or_id: str) -> str:
        """Removes a specific product from the user's shopping cart by ProductID or Product Name."""
        target = product_name_or_id.strip().lower()
        with get_conn() as conn:
            cur = conn.execute(
                "DELETE FROM carts WHERE session_id = ? AND (LOWER(product_id) = ? OR LOWER(product_name) LIKE ?)",
                (session_id, target, f"%{target}%"),
            )
            deleted = cur.rowcount

        if deleted == 0:
            return f"Could not find '{product_name_or_id}' in your cart."

        new_cart = _load_cart_items(session_id)
        if not new_cart:
            return f"Removed **{product_name_or_id}**. Your shopping cart is now empty."
        return f"Removed **{product_name_or_id}** from your cart.\n\n**Updated Cart:**\n\n{_format_cart_table(new_cart)}"

    @tool("Clear Cart")
    def clear_cart() -> str:
        """Empties all items from the user's shopping cart."""
        return clear_session_cart(session_id)

    @tool("Finalize Cart And Generate Bill")
    def finalize_cart_order(
        customer_name: str,
        customer_email: str,
        phone_number: str,
    ) -> str:
        """Finalizes all items in the user's cart, deducts stock, logs the order in SQLite, exports an Excel invoice, and emails confirmation. Requires customer_name, customer_email, and a valid 10-digit Indian mobile number."""
        cleaned_name = str(customer_name or "").strip()
        if not cleaned_name or cleaned_name.lower() in {"customer", "user", "guest", "unknown", "none", "n/a"}:
            return "Customer Name is required before generating the bill. Please ask the customer for their Name, Email ID, and 10-digit Indian Mobile Number."

        if not customer_email or "@" not in customer_email:
            return "A valid Customer Email ID is required before generating the bill. Please ask the customer for their Email ID."

        cleaned_phone = re.sub(r"[\s\-]", "", str(phone_number or ""))
        phone_match = re.match(r"^(?:\+91|91|0)?([6-9]\d{9})$", cleaned_phone)
        if not phone_match:
            return (
                "Invalid phone number. Please provide a valid 10-digit Indian mobile number "
                "(starting with 6, 7, 8, or 9, e.g., 9876543210 or +91 9876543210)."
            )
        formatted_phone = f"+91{phone_match.group(1)}"

        cart = _load_cart_items(session_id)
        if not cart:
            return "Cannot finalize order because the cart is empty. Please add a product first."

        order_id = f"ORD-{uuid.uuid4().hex[:6].upper()}"
        order_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        order_rows = []

        with get_conn() as conn:
            for item in cart:
                prod = conn.execute(
                    "SELECT quantity FROM products WHERE product_id = ?", (item["ProductID"],)
                ).fetchone()
                if not prod or int(prod["quantity"]) < item["Quantity"]:
                    return f"Insufficient stock for {item['ProductName']}. Please update your cart."

            for item in cart:
                conn.execute(
                    "UPDATE products SET quantity = quantity - ? WHERE product_id = ?",
                    (item["Quantity"], item["ProductID"]),
                )
                conn.execute(
                    """
                    INSERT INTO orders (
                        order_id, order_date, customer_name, customer_email, phone_number,
                        product_id, product_name, unit_price, quantity, total_amount, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed')
                    """,
                    (
                        order_id, order_date, cleaned_name, customer_email, formatted_phone,
                        item["ProductID"], item["ProductName"], item["UnitPrice"],
                        item["Quantity"], item["TotalAmount"],
                    ),
                )
                order_rows.append({
                    "OrderID": order_id,
                    "OrderDate": order_date,
                    "CustomerName": cleaned_name,
                    "CustomerEmail": customer_email,
                    "PhoneNumber": formatted_phone,
                    "ProductID": item["ProductID"],
                    "ProductName": item["ProductName"],
                    "UnitPrice": item["UnitPrice"],
                    "Quantity": item["Quantity"],
                    "TotalAmount": item["TotalAmount"],
                    "Status": "Confirmed",
                })

            conn.execute("DELETE FROM carts WHERE session_id = ?", (session_id,))

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        bill_path = os.path.join(OUTPUT_DIR, f"{order_id}.xlsx")
        pd.DataFrame(order_rows).to_excel(bill_path, sheet_name="Billing_Detail", index=False, engine="openpyxl")

        _set_last_order(session_id, order_id)

        grand_total = sum(row["TotalAmount"] for row in order_rows)
        email_sent = _send_order_confirmation_email(
            cleaned_name, customer_email, order_id, grand_total, bill_path, is_update=False
        )
        email_note = f" Confirmation email sent to {customer_email}." if email_sent else ""

        return (
            f"Order confirmed! OrderID: {order_id} | Date: {order_date} | "
            f"Customer: {cleaned_name} ({customer_email}, {formatted_phone}) | "
            f"Items: {len(order_rows)} | Grand Total: ₹{grand_total:.2f}. "
            f"Billing sheet saved to {bill_path}.{email_note}"
        )

    @tool("Append Cart To Last Order")
    def append_to_last_order() -> str:
        """Appends all items currently in the user's cart to this session's last confirmed order automatically. Requires NO arguments and NO user details."""
        target_order_id = _get_last_order(session_id)
        if not target_order_id:
            return "No previous order found for this session. Use 'Finalize Cart And Generate Bill' to create a new order."

        cart = _load_cart_items(session_id)
        if not cart:
            return "Cannot append to the order because the cart is currently empty. Please add products first."

        with get_conn() as conn:
            existing = conn.execute(
                "SELECT * FROM orders WHERE order_id = ?", (target_order_id,)
            ).fetchall()
            if not existing:
                return f"Order '{target_order_id}' not found."

            status = existing[0]["status"]
            if status.lower() != "confirmed":
                return f"Order {target_order_id} is currently '{status}' and cannot be modified. Please create a new order instead."

            for item in cart:
                prod = conn.execute(
                    "SELECT quantity FROM products WHERE product_id = ?", (item["ProductID"],)
                ).fetchone()
                if not prod or int(prod["quantity"]) < item["Quantity"]:
                    return f"Insufficient stock for {item['ProductName']}. Please update your cart."

            customer_name = existing[0]["customer_name"]
            customer_email = existing[0]["customer_email"]
            phone_number = existing[0]["phone_number"]
            order_date = existing[0]["order_date"]

            for item in cart:
                conn.execute(
                    "UPDATE products SET quantity = quantity - ? WHERE product_id = ?",
                    (item["Quantity"], item["ProductID"]),
                )
                dup = conn.execute(
                    "SELECT id, quantity, unit_price FROM orders WHERE order_id = ? AND product_id = ?",
                    (target_order_id, item["ProductID"]),
                ).fetchone()
                if dup:
                    new_qty = int(dup["quantity"]) + item["Quantity"]
                    new_total = round(float(dup["unit_price"]) * new_qty, 2)
                    conn.execute(
                        "UPDATE orders SET quantity = ?, total_amount = ? WHERE id = ?",
                        (new_qty, new_total, dup["id"]),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO orders (
                            order_id, order_date, customer_name, customer_email, phone_number,
                            product_id, product_name, unit_price, quantity, total_amount, status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed')
                        """,
                        (
                            target_order_id, order_date, customer_name, customer_email, phone_number,
                            item["ProductID"], item["ProductName"], item["UnitPrice"],
                            item["Quantity"], item["TotalAmount"],
                        ),
                    )

            conn.execute("DELETE FROM carts WHERE session_id = ?", (session_id,))

            updated_df = pd.read_sql_query(
                """
                SELECT order_id AS OrderID, order_date AS OrderDate, customer_name AS CustomerName,
                       customer_email AS CustomerEmail, phone_number AS PhoneNumber,
                       product_id AS ProductID, product_name AS ProductName,
                       unit_price AS UnitPrice, quantity AS Quantity,
                       total_amount AS TotalAmount, status AS Status
                FROM orders WHERE order_id = ?
                """,
                conn,
                params=(target_order_id,),
            )

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        bill_path = os.path.join(OUTPUT_DIR, f"{target_order_id}.xlsx")
        updated_df.to_excel(bill_path, sheet_name="Billing_Detail", index=False, engine="openpyxl")

        combined_items = [
            {
                "ProductName": r["ProductName"],
                "UnitPrice": float(r["UnitPrice"]),
                "Quantity": int(r["Quantity"]),
                "TotalAmount": float(r["TotalAmount"]),
            }
            for _, r in updated_df.iterrows()
        ]
        grand_total = sum(i["TotalAmount"] for i in combined_items)
        email_sent = _send_order_confirmation_email(
            customer_name, customer_email, target_order_id, grand_total, bill_path, is_update=True
        )
        email_note = f"\n\nUpdated confirmation email sent to {customer_email}." if email_sent else ""
        table_md = _format_cart_table(combined_items).replace("**Cart Subtotal:**", "**Updated Grand Total:**")

        return (
            f"Order **{target_order_id}** has been updated!\n\n"
            f"**Customer:** {customer_name} ({customer_email}, {phone_number})\n\n"
            f"{table_md}\n\n"
            f"Updated billing sheet saved to `{bill_path}`.{email_note}"
        )

    tools = [view_cart, remove_from_cart, clear_cart, finalize_cart_order]
    if _get_last_order(session_id):
        tools.append(append_to_last_order)
    return tools


@tool("Cancel Order")
def cancel_order(order_id: str) -> str:
    """Cancels an existing order if its Status is 'Confirmed' and automatically restores product quantities back to inventory."""
    target_id = order_id.strip().upper()
    if not target_id:
        return "Please provide a valid OrderID (e.g., ORD-XXXXXX) to cancel."

    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM orders WHERE UPPER(order_id) = ?", (target_id,)).fetchall()
        if not rows:
            return f"No order found with OrderID '{target_id}'."

        status = rows[0]["status"]
        if status.lower() == "cancelled":
            return f"Order **{target_id}** is already cancelled."
        if status.lower() != "confirmed":
            return f"Order **{target_id}** is currently '{status}' and cannot be cancelled automatically. Please contact support."

        for r in rows:
            conn.execute(
                "UPDATE products SET quantity = quantity + ? WHERE product_id = ?",
                (int(r["quantity"]), r["product_id"]),
            )
        conn.execute("UPDATE orders SET status = 'Cancelled' WHERE UPPER(order_id) = ?", (target_id,))

    return f"Order **{target_id}** has been **Cancelled**, and all item quantities have been restored to inventory."


@tool("Check Order Status")
def check_order_status(identifier: str) -> str:
    """Verifies order details and expected delivery date (2 to 3 business working days from OrderDate) strictly using an OrderID (e.g., ORD-850CCB) or CustomerEmail. Do NOT pass a customer name."""
    cleaned = identifier.strip()
    is_email = "@" in cleaned and " " not in cleaned
    is_order_id = (
        cleaned.upper().startswith("ORD-")
        or bool(re.match(r"^(?=.*\d)[A-Za-z]{1,4}-?[A-Za-z0-9]+$", cleaned))
    )

    if not (is_email or is_order_id):
        return (
            "Order lookup requires a valid OrderID (e.g., ORD-XXXXXX) or CustomerEmail. "
            "Please ask the customer to provide their Order Number or Email ID."
        )

    with get_conn() as conn:
        matches = pd.read_sql_query(
            """
            SELECT order_id AS OrderID, order_date AS OrderDate, customer_name AS CustomerName,
                   customer_email AS CustomerEmail, phone_number AS PhoneNumber,
                   product_id AS ProductID, product_name AS ProductName,
                   unit_price AS UnitPrice, quantity AS Quantity,
                   total_amount AS TotalAmount, status AS Status
            FROM orders
            WHERE UPPER(order_id) = ? OR LOWER(customer_email) = ?
            """,
            conn,
            params=(cleaned.upper(), cleaned.lower()),
        )

    if matches.empty:
        return f"No orders found matching '{cleaned}'."

    delivery_notes = []
    for oid, group in matches.groupby("OrderID"):
        order_date = group.iloc[0]["OrderDate"]
        status = str(group.iloc[0].get("Status", "")).strip()
        if status.lower() == "delivered":
            delivery_notes.append(f"- Order {oid}: Already Delivered.")
        elif status.lower() == "cancelled":
            delivery_notes.append(f"- Order {oid}: Cancelled.")
        else:
            est = _calc_expected_delivery(order_date)
            delivery_notes.append(f"- Order {oid} Expected Delivery Date: {est}")

    return matches.to_string(index=False) + "\n\nExpected Delivery:\n" + "\n".join(delivery_notes)


@tool("Read FAQ Document")
def read_faq_document(query: str = "") -> str:
    """Semantically searches and returns the most relevant sections from Backend/Data/FAQ_Questions.txt using FAISS."""
    return search_faq_semantic(query=query, top_k=4)


@tool("Send Escalation Email")
def send_escalation_email(customer_name: str, customer_email: str, issue_summary: str) -> str:
    """Sends an escalation email to the configured support team address when a user has a complaint, delivery issue, damaged item, or needs human support."""
    sender = (os.getenv("SMTP_EMAIL") or "").strip()
    password = (os.getenv("SMTP_PASSWORD") or "").replace(" ", "").strip()
    recipient = (os.getenv("SUPPORT_EMAIL") or "").strip()

    if not sender or not password or not recipient:
        print("[SMTP ERROR] SMTP_EMAIL, SMTP_PASSWORD, or SUPPORT_EMAIL is missing in .env")
        return "ERROR: Email could not be sent because SMTP/Support email credentials are not configured."

    body = (
        f"Customer Name: {customer_name}\n"
        f"Customer Email: {customer_email}\n"
        f"Issue Summary: {issue_summary}"
    )
    msg = MIMEText(body)
    msg["Subject"] = f"Support Escalation - {customer_name}"
    msg["From"] = sender
    msg["To"] = recipient

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender, password)
            server.sendmail(sender, [recipient], msg.as_string())
        print(f"[SMTP SUCCESS] Escalation email sent to {recipient}")
        return f"SUCCESS: Escalation email sent to {recipient}."
    except Exception as e:
        print(f"[SMTP ERROR] Failed to send email: {e}")
        return f"ERROR: Failed to send escalation email ({str(e)}). Do NOT tell the user the email was sent."