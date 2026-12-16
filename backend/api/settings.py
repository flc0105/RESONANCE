"""Settings HTTP endpoints."""
from flask import Blueprint, request, jsonify, abort
from backend.api.http import body


def create_blueprint(settings_service, scanner_service):
    bp = Blueprint('settings', __name__)

    @bp.get('/api/settings')
    def settings(): return jsonify(settings_service.config())

    @bp.route('/api/settings', methods=['PUT','PATCH'])
    def save_settings():
        if scanner_service.scan_status()['running']: abort(409,description='Wait for current scan')
        params=body()
        result=settings_service.patch_config(params) if request.method=='PATCH' else settings_service.set_config(params)
        return jsonify(result)

    return bp
