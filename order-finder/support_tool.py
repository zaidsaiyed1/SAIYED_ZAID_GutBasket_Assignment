"""Part C: "Where is my order?" CLI support tool backed by indexed SQLite."""

import argparse
import csv
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ORDERS_CSV = BASE_DIR / "orders.csv"
TICKETS_CSV = BASE_DIR / "tickets.csv"
DB_PATH = BASE_DIR / "support.db"
SENT_LOG = BASE_DIR / "sent_replies.log"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    courier TEXT,
    awb TEXT,
    pincode TEXT NOT NULL,
    items TEXT NOT NULL,
    total INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    created_at TEXT NOT NULL,
    channel TEXT NOT NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sent_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL,
    order_id TEXT,
    customer_phone TEXT NOT NULL,
    reply_text TEXT NOT NULL,
    sent_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_phone_created
    ON orders (customer_phone, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_awb
    ON orders (awb);
CREATE INDEX IF NOT EXISTS idx_tickets_phone_status
    ON tickets (customer_phone, status);
"""


def parse_as_of(as_of_str):
    """Parse --as-of YYYY-MM-DD (end of day) or return current timestamp."""
    if not as_of_str:
        return datetime.now()
    dt = datetime.fromisoformat(as_of_str)
    if len(as_of_str.strip()) == 10:
        dt = dt.replace(hour=23, minute=59, second=59)
    return dt


def _csv_signature():
    return f"{ORDERS_CSV.stat().st_mtime_ns}:{TICKETS_CSV.stat().st_mtime_ns}"


def init_db(force_reset=False):
    """Create SQLite schema + indexes and load CSVs when missing, changed, or reset."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)

    sig = _csv_signature()
    row = conn.execute("SELECT value FROM meta WHERE key = 'csv_sig'").fetchone()
    needs_load = force_reset or row is None or row["value"] != sig

    if needs_load:
        with conn:
            conn.execute("DELETE FROM orders")
            conn.execute("DELETE FROM tickets")

            with open(ORDERS_CSV, newline="", encoding="utf-8") as f:
                order_rows = [
                    (
                        r["order_id"].strip(),
                        r["customer_phone"].strip(),
                        r["customer_name"].strip(),
                        r["created_at"].strip(),
                        r["status"].strip().lower(),
                        r["courier"].strip(),
                        r["awb"].strip(),
                        r["pincode"].strip(),
                        r["items"].strip(),
                        int(r["total"]),
                    )
                    for r in csv.DictReader(f)
                ]
            conn.executemany(
                "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                order_rows,
            )

            with open(TICKETS_CSV, newline="", encoding="utf-8") as f:
                ticket_rows = [
                    (
                        r["ticket_id"].strip(),
                        r["customer_phone"].strip(),
                        r["created_at"].strip(),
                        r["channel"].strip().lower(),
                        r["message"].strip(),
                        r["status"].strip().lower(),
                    )
                    for r in csv.DictReader(f)
                ]
            conn.executemany(
                "INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?)",
                ticket_rows,
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('csv_sig', ?)",
                (sig,),
            )
    return conn


def is_overdue_shipped(order, as_of):
    """Return True if order is still 'shipped' more than 7 days after created_at."""
    if order["status"] != "shipped":
        return False
    created = datetime.fromisoformat(order["created_at"])
    return (as_of - created) > timedelta(days=7)


def get_open_ticket_counts(conn):
    """Return mapping of customer_phone -> count of open tickets."""
    rows = conn.execute(
        "SELECT customer_phone, COUNT(*) AS cnt FROM tickets WHERE status = 'open' GROUP BY customer_phone"
    ).fetchall()
    return {r["customer_phone"]: r["cnt"] for r in rows}


def lookup_customer_orders(conn, query):
    """Look up phone, order ID, or AWB and return all orders for matched customer(s), newest first."""
    q = query.strip()
    if not q:
        return []

    phones = conn.execute(
        """
        SELECT DISTINCT customer_phone
        FROM orders
        WHERE customer_phone = ?
           OR UPPER(order_id) = UPPER(?)
           OR (awb != '' AND UPPER(awb) = UPPER(?))
        """,
        (q, q, q),
    ).fetchall()

    if not phones:
        return []

    phone_list = [r["customer_phone"] for r in phones]
    placeholders = ",".join("?" for _ in phone_list)
    return conn.execute(
        f"""
        SELECT * FROM orders
        WHERE customer_phone IN ({placeholders})
        ORDER BY created_at DESC
        """,
        phone_list,
    ).fetchall()


def build_suggested_reply(order, customer_name, overdue=False):
    """Build a status-specific suggested reply from the customer's latest order."""
    if order is None:
        return (
            f"Hi {customer_name}, we couldn't locate an order under this phone number. "
            "Could you please share your order ID (e.g. DB10231) so we can check right away?"
        )

    oid = order["order_id"]
    status = order["status"]
    courier = order["courier"] or "our courier partner"
    awb = order["awb"] or "pending"

    templates = {
        "packed": (
            f"Hi {customer_name}, your order {oid} ({order['items']}) is packed and ready for dispatch. "
            "Orders ship within 1-2 business days, and you will receive your courier AWB tracking link as soon as it is picked up."
        ),
        "shipped": (
            (
                f"Hi {customer_name}, apologies for the delay on order {oid} ({order['items']}). "
                f"It shipped via {courier} (AWB: {awb}) over 7 days ago and hasn't been marked delivered yet. "
                "We are escalating this with the courier on priority and will update you shortly."
            )
            if overdue
            else (
                f"Hi {customer_name}, your order {oid} ({order['items']}) has been shipped via {courier} "
                f"(AWB: {awb}). Delivery usually takes 3-7 business days depending on your pin code."
            )
        ),
        "delivered": (
            f"Hi {customer_name}, our records show your order {oid} ({order['items']}) was delivered via "
            f"{courier} (AWB: {awb}). If you haven't received it or anything arrived damaged/missing, "
            "please reply here and our team will resolve it right away."
        ),
        "returned": (
            f"Hi {customer_name}, your order {oid} ({order['items']}) via {courier} (AWB: {awb}) "
            "is marked as returned to origin. Please confirm whether you prefer a full refund or a free reshipment."
        ),
    }
    return templates.get(status, f"Hi {customer_name}, we are checking order {oid} and will update you shortly.")


def format_order_line(order, as_of):
    """Format a single order row with optional overdue flag."""
    overdue_tag = " [FLAG: SHIPPED >7 DAYS, NOT DELIVERED]" if is_overdue_shipped(order, as_of) else ""
    tracking = f"{order['courier']} / {order['awb']}" if order["awb"] else "Awaiting dispatch"
    return (
        f"  - {order['order_id']} | {order['created_at']} | {order['status'].upper():9s} | "
        f"{order['items']} (Rs {order['total']}) | {tracking} | Pin {order['pincode']}{overdue_tag}"
    )


def print_search_results(conn, query, as_of):
    """Search and display all orders for the matched customer, newest first."""
    orders = lookup_customer_orders(conn, query)
    if not orders:
        print(f"\nNo orders found matching '{query}'.")
        return

    open_counts = get_open_ticket_counts(conn)
    grouped = {}
    for o in orders:
        grouped.setdefault(o["customer_phone"], []).append(o)

    for phone, cust_orders in grouped.items():
        name = cust_orders[0]["customer_name"]
        open_cnt = open_counts.get(phone, 0)
        ticket_flag = f" [FLAG: {open_cnt} OPEN TICKETS]" if open_cnt > 1 else ""
        print(f"\nCustomer: {name} | Phone: {phone} | Orders: {len(cust_orders)} (newest first){ticket_flag}")
        for o in cust_orders:
            print(format_order_line(o, as_of))


def print_flags(conn, as_of):
    """Display overdue shipped orders (>7 days) and customers with >1 open ticket."""
    shipped_orders = conn.execute(
        "SELECT * FROM orders WHERE status = 'shipped' ORDER BY created_at ASC"
    ).fetchall()
    overdue = [o for o in shipped_orders if is_overdue_shipped(o, as_of)]

    print(f"\n=== FLAG 1: Shipped > 7 days ago & not delivered (as of {as_of.strftime('%Y-%m-%d')}) ===")
    if not overdue:
        print("None.")
    else:
        print(f"Total overdue shipped orders: {len(overdue)} (showing first 15):")
        for o in overdue[:15]:
            days = (as_of - datetime.fromisoformat(o["created_at"])).days
            print(f"  - {o['order_id']} | {o['customer_name']} ({o['customer_phone']}) | "
                  f"{days}d ago | {o['courier']} {o['awb']} | {o['items']}")

    multi_tickets = conn.execute(
        """
        SELECT customer_phone, COUNT(*) AS cnt, GROUP_CONCAT(ticket_id, ', ') AS ticket_ids
        FROM tickets
        WHERE status = 'open'
        GROUP BY customer_phone
        HAVING COUNT(*) > 1
        ORDER BY cnt DESC
        """
    ).fetchall()

    print("\n=== FLAG 2: Customers with > 1 open ticket ===")
    if not multi_tickets:
        print("None.")
    else:
        for row in multi_tickets:
            cust = conn.execute(
                "SELECT customer_name FROM orders WHERE customer_phone = ? LIMIT 1",
                (row["customer_phone"],),
            ).fetchone()
            name = cust["customer_name"] if cust else "Unknown"
            print(f"  - {name} ({row['customer_phone']}): {row['cnt']} open tickets ({row['ticket_ids']})")


def record_sent_reply(conn, ticket_id, order_id, phone, reply_text):
    """Persist sent reply to sent_replies table + log file and close the ticket in SQLite."""
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    with conn:
        conn.execute(
            "INSERT INTO sent_replies (ticket_id, order_id, customer_phone, reply_text, sent_at) VALUES (?, ?, ?, ?, ?)",
            (ticket_id, order_id, phone, reply_text, now),
        )
        conn.execute("UPDATE tickets SET status = 'closed' WHERE ticket_id = ?", (ticket_id,))

    with open(SENT_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{now}] Ticket {ticket_id} | Phone {phone} | Order {order_id or 'N/A'}\n{reply_text}\n---\n")


def read_edited_reply():
    """Read an edited reply from terminal (multi-line supported; blank line finishes)."""
    print("Enter edited reply (press Enter on an empty line to finish):")
    lines = []
    while True:
        line = input()
        if line == "":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def review_open_tickets(conn, as_of, interactive=True):
    """Show open tickets with latest order, flags, and editable suggested reply."""
    open_tickets = conn.execute(
        "SELECT * FROM tickets WHERE status = 'open' ORDER BY created_at ASC"
    ).fetchall()

    if not open_tickets:
        print("\nNo open tickets.")
        return

    open_counts = get_open_ticket_counts(conn)

    for ticket in open_tickets:
        phone = ticket["customer_phone"]
        latest = conn.execute(
            "SELECT * FROM orders WHERE customer_phone = ? ORDER BY created_at DESC LIMIT 1",
            (phone,),
        ).fetchone()

        cust_name = latest["customer_name"] if latest else "Customer"
        overdue = is_overdue_shipped(latest, as_of) if latest else False
        open_cnt = open_counts.get(phone, 0)

        flags = []
        if overdue:
            flags.append("SHIPPED >7 DAYS")
        if open_cnt > 1:
            flags.append(f"{open_cnt} OPEN TICKETS")
        flag_str = f" | FLAGS: {', '.join(flags)}" if flags else ""

        print(f"\n--- Ticket {ticket['ticket_id']} ({ticket['channel']}) | {ticket['created_at']}{flag_str} ---")
        print(f"Customer : {cust_name} ({phone})")
        print(f"Message  : {ticket['message']}")
        if latest:
            print("Latest   : " + format_order_line(latest, as_of).lstrip(" -"))
        else:
            print("Latest   : No orders found")

        suggestion = build_suggested_reply(latest, cust_name, overdue=overdue)
        print(f"\nSuggested reply:\n  {suggestion}")

        if not interactive:
            continue

        choice = input("\nAction: [A]ccept & send, [E]dit & send, [S]kip, [Q]uit? ").strip().lower()
        if choice == "q":
            break
        if choice == "s" or choice not in {"a", "e"}:
            print("Skipped.")
            continue

        final_reply = suggestion
        if choice == "e":
            edited = read_edited_reply()
            if not edited:
                print("Empty edit; skipped.")
                continue
            final_reply = edited

        order_id = latest["order_id"] if latest else None
        record_sent_reply(conn, ticket["ticket_id"], order_id, phone, final_reply)
        print(f"Sent reply for {ticket['ticket_id']} (logged to {SENT_LOG.name}, ticket closed in DB).")


def interactive_menu(conn, as_of):
    """Run the interactive terminal menu."""
    while True:
        print("\n=== Daily Brew Support Tool (Order Finder) ===")
        print("1. Search by phone, order ID, or AWB")
        print("2. Review open tickets & send suggested replies")
        print("3. View flags (shipped >7 days & multi-open-ticket customers)")
        print("4. Reset / re-sync SQLite DB from CSVs")
        print("5. Exit")

        choice = input("Choose [1-5]: ").strip()
        if choice == "1":
            q = input("Enter phone number, order ID (e.g. DB10231), or AWB (e.g. DL883201): ")
            print_search_results(conn, q, as_of)
        elif choice == "2":
            review_open_tickets(conn, as_of, interactive=True)
        elif choice == "3":
            print_flags(conn, as_of)
        elif choice == "4":
            conn.close()
            conn = init_db(force_reset=True)
            print("SQLite DB re-synced from orders.csv and tickets.csv.")
        elif choice == "5":
            break
        else:
            print("Invalid choice. Please enter 1-5.")
    return conn


def main():
    parser = argparse.ArgumentParser(description="Daily Brew internal 'Where is my order?' support CLI.")
    parser.add_argument("--search", help="Look up orders by phone number, order ID, or AWB.")
    parser.add_argument("--tickets", action="store_true", help="Interactively review open tickets.")
    parser.add_argument("--list-tickets", action="store_true", help="Print open tickets and suggested replies without prompting.")
    parser.add_argument("--flags", action="store_true", help="Show overdue shipped orders and multi-open-ticket customers.")
    parser.add_argument("--as-of", help="Reference date (YYYY-MM-DD) for the >7 days shipped check.")
    parser.add_argument("--reset", action="store_true", help="Reload SQLite DB from CSV files.")
    args = parser.parse_args()

    as_of = parse_as_of(args.as_of)
    conn = init_db(force_reset=args.reset)
    try:
        ran_action = False
        if args.search:
            print_search_results(conn, args.search, as_of)
            ran_action = True
        if args.flags:
            print_flags(conn, as_of)
            ran_action = True
        if args.list_tickets:
            review_open_tickets(conn, as_of, interactive=False)
            ran_action = True
        if args.tickets:
            review_open_tickets(conn, as_of, interactive=True)
            ran_action = True
        if not ran_action and not args.reset:
            conn = interactive_menu(conn, as_of)
        elif args.reset and not ran_action:
            print("SQLite DB reset and synced from CSV files.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
