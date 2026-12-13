"""Playlists HTTP endpoints."""
from flask import Blueprint, jsonify
from backend.api.http import body


def create_blueprint(lib):
    bp = Blueprint('playlists', __name__)

    @bp.get('/api/playlists')
    def playlists(): return jsonify(lib.playlists.list())

    @bp.post('/api/playlists')
    def create_playlist(): return jsonify(lib.playlists.create_playlist(body().get('name',''))),201

    @bp.get('/api/playlists/<int:id>')
    def playlist(id): return jsonify(lib.playlists.get(id))

    @bp.patch('/api/playlists/<int:id>')
    def rename(id): lib.playlists.rename_playlist(id,body().get('name','')); return jsonify(lib.playlists.get(id))

    @bp.delete('/api/playlists/<int:id>')
    def delete(id): lib.playlists.delete_playlist(id); return jsonify(ok=True)

    @bp.post('/api/playlists/<int:id>/items')
    def add(id): lib.playlists.add_items(id,body().get('track_ids')); return jsonify(lib.playlists.get(id))

    @bp.delete('/api/playlists/<int:id>/items')
    def remove_items(id): lib.playlists.remove_items(id,body().get('item_ids')); return jsonify(lib.playlists.get(id))

    @bp.delete('/api/playlists/<int:id>/items/<int:item>')
    def remove(id,item): lib.playlists.remove_item(id,item); return jsonify(lib.playlists.get(id))

    @bp.put('/api/playlists/<int:id>/order')
    def reorder(id): lib.playlists.reorder(id,body().get('item_ids')); return jsonify(lib.playlists.get(id))

    return bp
