"""SQLite connection and transaction policy shared by the library domains."""
import sqlite3
from contextlib import contextmanager


class SQLiteDatabase:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connect(self):
        c = sqlite3.connect(self.path, timeout=30); c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA busy_timeout=30000')
        c.execute('PRAGMA recursive_triggers=ON')
        try:
            with c: yield c
        finally: c.close()
