"""Metadata HTTP endpoints."""
from flask import Blueprint, jsonify
from backend.api.http import body
from backend.metadata.album import save_meta
from backend.metadata.track import album_tracks


def create_blueprint(lib):
    bp = Blueprint('metadata', __name__)

    @bp.put('/api/albums/<album_id>/meta')
    def album_metadata(album_id):
        v=body()
        if set(v) - {'meta','sources','track_changes','clear_tracks'}:
            raise ValueError('无效元数据保存参数')
        return jsonify(save_meta(lib,album_id,v.get('meta'),v.get('sources'),v.get('track_changes'),clear_tracks=v.get('clear_tracks',False)))

    @bp.get('/api/albums/<album_id>/track-meta')
    def album_track_metadata(album_id): return jsonify(album_tracks(lib,album_id))

    return bp
