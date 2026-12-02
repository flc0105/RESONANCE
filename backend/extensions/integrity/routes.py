from flask import Blueprint, jsonify, request
from .service import IntegrityScanner


def blueprint(library):
    bp = Blueprint('extension_integrity', __name__)
    scanner = IntegrityScanner(library)

    @bp.post('/scans')
    def start():
        scan = scanner.start(request.get_json())
        return jsonify(scan.report()), 202

    @bp.get('/scans/<scan_id>')
    def report(scan_id):
        return jsonify(scanner.get(scan_id).report(max(0, request.args.get('offset', 0, type=int)),
                                                    request.args.get('filter') != 'all'))

    @bp.delete('/scans/<scan_id>')
    def cancel(scan_id):
        scan = scanner.get(scan_id)
        scan.stop.set()
        return jsonify(scan.report())

    return bp
