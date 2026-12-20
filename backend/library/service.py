"""Library composition root and shared operation coordination."""
import threading
from pathlib import Path
from backend.core.database import SQLiteDatabase
from backend.core.events import EventBus
from backend.library.config import LibrarySettings, read_config
from backend.library.tracks.indexing import TrackIndexer
from backend.library.scanner import LibraryScanner
from backend.library.tracks.service import TrackService
from backend.library.albums.service import AlbumService
from backend.library.artists.service import ArtistService
from backend.library.discovery.service import LibraryDiscovery
from backend.library.discovery.browse_repository import selection as browse_selection
from backend.library.home.service import Home
from backend.library.tracks.maintenance import TrackMaintenance
from backend.library.folders import FolderBrowser
from backend.collections.playlists.service import PlaylistService
from backend.collections.service import Collections
from backend.collections.schema import initialize as initialize_collections
from backend.collections.favorites.service import FavoritesService
from backend.collections.listening.service import ListeningService
from backend.media.artist_artwork import ArtistArtwork
from backend.media.waveform import Waveforms
from backend.library.maintenance import LibraryMaintenance
from backend.library.artists.index import ArtistIndex
from backend.library.artists.rules import ArtistRules
from backend.library.indexes.genres import schema as genre_schema
from backend.library.indexes.composers import schema as composer_schema
from backend.library.schema import initialize, MIGRATION_PENDING


class Library:
    def __init__(self, data, config):
        self.data = Path(data).resolve()
        if (self.data / MIGRATION_PENDING).exists():
            raise RuntimeError('Library migration incomplete; rerun the one-time migration before starting')
        config_rules = read_config(Path(config).resolve())['artist_rules']
        self.data.mkdir(parents=True, exist_ok=True)
        self.art = self.data / 'artwork'; self.art.mkdir(exist_ok=True)
        self.lock = threading.Lock()
        self.events = EventBus()
        self.database = SQLiteDatabase(self.data / 'library.sqlite3')
        initialize(self.database)
        with self.database.connect() as c:
            genre_schema.initialize(c)
        initialize_collections(self.database)
        self.collections = Collections(self.database)
        self.favorites = FavoritesService(self.database)
        self.listening = ListeningService(self.database)
        self.artists = ArtistIndex(self.database, ArtistRules(config_rules))
        with self.database.connect() as c:
            composer_schema.initialize(c)
        self.settings = LibrarySettings(self.data, config, self.database, self.artists, self.lock, self.events)
        self.artist_artwork = ArtistArtwork(self.database, self.artists, self.data)
        self.indexer = TrackIndexer(self.art, self.artists, self.settings)
        self.scanner = LibraryScanner(self.database, self.settings, self.indexer, self.lock, self.events)
        self.albums = AlbumService(self.database,self.artists)
        self.tracks = TrackService(self.database,self.artists,self.settings,self.albums,browse_selection)
        self.artist_queries = ArtistService(self.database,self.artists,self.artist_artwork,self.albums,self.tracks)
        self.home = Home(self.database,self.albums,self.tracks,self.artist_artwork,self.artists)
        self.discovery = LibraryDiscovery(self.database,self.settings,self.artists,self.albums,self.tracks,self.artist_artwork)
        self.maintenance = TrackMaintenance(self.database, self.settings, self.tracks, self.artists, self.lock, self.events)
        self.waveforms = Waveforms(self.data,self.tracks,self.settings)
        self.library_maintenance = LibraryMaintenance(self.database,self.artists,self.artist_artwork,self.art,self.waveforms,self.lock,self.events,self.maintenance)
        self.folders = FolderBrowser(self.database, self.settings, self.tracks)
        self.playlists = PlaylistService(self.database, self.tracks)
