"""Authentication database schema."""
def initialize(c):
    c.execute('''CREATE TABLE IF NOT EXISTS administrator(
                id INTEGER PRIMARY KEY CHECK(id=1), password_hash TEXT NOT NULL,
                revision TEXT NOT NULL, must_change INTEGER NOT NULL CHECK(must_change IN(0,1)))''')
