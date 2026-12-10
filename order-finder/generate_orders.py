"""Generate ~1,000 realistic Daily Brew orders starting from the PDF sample rows."""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

SEED = 42
TOTAL_ROWS = 1000
BASE_DIR = Path(__file__).resolve().parent
ORDERS_CSV = BASE_DIR / "orders.csv"

SAMPLE_ROWS = [
    ["DB10231", "9876500011", "Asha R", "2026-11-20T10:12:00", "shipped", "Delhivery", "DL883201", "560034", "Cold Brew 6-pack x1", "540"],
    ["DB10232", "9876500022", "Rohit K", "2026-11-21T14:40:00", "delivered", "BlueDart", "BD772110", "400050", "Beans 250g x2", "798"],
    ["DB10233", "9876500011", "Asha R", "2026-11-25T09:05:00", "packed", "", "", "560034", "Instant Coffee x3", "747"],
    ["DB10234", "9876500033", "Meera S", "2026-11-18T18:22:00", "returned", "Delhivery", "DL883355", "110017", "Cold Brew 6-pack x1", "540"],
]

FIRST_NAMES = [
    "Aarav", "Ananya", "Arjun", "Diya", "Ishan", "Kavya", "Karan", "Neha",
    "Priya", "Rahul", "Riya", "Rohan", "Sanya", "Siddharth", "Tanvi", "Vikram",
    "Zoya", "Aditya", "Pooja", "Nikhil",
]
LAST_INITIALS = list("ABCDGHKMNPRSTV")
PINCODES = ["560034", "400050", "110017", "500081", "411001", "600001", "700001", "380015", "302001", "560001"]
CATALOG = [
    ("Cold Brew 6-pack", 540),
    ("Hazelnut Cold Brew 6-pack", 570),
    ("Beans 250g", 399),
    ("Instant Coffee", 249),
]
STATUSES = ["delivered", "delivered", "delivered", "shipped", "packed", "returned"]
COURIERS = [("Delhivery", "DL"), ("BlueDart", "BD")]


def build_customers(rng):
    """Build a pool of repeat customers so phone lookups return order history."""
    customers = []
    for idx in range(320):
        phone = f"98765{10000 + idx:05d}"
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_INITIALS)}"
        pincode = rng.choice(PINCODES)
        customers.append((phone, name, pincode))
    return customers


def generate_orders():
    """Write SAMPLE_ROWS plus synthetic orders up to TOTAL_ROWS."""
    rng = random.Random(SEED)
    customers = build_customers(rng)
    anchor = datetime(2026, 12, 10, 18, 0, 0)

    rows = list(SAMPLE_ROWS)
    used_awbs = {r[6] for r in rows if r[6]}
    next_id = 10235
    awb_counter = 883400

    while len(rows) < TOTAL_ROWS:
        phone, name, pincode = rng.choice(customers)
        days_ago = rng.randint(0, 28)
        seconds_offset = rng.randint(0, 86399)
        created_at = (anchor - timedelta(days=days_ago, seconds=seconds_offset)).strftime("%Y-%m-%dT%H:%M:%S")
        status = rng.choice(STATUSES)

        if status == "packed":
            courier, awb = "", ""
        else:
            courier, prefix = rng.choice(COURIERS)
            awb = f"{prefix}{awb_counter}"
            awb_counter += 1
            while awb in used_awbs:
                awb = f"{prefix}{awb_counter}"
                awb_counter += 1
            used_awbs.add(awb)

        item_name, unit_price = rng.choice(CATALOG)
        qty = rng.choice([1, 1, 1, 2, 3])
        items = f"{item_name} x{qty}"
        total = str(unit_price * qty)

        rows.append([
            f"DB{next_id}",
            phone,
            name,
            created_at,
            status,
            courier,
            awb,
            pincode,
            items,
            total,
        ])
        next_id += 1

    header = ["order_id", "customer_phone", "customer_name", "created_at", "status", "courier", "awb", "pincode", "items", "total"]
    with open(ORDERS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)

    print(f"Generated {len(rows)} orders in {ORDERS_CSV}")


if __name__ == "__main__":
    generate_orders()
