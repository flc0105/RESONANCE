"""Settings HTTP endpoints."""
from flask import Blueprint, request, jsonify, abort
from backend.api.http import body


def create_blueprint(settings_service, scanner_service):
    bp = Blueprint('settings', __name__)

    @bp.get('/api/settings')
    def settings(): return jsonify(settings_service.config())

    @bp.put('/api/settings')
    def save_settings():
        if scanner_service.scan_status()['running']: abort(409,description='Wait for current scan')
        return jsonify(settings_service.set_config(body()))

    return bp
