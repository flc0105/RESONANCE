"""Flask application composition root."""
import os
from pathlib import Path
from flask import Flask
from backend.library.service import Library
from backend.media.streaming import Streaming
from backend.media.waveform import Waveforms
from backend.security.auth import AuthStore
from backend.security.api import create_blueprint as auth_blueprint
from backend.library.api import create_blueprint as library_blueprint
from backend.library.artists_api import create_blueprint as artists_blueprint
from backend.metadata.api import create_blueprint as metadata_blueprint
from backend.media.api import create_blueprint as media_blueprint
from backend.collections.api import create_blueprint as collections_blueprint
from backend.extensions.api import create_blueprint as extensions_blueprint
from backend.web.api import create_blueprint as web_blueprint
from backend.web.http import install_http_handlers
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
    streams=Streaming(lib); app.extensions['streaming']=streams
    waveforms=Waveforms(lib)
    credentials=AuthStore(lib.data); app.extensions['auth_store']=credentials
    install_http_handlers(app)
    auth, bearer = auth_blueprint(credentials)
    app.register_blueprint(auth)
    app.register_blueprint(library_blueprint(lib, credentials, bearer))
    app.register_blueprint(artists_blueprint(lib))
    app.register_blueprint(metadata_blueprint(lib))
    app.register_blueprint(media_blueprint(lib, streams, waveforms))
    app.register_blueprint(collections_blueprint(lib))
    app.register_blueprint(extensions_blueprint(lib))
    app.register_blueprint(web_blueprint())
    install_offline_shell(app)
    return app
