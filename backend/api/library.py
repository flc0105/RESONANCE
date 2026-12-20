"""Library HTTP endpoints."""
from flask import Blueprint, request, jsonify, abort
from backend.api.http import body, paging


def create_blueprint(discovery_service, scanner_service, maintenance):
    bp = Blueprint('library', __name__)

    @bp.get('/api/stats')
    def stats(): return jsonify(discovery_service.stats())

    @bp.get('/api/scan')
    def scan_status(): return jsonify(scanner_service.scan_status())

    @bp.post('/api/scan')
    def scan():
        if not scanner_service.start_scan(**body()): abort(409,description='Scan already running')
        return jsonify(scanner_service.scan_status()),202

    @bp.get('/api/sources')
    def sources(): return jsonify(discovery_service.sources())

    @bp.get('/api/library/maintenance/people')
    def maintenance_people():
        return jsonify(maintenance.people(request.args.get('q',''),request.args.get('filter','all'),**paging(100)))

    @bp.get('/api/library/maintenance/albums')
    def maintenance_albums():
        return jsonify(maintenance.albums(request.args.get('q',''),request.args.get('personal','all'),**paging(100)))

    @bp.get('/api/library/maintenance/albums/search')
    def maintenance_album_search():
        return jsonify(maintenance.album_search_targets(request.args.get('q',''),**paging(50)))

    @bp.get('/api/library/maintenance/albums/<album_id>/tracks')
    def maintenance_album_tracks(album_id):
        return jsonify(maintenance.album_tracks(album_id,request.args.get('q',''),request.args.get('personal','all'),**paging(500)))

    @bp.get('/api/library/maintenance/unassigned-tracks')
    def maintenance_unassigned_tracks():
        return jsonify(maintenance.unassigned_tracks(request.args.get('q',''),request.args.get('personal','all'),**paging(500)))

    @bp.get('/api/library/maintenance/albums/<old_id>/targets')
    def album_transfer_targets(old_id):
        return jsonify(maintenance.album_target_candidates(old_id))

    @bp.post('/api/library/maintenance/albums/preview')
    def album_transfer_preview():
        v=body(); return jsonify(maintenance.album_transfer_preview(v.get('old_id'),v.get('target_id'),v.get('mappings')))

    @bp.post('/api/library/maintenance/albums/transfer')
    def album_transfer():
        v=body(); return jsonify(maintenance.transfer_album_data(v.get('old_id'),v.get('target_id'),
            v.get('signature'),v.get('metadata_choice'),v.get('identifier_choices'),v.get('mappings'),v.get('choices')))

    @bp.post('/api/library/maintenance/people/preview')
    def people_preview(): return jsonify(maintenance.people_preview(body().get('ids')))

    @bp.post('/api/library/maintenance/people/remove')
    def people_remove():
        v=body(); return jsonify(maintenance.remove_people(v.get('ids'),v.get('signature')))

    @bp.get('/api/library/maintenance/cache')
    def maintenance_cache(): return jsonify(maintenance.cache_status())

    @bp.post('/api/library/maintenance/cache/clean')
    def clean_cache(): return jsonify(maintenance.clean_cache(body().get('categories')))

    return bp
