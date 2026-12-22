"""Sample order data."""

import time

from .audit_repository import insert_audit
from .credit_repository import insert_from_order_price
from .database import connection
from .schema import SCHEMA

SEED = [
    (101, "linh", "O'Brien tote", 320000, "paid"),
    (102, "minh", "Indigo scarf", 180000, "paid"),
    (103, "linh", "Canvas case", 95000, "pending"),
    (104, "minh", "Travel backpack", 690000, "pending"),
    (105, "linh", "Linen shirt", 350000, "pending"),
    (106, "minh", "Leather wallet", 425000, "credited"),
    (107, "linh", "Running shoes", 1250000, "credited"),
    (108, "minh", "Cotton T-shirt", 165000, "credited"),
    (109, "linh", "Silk scarf", 280000, "paid"),
    (110, "minh", "Insulated water bottle", 245000, "pending"),
    (111, "linh", "Silver bracelet", 540000, "paid"),
    (112, "minh", "Laptop sleeve", 215000, "paid"),
    (113, "nhi", "Denim jacket", 590000, "paid"),
    (114, "nhi", "Ceramic mug", 135000, "credited"),
    (115, "nhi", "Crossbody bag", 445000, "paid"),
    (116, "nhi", "Yoga mat", 310000, "pending"),
    (117, "nhi", "Wireless earbuds", 890000, "paid"),
    (118, "nhi", "Bucket hat", 155000, "credited"),
    (119, "yen", "Cotton cardigan", 395000, "pending"),
    (120, "yen", "Desk lamp", 475000, "pending"),
    (121, "yen", "Sunglasses", 265000, "paid"),
    (122, "yen", "Canvas sneakers", 720000, "pending"),
    (123, "yen", "Travel umbrella", 185000, "paid"),
    (124, "yen", "Linen trousers", 420000, "credited"),
]

# Start experiments with no credits.
CORE_ORDERS = [row for row in SEED if row[0] in (101, 102, 103)]

RETURN_REASONS = {
    103: "The zip gets stuck halfway.",
    104: "One of the shoulder straps arrived torn.",
    105: "Two buttons were missing from the shirt.",
    106: "The stitching came loose around the card slot.",
    107: "I ordered size 38 but received size 36.",
    108: "I ordered a white T-shirt but received a grey one.",
    110: "The lid leaks even when fully closed.",
    114: "The handle was cracked when I opened the box.",
    116: "The mat has a tear along the edge.",
    118: "The hat is smaller than the size on the label.",
    119: "The sleeve has a hole near the cuff.",
    120: "The lamp flickers on the lowest brightness setting.",
    122: "The sole is peeling off the left shoe.",
    124: "The trousers are shorter than the advertised length.",
}


def initialise(path, *, orders=SEED) -> None:
    """Create the database and seed orders."""
    with connection(path) as db:
        db.executescript(SCHEMA)
    with connection(path, write=True) as db:
        for oid, owner, product, paid, state in orders:
            reason = "" if state == "paid" else RETURN_REASONS[oid]
            db.execute(
                "INSERT INTO orders(id,owner,product,paid,state,reason) VALUES(?,?,?,?,?,?)",
                (oid, owner, product, paid, state, reason),
            )
            if state == "credited":
                insert_from_order_price(db, oid)
                insert_audit(db, int(time.time()), "reviewer", "approve", 201, oid)
