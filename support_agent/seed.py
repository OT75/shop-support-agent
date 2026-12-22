from datetime import date, timedelta

from support_agent.db import get_connection
import sys
SCHEMA = """
DROP TABLE IF EXISTS order_items, orders, customers;

CREATE TABLE customers (
    id      INTEGER PRIMARY KEY,
    name    TEXT NOT NULL,
    email   TEXT NOT NULL UNIQUE,
    address TEXT NOT NULL
);

CREATE TABLE orders (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    status      TEXT NOT NULL
                CHECK (status IN ('placed', 'shipped', 'delivered', 'cancelled')),
    order_date  DATE NOT NULL,
    address     TEXT NOT NULL           -- shipping address snapshot
);

CREATE TABLE order_items (
    id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(id),
    product     TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    quantity    INTEGER NOT NULL CHECK (quantity > 0),
    returned    BOOLEAN NOT NULL DEFAULT FALSE
);
"""

CUSTOMERS = [
    # (id, name, email, address)
    (1, "Lena Fischer",  "lena.fischer@example.com",  "Hauptstraße 12, 03046 Cottbus"),
    (2, "Jonas Weber",   "jonas.weber@example.com",   "Berliner Straße 5, 10115 Berlin"),
    (3, "Sara Klein",    "sara.klein@example.com",    "Lindenallee 8, 01067 Dresden"),
    (4, "Mehmet Yilmaz", "mehmet.yilmaz@example.com", "Goethestraße 21, 04109 Leipzig"),
    (5, "Anna Schmidt",  "anna.schmidt@example.com",  "Bahnhofstraße 3, 14467 Potsdam"),
    (6, "Lukas Braun",   "lukas.braun@example.com",   "Marktplatz 7, 06108 Halle"),
    (7, "Mia Hoffmann",  "mia.hoffmann@example.com",  "Schillerstraße 15, 80331 München"),
    (8, "David Nowak",   "david.nowak@example.com",   "Rosenweg 4, 50667 Köln"),
    (9, "Fatima Haddad", "fatima.haddad@example.com", "Am Park 9, 20095 Hamburg"),
    (10, "Tom Becker",   "tom.becker@example.com",    "Kirchgasse 2, 60311 Frankfurt am Main"),
]

ORDERS = [
    # (order_id, customer_id, status, days_ago, [(product, price_cents, quantity, returned)])
    (1001, 1, "delivered", 10, [("Wireless Mouse", 2499, 1, False)]),
    (1002, 1, "placed",     1, [("USB-C Cable", 999, 2, False)]),
    (1003, 2, "shipped",    3, [("Mechanical Keyboard", 8900, 1, False)]),           # EDGE: cancel refused
    (1004, 3, "delivered", 45, [("Desk Lamp", 3990, 1, False)]),                     # EDGE: return refused (45 days)
    (1005, 4, "delivered", 12, [("Noise-Cancelling Headphones", 17900, 1, False)]),  # EDGE: refund > €100
    (1006, 5, "placed",     2, [("Yoga Mat", 2990, 1, False)]),                      # EDGE: two placed orders...
    (1007, 5, "placed",     1, [("Water Bottle", 1450, 1, False)]),                  # ...agent must ask which
    (1008, 6, "delivered",  8, [("T-Shirt", 1999, 2, False),                         # EDGE: multi-item,
                                ("Jeans", 5990, 1, False),                           # return one line only
                                ("Socks", 799, 3, False)]),
    (1009, 7, "cancelled", 20, [("Backpack", 4900, 1, False)]),                      # already cancelled
    (1010, 8, "delivered", 15, [("Coffee Grinder", 6400, 1, True)]),                 # already returned
    (1011, 9, "placed",     0, [("Phone Case", 1500, 1, False)]),                    # address change OK
    (1012, 9, "delivered", 30, [("Notebook Set", 1250, 1, False)]),                  # boundary: day 30 allowed
    (1013, 10, "delivered", 31, [("Running Shoes", 9995, 1, False)]),                # boundary: day 31 refused
    (1014, 2, "delivered", 25, [("Monitor Stand", 3499, 1, False)]),
    (1015, 3, "placed",     1, [("Desk Organizer", 2200, 1, False)]),
    (1016, 4, "shipped",    2, [("Laptop Sleeve", 2750, 1, False)]),                 # address change refused
    (1017, 6, "delivered", 60, [("Winter Jacket", 12900, 1, False)]),
    (1018, 7, "delivered",  5, [("Bluetooth Speaker", 4500, 1, False)]),
    (1019, 8, "placed",     1, [("Plant Pot", 1800, 2, False)]),
    (1020, 10, "placed",    0, [("Smartwatch", 19900, 1, False)]),                   # cancel refund > €100
    (1021, 1, "shipped",    4, [("HDMI Cable", 1299, 1, False)]),
    (1022, 3, "delivered", 18, [("Ceramic Mug", 1100, 4, False)]),
    (1023, 5, "delivered", 40, [("Sunglasses", 7500, 1, False)]),
    (1024, 9, "delivered",  7, [("Tablet", 34900, 1, False),                         # mixed: one return needs
                                ("Tablet Case", 2900, 1, False)]),                   # approval, one doesn't
    (1025, 10, "shipped",   1, [("Gaming Chair", 24900, 1, False)]),
]


def insert_data(cur) -> None:
    cur.executemany(
        "INSERT INTO customers (id, name, email, address) VALUES (%s, %s, %s, %s)",
        CUSTOMERS,
    )
    addresses = {c[0]: c[3] for c in CUSTOMERS}
    today = date.today()

    for order_id, customer_id, status, days_ago, items in ORDERS:
        cur.execute(
            "INSERT INTO orders (id, customer_id, status, order_date, address) "
            "VALUES (%s, %s, %s, %s, %s)",
            (order_id, customer_id, status, today - timedelta(days=days_ago),
             addresses[customer_id]),
        )
        cur.executemany(
            "INSERT INTO order_items (order_id, product, price_cents, quantity, returned) "
            "VALUES (%s, %s, %s, %s, %s)",
            [(order_id, *item) for item in items],
        )


def seed() -> None:
    with get_connection() as conn:
        conn.execute(SCHEMA)
        with conn.cursor() as cur:
            insert_data(cur)


def is_seeded() -> bool:
    with get_connection() as conn:
        row = conn.execute("SELECT to_regclass('public.orders') AS t").fetchone()
    return row["t"] is not None


if __name__ == "__main__":
    if "--if-empty" in sys.argv and is_seeded():
        print("Database already seeded")
    else:
        seed()
        print("Seeded database")