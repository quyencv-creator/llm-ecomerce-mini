"""Deterministic Faker seed (ARCHITECTURE §8): 300 customers, 150 SKUs, 1,000 orders.

Usage: uv run python -m data.seed   (truncates business tables, keeps doc_chunks)
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

import psycopg
from faker import Faker

from app.db.migrate import migrate
from app.db.settings import database_url

SEED = 42
N_CUSTOMERS, N_ORDERS = 300, 1000
CATEGORIES = {
    "TSHIRT": ("Áo thun", 150_000, 400_000), "JEANS": ("Quần jeans", 350_000, 900_000),
    "SHOE": ("Giày", 500_000, 2_500_000), "BAG": ("Túi xách", 300_000, 1_800_000),
    "PHONE": ("Ốp điện thoại", 50_000, 250_000), "WATCH": ("Đồng hồ", 800_000, 5_000_000),
}
WAREHOUSES = ["HN-01", "HCM-01", "DN-01"]
CITIES = ["Hà Nội", "TP. Hồ Chí Minh", "Đà Nẵng", "Hải Phòng", "Cần Thơ", "Huế", "Nha Trang"]
STATUS_WEIGHTS = {"pending": 6, "paid": 8, "packed": 6, "shipped": 15, "delivered": 55, "cancelled": 6,
                  "returned": 4}
CARRIERS = ["GHN", "GHTK", "ViettelPost", "J&T"]
RETURN_REASONS = ["Sai kích cỡ", "Sản phẩm lỗi", "Giao sai mẫu", "Không giống mô tả", "Đổi ý"]

TRUNCATE = ("TRUNCATE audit_log, pending_actions, returns, shipments, payments, order_items, orders, inventory, "
            "products, customers RESTART IDENTITY CASCADE")


def build(rng: random.Random, fake: Faker) -> dict[str, list[tuple]]:
    now = datetime(2026, 11, 30, tzinfo=UTC)
    customers = []
    for i in range(1, N_CUSTOMERS + 1):
        phone = "09" + "".join(str(rng.randint(0, 9)) for _ in range(8))
        customers.append((i, fake.name(), phone, f"user{i}@example.com", rng.choice(CITIES),
                          now - timedelta(days=rng.randint(30, 720))))

    products, inventory = [], []
    for cat, (label, lo, hi) in CATEGORIES.items():
        for n in range(1, 26):
            sku = f"SKU-{cat}-{n:02d}"
            products.append((sku, f"{label} mẫu {n:02d}", label, rng.randrange(lo, hi, 10_000)))
            for wh in WAREHOUSES:
                on_hand = rng.choice([0, 0, rng.randint(1, 5), rng.randint(5, 200)])
                inventory.append((sku, wh, on_hand, rng.randint(0, min(on_hand, 5))))

    orders, items, payments, shipments, returns = [], [], [], [], []
    statuses, weights = zip(*STATUS_WEIGHTS.items())
    for n in range(1, N_ORDERS + 1):
        oid = f"ORD-{1000 + n}"
        cust = rng.choice(customers)
        created = now - timedelta(days=rng.randint(0, 180), minutes=rng.randint(0, 1440))
        status = rng.choices(statuses, weights)[0]
        lines = rng.sample(products, rng.randint(1, 3))
        total = 0
        for p in lines:
            qty = rng.randint(1, 3)
            items.append((oid, p[0], qty, p[3]))
            total += qty * p[3]
        orders.append((oid, cust[0], status, total, fake.address().replace("\n", ", "), created,
                       created + timedelta(hours=rng.randint(1, 96))))

        method = rng.choice(["cod", "card", "bank_transfer", "ewallet"])
        pay_status = {"pending": "pending", "cancelled": rng.choice(["failed", "refunded"]),
                      "returned": "refunded"}.get(status, "succeeded")
        if method == "cod" and status in ("pending", "paid", "packed", "shipped"):
            pay_status = "pending"
        payments.append((f"PAY-{n:05d}", oid, method, pay_status, total, created))

        if status in ("shipped", "delivered", "returned"):
            ship_status = "in_transit" if status == "shipped" else "delivered"
            shipments.append((f"SHP-{n:05d}", oid, rng.choice(CARRIERS), f"TRK{rng.randint(10**9, 10**10 - 1)}",
                              ship_status, created + timedelta(days=rng.randint(1, 5))))
        if status == "returned" or (status == "delivered" and rng.random() < 0.05):
            r_status = "refunded" if status == "returned" else rng.choice(["requested", "approved", "rejected"])
            returns.append((oid, rng.choice(RETURN_REASONS), r_status, created + timedelta(days=rng.randint(3, 10))))

    return {"customers": customers, "products": products, "inventory": inventory, "orders": orders,
            "order_items": items, "payments": payments, "shipments": shipments, "returns": returns}


COLUMNS = {
    "customers": "id, full_name, phone, email, city, created_at",
    "products": "sku, name, category, price_vnd",
    "inventory": "sku, warehouse, on_hand, reserved",
    "orders": "id, customer_id, status, total_vnd, shipping_address, created_at, updated_at",
    "order_items": "order_id, sku, qty, unit_price_vnd",
    "payments": "id, order_id, method, status, amount_vnd, created_at",
    "shipments": "id, order_id, carrier, tracking_no, status, updated_at",
    "returns": "order_id, reason, status, created_at",
}


def seed(url: str | None = None) -> dict[str, int]:
    migrate(url)
    rng, fake = random.Random(SEED), Faker("vi_VN")
    Faker.seed(SEED)
    data = build(rng, fake)
    with psycopg.connect(url or database_url()) as conn, conn.cursor() as cur:
        cur.execute(TRUNCATE)
        for table, cols in COLUMNS.items():
            with cur.copy(f"COPY {table} ({cols}) FROM STDIN") as copy:
                for row in data[table]:
                    copy.write_row(row)
        cur.execute("SELECT setval('customers_id_seq', (SELECT max(id) FROM customers))")
    return {t: len(rows) for t, rows in data.items()}


if __name__ == "__main__":
    for table, n in seed().items():
        print(f"{table:12s} {n}")
