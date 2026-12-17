"""Flask application composition root."""
import os
import atexit
from pathlib import Path
from flask import Flask
from backend.library.service import Library
from backend.media.streaming import Streaming
from backend.security.auth import AuthStore
from backend.api.auth import create_blueprint as auth_blueprint
from backend.api.settings import create_blueprint as settings_blueprint
from backend.api.library import create_blueprint as library_blueprint
from backend.api.home import create_blueprint as home_blueprint
from backend.api.events import create_blueprint as events_blueprint
from backend.api.search import create_blueprint as search_blueprint
from backend.api.genres import create_blueprint as genres_blueprint
from backend.api.browse import create_blueprint as browse_blueprint
from backend.api.albums import create_blueprint as albums_blueprint
from backend.api.tracks import create_blueprint as tracks_blueprint
from backend.api.folders import create_blueprint as folders_blueprint
from backend.api.artists import create_blueprint as artists_blueprint
from backend.api.metadata import create_blueprint as metadata_blueprint
from backend.api.streaming import create_blueprint as streaming_blueprint
from backend.api.waveform import create_blueprint as waveform_blueprint
from backend.api.artwork import create_blueprint as artwork_blueprint
from backend.api.lyrics import create_blueprint as lyrics_blueprint
from backend.api.favorites import create_blueprint as favorites_blueprint
from backend.api.listening import create_blueprint as listening_blueprint
from backend.api.collections import create_blueprint as collections_blueprint
from backend.api.playlists import create_blueprint as playlists_blueprint
from backend.api.extensions import create_blueprint as extensions_blueprint
from backend.api.web import create_blueprint as web_blueprint
from backend.api.http import install_http_handlers
from backend.playback.service import NativePlayback
from backend.api.playback import create_blueprint as playback_blueprint
from backend.web.offline_shell import install_offline_shell

BASE=Path(__file__).resolve().parents[1]

def create_app(test_config=None):
    app=Flask(__name__,static_folder=None)
    token=os.environ.get('ADMIN_TOKEN','')
    secret=os.environ.get('SESSION_SECRET','')
    app.config.update(ADMIN_TOKEN=token, SECRET_KEY=secret, DATA_DIR=os.environ.get('DATA_DIR',str(BASE/'data')), CONFIG_FILE=os.environ.get('CONFIG_FILE',str(Path(os.environ.get('DATA_DIR',str(BASE/'data')))/'config.json')), DIST=str(BASE/'frontend/dist'), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict', SESSION_COOKIE_SECURE=os.environ.get('COOKIE_SECURE','1')!='0', PERMANENT_SESSION_LIFETIME=86400*30, MAX_CONTENT_LENGTH=1024*1024)
    if test_config: app.config.update(test_config)
    if len(app.config['ADMIN_TOKEN'])<24 or len(app.config['SECRET_KEY'] or '')<32: raise RuntimeError('Set ADMIN_TOKEN (24+ characters) and SESSION_SECRET (32+ characters)')
    lib=Library(app.config['DATA_DIR'],app.config['CONFIG_FILE']); app.extensions['library']=lib
    streams=Streaming(lib.data, lib.tracks, lib.settings); app.extensions['streaming']=streams
    waveforms=lib.waveforms
    credentials=AuthStore(lib.data); app.extensions['auth_store']=credentials
    install_http_handlers(app)
    auth, bearer = auth_blueprint(credentials)
    app.register_blueprint(auth)
    app.register_blueprint(library_blueprint(lib.discovery, lib.scanner, lib.library_maintenance))
    app.register_blueprint(home_blueprint(lib.home))
    app.register_blueprint(events_blueprint(lib.events, credentials, bearer))
    app.register_blueprint(search_blueprint(lib.discovery))
    app.register_blueprint(genres_blueprint(lib.discovery))
    app.register_blueprint(browse_blueprint(lib.discovery))
    app.register_blueprint(albums_blueprint(lib.albums))
    app.register_blueprint(tracks_blueprint(lib.tracks, lib.maintenance))
    app.register_blueprint(folders_blueprint(lib))
    app.register_blueprint(artists_blueprint(lib.tracks, lib.artist_artwork, lib.artist_queries, lib.scanner, lib.settings, lib.artists))
    app.register_blueprint(metadata_blueprint(lib))
    app.register_blueprint(streaming_blueprint(lib.tracks, lib.settings, streams))
    app.register_blueprint(waveform_blueprint(waveforms))
    app.register_blueprint(artwork_blueprint(lib.artist_artwork, lib.art))
    app.register_blueprint(lyrics_blueprint(lib))
    app.register_blueprint(favorites_blueprint(lib.favorites))
    app.register_blueprint(listening_blueprint(lib.listening))
    app.register_blueprint(collections_blueprint(lib))
    app.register_blueprint(playlists_blueprint(lib.playlists))
    app.register_blueprint(extensions_blueprint(lib))
    native=NativePlayback(lib.data, lib.tracks, lib.settings, lib.events, lib.listening); app.extensions['native_playback']=native
    atexit.register(native.close)
    lib.settings.on_libraries_changed = native.retain_enabled_libraries
    app.register_blueprint(settings_blueprint(lib.settings, lib.scanner))
    app.register_blueprint(playback_blueprint(native))
    app.register_blueprint(web_blueprint())
    install_offline_shell(app)
    return app
