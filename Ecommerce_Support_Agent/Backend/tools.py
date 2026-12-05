import os
import uuid
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
import pandas as pd
from filelock import FileLock
from crewai.tools import tool
from dotenv import load_dotenv

load_dotenv()

EXCEL_PATH = "Backend/Data/Inventory_Detail.xlsx"
EXCEL_LOCK = FileLock(f"{EXCEL_PATH}.lock")
FAQ_PATH = "Backend/Data/FAQ_Questions.txt"
OUTPUT_DIR = "Backend/Data/Output"

# In-memory shopping cart keyed by session_id
CARTS: dict[str, list[dict]] = {}


@tool("Check Product Stock")
def check_product_stock(query: str = "") -> str:
    """Fetches all cosmetic products, prices, and available stock quantities from Product_Stock_Detail."""
    with EXCEL_LOCK:
        df = pd.read_excel(EXCEL_PATH, sheet_name="Product_Stock_Detail")
    return df.to_string(index=False)


@tool("Add Product To Cart")
def add_to_cart(session_id: str, product_id: str, quantity: int) -> str:
    """Checks stock and adds a cosmetic product to the user's shopping cart without finalizing the order yet."""
    with EXCEL_LOCK:
        stock_df = pd.read_excel(EXCEL_PATH, sheet_name="Product_Stock_Detail")

    match = stock_df[stock_df["ProductID"].str.upper() == product_id.upper()]
    if match.empty:
        return f"ProductID {product_id} not found."

    idx = match.index[0]
    available_qty = int(stock_df.at[idx, "Quantity"])
    product_name = stock_df.at[idx, "Product Name"]
    unit_price = float(stock_df.at[idx, "Price"])

    cart = CARTS.setdefault(session_id, [])
    already_in_cart = sum(item["Quantity"] for item in cart if item["ProductID"] == product_id.upper())

    if available_qty < (already_in_cart + quantity):
        in_stock = stock_df[stock_df["Quantity"] > 0][["ProductID", "Product Name", "Price", "Quantity"]]
        return (
            f"Insufficient stock for {product_name} (Available: {available_qty}, Already in cart: {already_in_cart}). "
            f"Recommend one of these in-stock alternatives:\n{in_stock.to_string(index=False)}"
        )

    # Merge if product already exists in cart, else append
    for item in cart:
        if item["ProductID"] == product_id.upper():
            item["Quantity"] += quantity
            item["TotalAmount"] = item["UnitPrice"] * item["Quantity"]
            break
    else:
        cart.append({
            "ProductID": product_id.upper(),
            "ProductName": product_name,
            "UnitPrice": unit_price,
            "Quantity": quantity,
            "TotalAmount": unit_price * quantity,
        })

    cart_total = sum(i["TotalAmount"] for i in cart)
    summary = "\n".join(
        f"- {i['ProductName']} ({i['ProductID']}) x{i['Quantity']} = ${i['TotalAmount']:.2f}"
        for i in cart
    )
    return (
        f"Added {product_name} x{quantity} to cart.\n"
        f"Current Cart:\n{summary}\n"
        f"Cart Subtotal: ${cart_total:.2f}\n"
        "Ask the user if they would like to add any other products or finalize their order."
    )


@tool("View Cart")
def view_cart(session_id: str) -> str:
    """Shows all products currently in the user's shopping cart."""
    cart = CARTS.get(session_id, [])
    if not cart:
        return "The shopping cart is currently empty."
    cart_total = sum(i["TotalAmount"] for i in cart)
    summary = "\n".join(
        f"- {i['ProductName']} ({i['ProductID']}) x{i['Quantity']} = ${i['TotalAmount']:.2f}"
        for i in cart
    )
    return f"Current Cart:\n{summary}\nCart Subtotal: ${cart_total:.2f}"


