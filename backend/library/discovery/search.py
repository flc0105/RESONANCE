"""Read-only global metadata search over the existing library and artist memberships."""
from backend.library.artists import repository as artist_repo
from backend.library.discovery import search_repository as repo


class GlobalSearch:
    def __init__(self, artists, albums, tracks, artist_artwork, connection, keyword, normalize):
        self.albums_service = albums
        self.tracks_service = tracks
        self.artist_artwork = artist_artwork
        self.c = connection
        artists.register_search(connection, keyword, normalize)

    def page(self, kind, limit, offset):
        return getattr(self, kind)(limit, offset)

    def artists(self, limit, offset):
        total, ids = repo.artists(self.c, limit, offset)
        rows = artist_repo.facets(self.c, 'all', identities=ids)
        by_id = {row['id']:row for row in rows}
        return {'total':total, 'items':self.artist_artwork.decorate([by_id[i] for i in ids])}

    def albums(self, limit, offset):
        total, ids = repo.albums(self.c, limit, offset)
        if not ids: return {'total':total,'items':[]}
        rows = self.albums_service.album_page(self.c, 'available=1 AND album_id IN ('+','.join('?' for _ in ids)+')', ids)['items']
        by_id = {row['id']:row for row in rows}
        return {'total':total,'items':[by_id[i] for i in ids]}

    def tracks(self, limit, offset):
        total, rows = repo.tracks(self.c, limit, offset)
        return {'total':total,'items':self.tracks_service.public_tracks(self.c,rows)}
