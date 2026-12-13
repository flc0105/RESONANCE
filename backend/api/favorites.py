"""Favorites HTTP endpoints."""
from flask import Blueprint, jsonify
from backend.api.http import body


def create_blueprint(service):
    bp = Blueprint('favorites', __name__)

    @bp.put('/api/albums/<album_id>/favorite')
    def album_favorite(album_id): return jsonify(service.favorite_album(album_id,body().get('favorite')))

    @bp.put('/api/favorites/<id>')
    def favorite(id): return jsonify(service.favorite(id,body().get('favorite')))

    return bp
