"""Optional local audio diagnostics HTTP endpoint (not registered by default)."""
from backend.media.audio_diagnostics import is_local_request, local_output


def create_blueprint():
    from flask import Blueprint, request, jsonify, abort
    bp = Blueprint('audio_diagnostics', __name__)

    @bp.get('/api/audio-output')
    def audio_output():
        if not is_local_request(request.remote_addr, request.host, request.headers.get('X-Resonance-Proxy-Remote') == '1'):
            abort(404)
        return jsonify(output=local_output())

    return bp
