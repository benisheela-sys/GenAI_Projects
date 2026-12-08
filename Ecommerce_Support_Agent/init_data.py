import os
import pandas as pd

os.makedirs("Backend/Data/Output", exist_ok=True)

products = pd.DataFrame([
    {"ProductID": "P0001", "Category": "Hair Care", "Product Name": "Rosemary Water for Hair (200 ml)", "Price": 450.00, "Quantity": 49},
    {"ProductID": "P0002", "Category": "Lip Care", "Product Name": "Tinted Berry Lip Balm (4.5 gm)", "Price": 200.00, "Quantity": 47},
    {"ProductID": "P0003", "Category": "Face Care", "Product Name": "Fusion Formula Night Cream (25 gm)", "Price": 350.00, "Quantity": 49},
    {"ProductID": "P0004", "Category": "Face Care", "Product Name": "Hyaluronic Skin Barrier Repair Face Cream", "Price": 600.00, "Quantity": 45},
    {"ProductID": "P0005", "Category": "Lip Care", "Product Name": "Beetroot Plumping Lip Balm (5 gm)", "Price": 250.00, "Quantity": 49},
    {"ProductID": "P0006", "Category": "Face Care", "Product Name": "Super Light Gel Oil-Free Moisturize With Cera (50 gm)", "Price": 400.00, "Quantity": 49},
    {"ProductID": "P0007", "Category": "Eye Care", "Product Name": "Snail Mucin Under Eye Serum Patches (32 Pcs)", "Price": 500.00, "Quantity": 49},
    {"ProductID": "P0008", "Category": "Eye Care", "Product Name": "Advanced Organics Tea Tree Skin Clearing Eye Mask (15 gm)", "Price": 600.00, "Quantity": 48},
    {"ProductID": "P0009", "Category": "Face Care", "Product Name": "Rice Brightening Toner With Cucumber (120 ml)", "Price": 530.00, "Quantity": 48},
    {"ProductID": "P0010", "Category": "Face Care", "Product Name": "Rice Water Dewy Face Toner with Rice Water for Glass Skin 150 ml", "Price": 800.00, "Quantity": 48},
])

orders = pd.DataFrame(columns=[
    "OrderID",
    "OrderDate",
    "CustomerName",
    "CustomerEmail",
    "PhoneNumber",
    "ProductID",
    "ProductName",
    "UnitPrice",
    "Quantity",
    "TotalAmount",
    "Status",
])

excel_path = "Backend/Data/Inventory_Detail.xlsx"
if not os.path.exists(excel_path):
    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        products.to_excel(writer, sheet_name="Product_Stock_Detail", index=False)
        orders.to_excel(writer, sheet_name="Order_Detail", index=False)

faq_path = "Backend/Data/FAQ_Questions.txt"
if not os.path.exists(faq_path):
    with open(faq_path, "w", encoding="utf-8") as f:
        f.write("Q: Are your cosmetic products cruelty-free?\nA: Yes, 100% cruelty-free.\n")

open("Backend/Data/History.txt", "a", encoding="utf-8").close()
print("Data files initialized successfully!")