@tool("Finalize Cart And Generate Bill")
def finalize_cart_order(session_id: str, customer_name: str, customer_email: str) -> str:
    """Finalizes all items in the user's cart, deducts stock, updates Order_Detail, and generates one billing Excel sheet."""
    cart = CARTS.get(session_id, [])
    if not cart:
        return "Cannot finalize order because the cart is empty. Please add a product first."

    with EXCEL_LOCK:
        stock_df = pd.read_excel(EXCEL_PATH, sheet_name="Product_Stock_Detail")
        order_df = pd.read_excel(EXCEL_PATH, sheet_name="Order_Detail")

        # 1. Re-verify stock for every item in the cart
        for item in cart:
            match = stock_df[stock_df["ProductID"].str.upper() == item["ProductID"]]
            if match.empty or int(stock_df.at[match.index[0], "Quantity"]) < item["Quantity"]:
                return f"Insufficient stock for {item['ProductName']}. Please update your cart."

        # 2. Deduct stock and build order rows under a single OrderID
        order_id = f"ORD-{uuid.uuid4().hex[:6].upper()}"
        order_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        order_rows = []

        for item in cart:
            idx = stock_df[stock_df["ProductID"].str.upper() == item["ProductID"]].index[0]
            stock_df.at[idx, "Quantity"] = int(stock_df.at[idx, "Quantity"]) - item["Quantity"]

            order_rows.append({
                "OrderID": order_id,
                "OrderDate": order_date,
                "CustomerName": customer_name,
                "CustomerEmail": customer_email,
                "ProductID": item["ProductID"],
                "ProductName": item["ProductName"],
                "UnitPrice": item["UnitPrice"],
                "Quantity": item["Quantity"],
                "TotalAmount": item["TotalAmount"],
                "Status": "Confirmed",
            })

        new_orders_df = pd.DataFrame(order_rows)
        order_df = pd.concat([order_df, new_orders_df], ignore_index=True)

        with pd.ExcelWriter(EXCEL_PATH, engine="openpyxl") as writer:
            stock_df.to_excel(writer, sheet_name="Product_Stock_Detail", index=False)
            order_df.to_excel(writer, sheet_name="Order_Detail", index=False)

    # 3. Generate Billing Excel Sheet in Backend/Data/Output/<OrderID>.xlsx
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    bill_path = os.path.join(OUTPUT_DIR, f"{order_id}.xlsx")
    new_orders_df.to_excel(bill_path, sheet_name="Billing_Detail", index=False, engine="openpyxl")

    grand_total = sum(row["TotalAmount"] for row in order_rows)
    CARTS[session_id] = []  # Clear cart after checkout

    return (
        f"Order confirmed! OrderID: {order_id} | Date: {order_date} | "
        f"Items: {len(order_rows)} | Grand Total: ${grand_total:.2f}. "
        f"Billing sheet saved to {bill_path}."
    )


@tool("Check Order Status")
def check_order_status(identifier: str) -> str:
    """Verifies order details from Order_Detail strictly using an OrderID (e.g., ORD-123456) or CustomerEmail. Do NOT pass a customer name."""
    cleaned = identifier.strip()

    # Reject lookup if input is neither an OrderID nor an email address
    if not (cleaned.upper().startswith("ORD-") or "@" in cleaned):
        return (
            "Order lookup requires a valid OrderID (e.g., ORD-XXXXXX) or CustomerEmail. "
            "Please ask the customer to provide their Order Number or Email ID."
        )

    with EXCEL_LOCK:
        df = pd.read_excel(EXCEL_PATH, sheet_name="Order_Detail")

    matches = df[
        (df["OrderID"].astype(str).str.upper() == cleaned.upper()) |
        (df["CustomerEmail"].astype(str).str.lower() == cleaned.lower())
    ]
    if matches.empty:
        return f"No orders found matching '{cleaned}'."
    return matches.to_string(index=False)


@tool("Read FAQ Document")
def read_faq_document(query: str = "") -> str:
    """Reads official cosmetic store FAQs strictly from Backend/Data/FAQ_Questions.txt."""
    with open(FAQ_PATH, "r", encoding="utf-8") as f:
        return f.read()


@tool("Send Escalation Email")
def send_escalation_email(customer_name: str, customer_email: str, issue_summary: str) -> str:
    """Sends an escalation email to beni.sheela@gmail.com when a user has a complaint or needs human support."""
    sender = os.getenv("SMTP_EMAIL")
    password = os.getenv("SMTP_PASSWORD")
    recipient = os.getenv("SUPPORT_EMAIL", "beni.sheela@gmail.com")

    body = f"Customer Name: {customer_name}\nCustomer Email: {customer_email}\nIssue: {issue_summary}"
    msg = MIMEText(body)
    msg["Subject"] = f"Support Escalation - {customer_name}"
    msg["From"] = sender
    msg["To"] = recipient

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender, password)
            server.sendmail(sender, recipient, msg.as_string())
        return "Escalation email sent successfully to support."
    except Exception as e:
        return f"Escalation logged, but email delivery failed: {str(e)}"