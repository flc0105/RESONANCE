"""Playlists HTTP endpoints."""
from flask import Blueprint, jsonify
from backend.api.http import body


def create_blueprint(playlists_service):
    bp = Blueprint('playlists', __name__)

    @bp.get('/api/playlists')
    def playlists(): return jsonify(playlists_service.list())

    @bp.post('/api/playlists')
    def create_playlist(): return jsonify(playlists_service.create_playlist(body().get('name',''))),201

    @bp.get('/api/playlists/<int:id>')
    def playlist(id): return jsonify(playlists_service.get(id))

    @bp.patch('/api/playlists/<int:id>')
    def rename(id): playlists_service.rename_playlist(id,body().get('name','')); return jsonify(playlists_service.get(id))

    @bp.delete('/api/playlists/<int:id>')
    def delete(id): playlists_service.delete_playlist(id); return jsonify(ok=True)

    @bp.post('/api/playlists/<int:id>/items')
    def add(id): playlists_service.add_items(id,body().get('track_ids')); return jsonify(playlists_service.get(id))

    @bp.delete('/api/playlists/<int:id>/items')
    def remove_items(id): playlists_service.remove_items(id,body().get('item_ids')); return jsonify(playlists_service.get(id))

    @bp.delete('/api/playlists/<int:id>/items/<int:item>')
    def remove(id,item): playlists_service.remove_item(id,item); return jsonify(playlists_service.get(id))

    @bp.put('/api/playlists/<int:id>/order')
    def reorder(id): playlists_service.reorder(id,body().get('item_ids')); return jsonify(playlists_service.get(id))

    return bp
