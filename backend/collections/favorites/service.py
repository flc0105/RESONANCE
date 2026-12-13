"""Business validation and transaction ownership."""
from backend.collections.favorites import repository as repo


class FavoritesService:
    def __init__(self,database):
        self.database = database

    def favorite(self, track_id, enabled):
        if not isinstance(enabled, bool): raise ValueError('favorite must be a boolean')
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if not repo.track_exists(c,track_id): raise KeyError('Track not found')
            if enabled: repo.insert_favorites(c,(track_id,))
            else: repo.remove_track(c,track_id)
        return {'id':track_id,'favorite':enabled}


    def favorite_album(self, album_id, enabled):
        if not isinstance(enabled, bool): raise ValueError('favorite must be a boolean')
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if not repo.album_exists(c,album_id): raise KeyError('Album not found')
            if enabled: repo.insert_album(c,album_id)
            else: repo.remove_album(c,album_id)
        return {'id':album_id,'favorite':enabled}
