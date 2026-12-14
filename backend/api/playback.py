"""Authenticated native playback domain endpoints."""
from flask import Blueprint, jsonify, abort
from backend.api.http import body
from backend.playback.mpv import MpvError
from backend.playback.diagnostics import snapshot as signal_snapshot


def create_blueprint(service):
    bp = Blueprint('native_playback', __name__, url_prefix='/api/playback/native')

    @bp.get('/capabilities')
    def capabilities(): return jsonify(service.capabilities())

    @bp.post('/capabilities')
    def probe(): return jsonify(service.probe(body()))

    @bp.get('/settings')
    def settings(): return jsonify(service.get_settings())

    @bp.put('/settings')
    def configure(): return jsonify(service.configure(body()))

    @bp.get('/state')
    def state(): return jsonify(service.snapshot())

    @bp.get('/diagnostics')
    def diagnostics():
        response = jsonify(signal_snapshot(service))
        response.headers['Cache-Control'] = 'no-store'
        return response

    @bp.post('/command')
    def command():
        try:
            return jsonify(service.command(body()))
        except (MpvError, OSError) as exc:
            abort(409, description=str(exc))

    return bp
