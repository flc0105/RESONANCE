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
        params=body()
        if not scanner_service.start_scan(bool(params.get('force',False)),params.get('root'),params.get('folder')): abort(409,description='Scan already running')
        return jsonify(scanner_service.scan_status()),202

    @bp.get('/api/sources')
    def sources(): return jsonify(discovery_service.sources())

    @bp.get('/api/library/maintenance/people')
    def maintenance_people():
        return jsonify(maintenance.people(request.args.get('q',''),request.args.get('filter','all'),**paging(100)))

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
