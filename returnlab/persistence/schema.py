"""Order tables and constraints."""

SCHEMA = """
CREATE TABLE orders (
    id INTEGER PRIMARY KEY, owner TEXT NOT NULL, product TEXT NOT NULL,
    paid INTEGER NOT NULL CHECK(typeof(paid)='integer' AND paid>0),
    state TEXT NOT NULL CHECK(state IN ('paid','pending','credited')),
    reason TEXT NOT NULL DEFAULT '' CHECK(length(reason)<=240),
    UNIQUE(id,paid)
);
CREATE TABLE credits (
    order_id INTEGER PRIMARY KEY,
    amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
    FOREIGN KEY(order_id,amount) REFERENCES orders(id,paid)
);
CREATE TABLE audit (
    event_id INTEGER PRIMARY KEY, at_s INTEGER NOT NULL,
    actor TEXT NOT NULL, action TEXT NOT NULL,
    result INTEGER NOT NULL CHECK(result BETWEEN 100 AND 599),
    order_id INTEGER
);
CREATE TRIGGER credit_state BEFORE INSERT ON credits
WHEN NOT EXISTS(SELECT 1 FROM orders
                WHERE id=NEW.order_id AND state='credited')
BEGIN SELECT RAISE(ABORT,'invalid transition'); END;
CREATE TRIGGER order_monotonic BEFORE UPDATE ON orders
WHEN OLD.owner != NEW.owner OR OLD.paid != NEW.paid
     OR (OLD.state='credited' AND NEW.state!='credited')
     OR (OLD.state='pending' AND NEW.state='paid')
BEGIN SELECT RAISE(ABORT,'invalid state regression'); END;
"""
