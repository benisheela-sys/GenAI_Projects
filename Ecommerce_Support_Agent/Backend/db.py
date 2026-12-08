import os
import sqlite3
from datetime import datetime

DB_PATH = "Backend/Data/store.db"

SEED_PRODUCTS = [
    ("P0001", "Hair Care", "Rosemary Water for Hair (200 ml)", 450.00, 49),
    ("P0002", "Lip Care", "Tinted Berry Lip Balm (4.5 gm)", 200.00, 47),
    ("P0003", "Face Care", "Fusion Formula Night Cream (25 gm)", 350.00, 49),
    ("P0004", "Face Care", "Hyaluronic Skin Barrier Repair Face Cream", 600.00, 45),
    ("P0005", "Lip Care", "Beetroot Plumping Lip Balm (5 gm)", 250.00, 49),
    ("P0006", "Face Care", "Super Light Gel Oil-Free Moisturizer With Cera (50 gm)", 400.00, 49),
    ("P0007", "Eye Care", "Snail Mucin Under Eye Serum Patches (32 Pcs)", 500.00, 49),
    ("P0008", "Eye Care", "Advanced Organics Tea Tree Skin Clearing Eye Mask (15 gm)", 600.00, 48),
    ("P0009", "Face Care", "Rice Brightening Toner With Cucumber (120 ml)", 530.00, 48),
    ("P0010", "Face Care", "Rice Water Dewy Face Toner with Rice Water for Glass Skin 150 ml", 800.00, 48),
]


def get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
    except sqlite3.OperationalError:
        conn.execute("PRAGMA journal_mode=DELETE;")
    return conn


def init_db():
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                product_id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                product_name TEXT NOT NULL,
                price REAL NOT NULL,
                quantity INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                order_date TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                customer_email TEXT NOT NULL,
                phone_number TEXT NOT NULL,
                product_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                unit_price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                total_amount REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'Confirmed'
            );

            CREATE TABLE IF NOT EXISTS carts (
                session_id TEXT NOT NULL,
                product_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                unit_price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                total_amount REAL NOT NULL,
                PRIMARY KEY (session_id, product_id)
            );

            CREATE TABLE IF NOT EXISTS last_orders (
                session_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                message TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_orders_order_id ON orders(order_id);
            CREATE INDEX IF NOT EXISTS idx_orders_email ON orders(customer_email);
            CREATE INDEX IF NOT EXISTS idx_history_session ON chat_history(session_id);
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO products (product_id, category, product_name, price, quantity) VALUES (?, ?, ?, ?, ?)",
                SEED_PRODUCTS,
            )


def save_history(session_id: str, role: str, message: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO chat_history (timestamp, session_id, role, message) VALUES (?, ?, ?, ?)",
            (timestamp, session_id, role, message),
        )


def get_session_history(session_id: str, limit: int = 10) -> str:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT timestamp, role, message FROM (
                SELECT id, timestamp, role, message
                FROM chat_history
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
            ) ORDER BY id ASC
            """,
            (session_id, limit),
        ).fetchall()
    return "\n".join(
        f"[{r['timestamp']}] [{session_id}] [{r['role']}]: {r['message']}" for r in rows
    )


def get_session_messages(session_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT role, message FROM chat_history WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
    return [
        {"role": "user" if r["role"] == "USER" else "assistant", "content": r["message"]}
        for r in rows
    ]


init_db()