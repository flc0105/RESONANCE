"""Core extension discovery, management and explicit JSON action dispatch."""
from importlib import import_module
from pathlib import Path
import json
import re
from .state import ExtensionState


def service_factory(module, name):
    # Import within the isolated initialization boundary, including optional dependencies.
    def create(library):
        return getattr(import_module(module, __package__), name)(library)
    return create


def discover_extensions(root=None):
    root = Path(root) if root is not None else Path(__file__).parent
    entries = []
    for path in sorted([*root.glob('*.extension.json'), *root.glob('*/extension.json')]):
        try:
            spec = json.loads(path.read_text(encoding='utf-8'))
            id, module, name = spec['id'], spec['module'], spec['factory']
            if not re.fullmatch(r'[a-z][a-z0-9-]*', id) or not re.fullmatch(r'\.[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*', module) or not name.isidentifier():
                raise ValueError('Invalid extension declaration')
            target = root.joinpath(*module[1:].split('.'))
            if not (target.with_suffix('.py').is_file() or (target/'__init__.py').is_file()):
                continue  # physically removed implementation
            entries.append((int(spec.get('order', 100)), id, service_factory(module, name)))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            # A malformed installed declaration is visible as an isolated initialization error.
            id = (path.parent.name if path.name == 'extension.json' else path.name.split('.')[0]).replace('_', '-')
            def invalid(library, reason=str(exc)):
                raise ValueError(reason)
            entries.append((100, id, invalid))
    factories = {}
    for _, id, factory in sorted(entries, key=lambda item: item[:2]):
        if id in factories:
            def duplicate(library):
                raise ValueError('Duplicate extension ID')
            factories[id] = duplicate
        else:
            factories[id] = factory
    return factories


def register_extensions(app, library):
    from flask import jsonify, request
    state = ExtensionState(library.data / 'extensions.json', discover_extensions(), library)

    @app.get('/api/extensions')
    def extension_list():
        return jsonify(state.available())

    @app.get('/api/extensions/manage')
    def extension_management():
        return jsonify(state.items())

    @app.put('/api/extensions/manage/<extension_id>')
    def extension_update(extension_id):
        payload = request.get_json()
        if not isinstance(payload, dict):
            raise ValueError('JSON object required')
        return jsonify(state.set_enabled(extension_id, payload.get('enabled')))

    @app.post('/api/extensions/dispatch')
    def extension_dispatch():
        # The declared target is used only for admission and the pre-parse size limit.
        extension_id = request.headers.get('X-Resonance-Extension')
        action = request.headers.get('X-Resonance-Action')
        if extension_id is not None or action is not None:
            request.max_content_length = state.request_limit(extension_id, action, app.config['MAX_CONTENT_LENGTH'])
        payload = request.get_json()
        if not isinstance(payload, dict):
            raise ValueError('JSON object required')
        if (extension_id is not None or action is not None) and (extension_id != payload.get('extension') or action != payload.get('action')):
            raise ValueError('Dispatch target mismatch')
        return jsonify(ok=True, data=state.dispatch(payload.get('extension'), payload.get('action'), payload.get('params')))

    @app.after_request
    def dispatch_errors(response):
        # Keep the core authentication/error handling and its HTTP status codes.
        if request.endpoint == 'extension_dispatch' and response.status_code >= 400 and response.is_json:
            data = response.get_json()
            data['ok'] = False
            response.set_data(app.json.dumps(data))
        return response
