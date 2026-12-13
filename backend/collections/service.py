"""Cross-collection read model."""
from backend.collections.favorites import repository as favorites
from backend.collections.listening import repository as listening


class Collections:
    def __init__(self,database):
        self.database = database

    def state(self):
        with self.database.connect() as c:
            return {'favorites':favorites.track_ids(c),'album_favorites':favorites.album_ids(c),'counts':listening.counts(c)}
