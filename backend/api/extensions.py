"""Extension management and explicit JSON action dispatch."""
from flask import Blueprint, current_app, jsonify, request
from backend.extensions import registry
from backend.extensions.state import ExtensionState

def create_blueprint(library):
    bp = Blueprint('extensions', __name__)
    state = ExtensionState(library.data / 'extensions.json', registry.discover_extensions(), library)

    @bp.get('/api/extensions')
    def extension_list():
        return jsonify(state.available())

    @bp.get('/api/extensions/manage')
    def extension_management():
        return jsonify(state.items())

    @bp.put('/api/extensions/manage/<extension_id>')
    def extension_update(extension_id):
        payload = request.get_json()
        if not isinstance(payload, dict):
            raise ValueError('JSON object required')
        return jsonify(state.set_enabled(extension_id, payload.get('enabled')))

    @bp.post('/api/extensions/dispatch')
    def extension_dispatch():
        # The declared target is used only for admission and the pre-parse size limit.
        extension_id = request.headers.get('X-Resonance-Extension')
        action = request.headers.get('X-Resonance-Action')
        if extension_id is not None or action is not None:
            request.max_content_length = state.request_limit(extension_id, action, current_app.config['MAX_CONTENT_LENGTH'])
        payload = request.get_json()
        if not isinstance(payload, dict):
            raise ValueError('JSON object required')
        if (extension_id is not None or action is not None) and (extension_id != payload.get('extension') or action != payload.get('action')):
            raise ValueError('Dispatch target mismatch')
        return jsonify(ok=True, data=state.dispatch(payload.get('extension'), payload.get('action'), payload.get('params')))

    @bp.after_request
    def dispatch_errors(response):
        # Keep the core authentication/error handling and its HTTP status codes.
        if request.endpoint == 'extensions.extension_dispatch' and response.status_code >= 400 and response.is_json:
            data = response.get_json()
            data['ok'] = False
            response.set_data(current_app.json.dumps(data))
        return response

    return bp
