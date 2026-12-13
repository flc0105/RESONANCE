"""Web HTTP endpoints."""
from pathlib import Path
from flask import Blueprint, abort, send_file, current_app


def create_blueprint():
    bp = Blueprint('web', __name__)

    @bp.get('/')
    @bp.get('/<path:path>')
    def frontend(path=''):
        if path == 'api' or path.startswith('api/'): abort(404)
        dist=Path(current_app.config['DIST']).resolve(); p=(dist/path).resolve()
        if not p.is_relative_to(dist): abort(404)
        if path and p.is_file(): return send_file(p,conditional=True)
        # Do not return HTML for missing JS/CSS/images from an older build.
        if path.startswith('assets/') or Path(path).suffix: abort(404)
        if not (dist/'index.html').exists(): return 'Frontend not built. Run ./setup.sh',503
        return send_file(dist/'index.html',max_age=0)

    return bp
