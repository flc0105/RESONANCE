"""Listening HTTP endpoints."""
from flask import Blueprint, jsonify
from backend.api.http import body


def create_blueprint(lib):
    bp = Blueprint('listening', __name__)

    @bp.post('/api/play-events')
    def play_event():
        v=body(); return jsonify(lib.collections.record(v.get('track_id'),v.get('session_id'),v.get('segments')))

    return bp
