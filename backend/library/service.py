"""Library composition root and shared operation coordination."""
import threading
from pathlib import Path
from backend.core.database import SQLiteDatabase
from backend.core.events import EventBus
from backend.library.config import LibrarySettings
from backend.library.indexing import TrackIndexer
from backend.library.scanner import LibraryScanner
from backend.library.queries import LibraryQueries
from backend.library.maintenance import TrackMaintenance
from backend.library.folders import FolderBrowser
from backend.collections.playlists.service import PlaylistService
from backend.collections.service import Collections
from backend.media.artist_artwork import ArtistArtwork
from backend.library.indexes.artists import ArtistIndex, ArtistRules
from backend.library.indexes import genres as genre_index, composers as composer_index
from backend.library.schema import initialize


class Library:
    def __init__(self, data, config):
        self.data = Path(data).resolve(); self.data.mkdir(parents=True, exist_ok=True)
        self.art = self.data / 'artwork'; self.art.mkdir(exist_ok=True)
        self.lock = threading.Lock()
        self.events = EventBus()
        self.database = SQLiteDatabase(self.data / 'library.sqlite3')
        self.settings = LibrarySettings(self, config)
        self.scanner = LibraryScanner(self)
        initialize(self.database)
        with self.database.connect() as c:
            genre_index.initialize(c)
        self.collections = Collections(self)
        self.artists = ArtistIndex(self, ArtistRules(self.settings.config()['artist_rules']))
        with self.database.connect() as c:
            composer_index.initialize(c)
        self.artist_artwork = ArtistArtwork(self)
        self.indexer = TrackIndexer(self)
        self.queries = LibraryQueries(self)
        self.maintenance = TrackMaintenance(self)
        self.folders = FolderBrowser(self)
        self.playlists = PlaylistService(self.database, self.queries)
