import os
import pandas as pd

os.makedirs("Backend/Data/Output", exist_ok=True)

# 1. Create Inventory_Detail.xlsx with updated Order_Detail columns
products = pd.DataFrame([
    {"ProductID": "P001", "Product Name": "HydraGlow Vitamin C Serum", "Price": 25.00, "Quantity": 15},
    {"ProductID": "P002", "Product Name": "Velvet Matte Lipstick - Ruby", "Price": 18.00, "Quantity": 0},
    {"ProductID": "P003", "Product Name": "Satin Matte Lipstick - Rose", "Price": 19.00, "Quantity": 10},
    {"ProductID": "P004", "Product Name": "Aloe Soothing Face Wash", "Price": 12.00, "Quantity": 20},
])

orders = pd.DataFrame(columns=[
    "OrderID",
    "OrderDate",
    "CustomerName",
    "CustomerEmail",
    "ProductID",
    "ProductName",
    "UnitPrice",
    "Quantity",
    "TotalAmount",
    "Status",
])

with pd.ExcelWriter("Backend/Data/Inventory_Detail.xlsx", engine="openpyxl") as writer:
    products.to_excel(writer, sheet_name="Product_Stock_Detail", index=False)
    orders.to_excel(writer, sheet_name="Order_Detail", index=False)

# 2. Only create default FAQ_Questions.txt if it does not already exist
faq_path = "Backend/Data/FAQ_Questions.txt"
if not os.path.exists(faq_path):
    with open(faq_path, "w", encoding="utf-8") as f:
        f.write("Q: Are your cosmetic products cruelty-free?\nA: Yes, 100% cruelty-free.\n")

# 3. Ensure History.txt exists
open("Backend/Data/History.txt", "a", encoding="utf-8").close()

print("Data files initialized successfully with updated Order_Detail schema!")