"""Library HTTP endpoints."""
from flask import Blueprint, request, jsonify, abort
from backend.api.http import body


def create_blueprint(lib):
    bp = Blueprint('library', __name__)

    @bp.get('/api/stats')
    def stats(): return jsonify(lib.queries.stats())

    @bp.get('/api/scan')
    def scan_status(): return jsonify(lib.scanner.scan_status())

    @bp.post('/api/scan')
    def scan():
        params=body()
        if not lib.scanner.start_scan(bool(params.get('force',False)),params.get('root'),params.get('folder')): abort(409,description='Scan already running')
        return jsonify(lib.scanner.scan_status()),202

    @bp.get('/api/sources')
    def sources(): return jsonify(lib.queries.facets('source'))

    return bp
