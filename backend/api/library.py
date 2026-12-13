"""Library HTTP endpoints."""
from flask import Blueprint, request, jsonify, abort
from backend.api.http import body


def create_blueprint(discovery_service, scanner_service):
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

    return bp
