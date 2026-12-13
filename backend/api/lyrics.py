"""Lyrics HTTP endpoints."""
from flask import Blueprint, jsonify
from backend.api.http import body
from backend.media.lyrics import resolve, save_lyric_offset


def create_blueprint(lib):
    bp = Blueprint('lyrics', __name__)

    @bp.get('/api/lyrics/<id>')
    def lyrics(id): return jsonify(resolve(lib,id))

    @bp.put('/api/lyrics/<id>/offset')
    def lyrics_offset(id): return jsonify(save_lyric_offset(lib,id,body().get('offset_ms')))

    return bp
