"""Settings HTTP endpoints."""
from flask import Blueprint, request, jsonify, abort
from backend.api.http import body


def create_blueprint(lib):
    bp = Blueprint('settings', __name__)

    @bp.get('/api/settings')
    def settings(): return jsonify(lib.settings.config())

    @bp.put('/api/settings')
    def save_settings():
        if lib.scanner.scan_status()['running']: abort(409,description='Wait for current scan')
        return jsonify(lib.settings.set_config(body()))

    return bp
