"""Tracks HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import body, paging


def create_blueprint(lib):
    bp = Blueprint('tracks', __name__)

    @bp.get('/api/tracks')
    def tracks():
        return jsonify(lib.queries.tracks(q=request.args.get('q',''),album=request.args.get('album',''),artist_id=request.args.get('artist_id',''),composer_id=request.args.get('composer_id',''),source=request.args.get('source',''),root=request.args.get('root',''),folder=request.args.get('folder'),favorite=request.args.get('favorite')=='1',sort=request.args.get('sort',''),**paging(1000)))

    @bp.post('/api/tracks/random')
    def random_tracks():
        p=body()
        return jsonify(lib.queries.random_tracks(p.get('selection',{}),p.get('exclude',[]),p.get('recent',[]),p.get('limit',100)))

    @bp.get('/api/tracks/unavailable')
    def unavailable_tracks(): return jsonify(lib.maintenance.unavailable_tracks(request.args.get('q',''),personal=request.args.get('personal','all'),**paging(100)))

    @bp.post('/api/tracks/unavailable/remove/preview')
    def removal_preview(): return jsonify(lib.maintenance.removal_preview(body().get('ids')))

    @bp.post('/api/tracks/unavailable/remove')
    def remove_unavailable():
        v=body(); return jsonify(lib.maintenance.remove_unavailable(v.get('ids'),v.get('safe_only'),v.get('personal'),v.get('signature')))

    @bp.get('/api/tracks/<id>/merge')
    def merge_preview(id): return jsonify(lib.maintenance.merge_preview(id,request.args.get('target')))

    @bp.post('/api/tracks/<id>/merge')
    def merge_tracks(id):
        v=body(); return jsonify(lib.maintenance.merge_tracks(id,v.get('target'),v.get('offsets'),v.get('offset_choice'),v.get('metadata_choice'),v.get('metadata_preview'),v.get('signature'),v.get('album_choice'),v.get('album_metadata_choice')))

    @bp.get('/api/tracks/<id>')
    def track(id): return jsonify(lib.queries.track(id,True))

    @bp.get('/api/tracks/<id>/related')
    def related_tracks(id): return jsonify(lib.queries.related_tracks(id))

    return bp
