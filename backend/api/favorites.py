"""Favorites HTTP endpoints."""
from flask import Blueprint, jsonify
from backend.api.http import body


def create_blueprint(lib):
    bp = Blueprint('favorites', __name__)

    @bp.put('/api/albums/<album_id>/favorite')
    def album_favorite(album_id): return jsonify(lib.collections.favorite_album(album_id,body().get('favorite')))

    @bp.put('/api/favorites/<id>')
    def favorite(id): return jsonify(lib.collections.favorite(id,body().get('favorite')))

    return bp
