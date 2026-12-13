"""Artwork HTTP endpoints."""
from flask import Blueprint, abort, send_file
from backend.media.artist_artwork import PREFIX as ARTIST_ARTWORK_PREFIX


def create_blueprint(artist_artwork_service, art_dir):
    bp = Blueprint('artwork', __name__)

    @bp.get('/api/artwork/<key>')
    def artwork(key):
        if key.startswith(ARTIST_ARTWORK_PREFIX):
            p=artist_artwork_service.preview_path(key)
        else:
            if len(key)!=64 or any(x not in '0123456789abcdef' for x in key): abort(404)
            p=art_dir/(key+'.jpg')
        if not p.is_file(): abort(404)
        resp=send_file(p,mimetype='image/jpeg',conditional=True,max_age=86400); resp.headers['Cache-Control']='private, no-cache' if key.startswith(ARTIST_ARTWORK_PREFIX) else 'private, max-age=86400'; return resp

    return bp
