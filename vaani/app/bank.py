"""Mock bank: SQLite over SYNTHETIC data. Replace seed() with the hackathon-provided dataset loader."""
import random, sqlite3, threading, datetime as dt

NAMES = ["Aarav Sharma","Priya Verma","Rohan Mehta","Sneha Iyer","Vikram Singh","Ananya Rao","Karan Patel","Neha Gupta","Rahul Nair","Pooja Joshi"]
_lock = threading.Lock()

class MockBank:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.fail_next = False  # demo switch: simulate API outage
        self.seed()

    def seed(self, n=10, seed=7):
        r = random.Random(seed); c = self.db
        c.executescript("""
        DROP TABLE IF EXISTS customers; DROP TABLE IF EXISTS cards; DROP TABLE IF EXISTS loans; DROP TABLE IF EXISTS txns;
        CREATE TABLE customers(id TEXT PRIMARY KEY, name TEXT, mobile TEXT, balance REAL, acct TEXT);
        CREATE TABLE cards(card_id TEXT PRIMARY KEY, cust TEXT, last4 TEXT, status TEXT, atm INT, ecom INT, pos INT);
        CREATE TABLE loans(cust TEXT, emi REAL, due TEXT, outstanding REAL);
        CREATE TABLE txns(cust TEXT, date TEXT, desc TEXT, amount REAL);""")
        today = dt.date(2026, 12, 12)
        for i in range(n):
            cid = f"C{i+1:03d}"
            c.execute("INSERT INTO customers VALUES(?,?,?,?,?)", (cid, NAMES[i % len(NAMES)], f"98{r.randint(10000000,99999999)}", round(r.uniform(5000, 250000), 2), f"XXXXXX{r.randint(1000,9999)}"))
            c.execute("INSERT INTO cards VALUES(?,?,?,?,?,?,?)", (f"K{i+1:03d}", cid, str(r.randint(1000, 9999)), "ACTIVE", 1, 1, 1))
            c.execute("INSERT INTO loans VALUES(?,?,?,?)", (cid, r.choice([4500, 7800, 12500, 21000]), (today + dt.timedelta(days=r.randint(3, 25))).isoformat(), round(r.uniform(50000, 900000), 2)))
            for d in range(6):
                c.execute("INSERT INTO txns VALUES(?,?,?,?)", (cid, (today - dt.timedelta(days=d * 2)).isoformat(), r.choice(["UPI payment", "ATM withdrawal", "Salary credit", "POS purchase", "Online shopping"]), round(r.uniform(-9000, 40000), 2)))
        c.commit()

    def _guard(self):
        if self.fail_next:
            self.fail_next = False
            raise ConnectionError("mock bank unavailable")

    def customers(self):
        return [dict(r) for r in self.db.execute("SELECT id,name FROM customers")]

    def customer(self, cid):
        r = self.db.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
        return dict(r) if r else None

    def balance(self, cid):
        self._guard(); return self.customer(cid)["balance"]

    def emi(self, cid):
        self._guard(); return dict(self.db.execute("SELECT emi,due,outstanding FROM loans WHERE cust=?", (cid,)).fetchone())

    def recent_txns(self, cid, n=3):
        self._guard(); return [dict(r) for r in self.db.execute("SELECT date,desc,amount FROM txns WHERE cust=? ORDER BY date DESC LIMIT ?", (cid, n))]

    def card(self, cid):
        return dict(self.db.execute("SELECT * FROM cards WHERE cust=?", (cid,)).fetchone())

    def block_card(self, cid):
        with _lock:
            self._guard()
            self.db.execute("UPDATE cards SET status='BLOCKED' WHERE cust=?", (cid,)); self.db.commit()
        return self.card(cid)["status"]  # read back = verified outcome

    def set_control(self, cid, channel, on):
        assert channel in ("atm", "ecom", "pos")
        with _lock:
            self._guard()
            self.db.execute(f"UPDATE cards SET {channel}=? WHERE cust=?", (1 if on else 0, cid)); self.db.commit()
        return bool(self.card(cid)[channel])
