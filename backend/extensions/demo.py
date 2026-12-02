"""Read-only example of an extension using the library service."""
from flask import Blueprint, jsonify


def blueprint(library):
    bp = Blueprint('extension_demo', __name__)

    @bp.get('/tracks/<track_id>')
    def track(track_id):
        return jsonify(library.track(track_id))

    return bp
