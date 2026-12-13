"""Initialize collection storage in its original order and transaction."""
from backend.collections.favorites.schema import FAVORITES_SCHEMA
from backend.collections.listening.schema import LISTENING_SCHEMA, upgrade


def initialize(database):
    with database.connect() as c:
        c.executescript(FAVORITES_SCHEMA + LISTENING_SCHEMA)
        upgrade(c)
