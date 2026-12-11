"""Core extension discovery, management and explicit JSON action dispatch."""
from flask import jsonify, request
from importlib import import_module
from .state import ExtensionState


def service_factory(module, name):
    # Import within the isolated initialization boundary, including optional dependencies.
    def create(library):
        return getattr(import_module(module, __package__), name)(library)
    return create


EXTENSIONS = {
    'demo': service_factory('.demo', 'DemoService'),
    'integrity': service_factory('.integrity.service', 'IntegrityScanner'),
    'mora': service_factory('.mora.service', 'MoraScanner'),
    'apple-artist-artwork': service_factory('.apple_artist_artwork', 'AppleArtistArtwork'),
    'qobuz': service_factory('.qobuz.service', 'QobuzDownloader'),
    'organizer': service_factory('.organizer.service', 'AlbumOrganizer'),
    'metadata-manager': service_factory('.metadata_manager.service', 'MetadataManager'),
    'online-lyrics': service_factory('.online_lyrics.service', 'OnlineLyrics'),
    'flac-manager': service_factory('.flac_manager.actions', 'FlacManager'),
}


def normalize_identifiers(library, changes):
    from .catalog.identifiers import normalize_links
    from .catalog.registry import registry_for
    return normalize_links(changes, registry_for(library.data))


def register_extensions(app, library):
    # The standard metadata route accepts opaque identifier records. Only the
    # extension boundary interprets the external product-reference payload.
    app.extensions['album_identifier_normalizer'] = lambda changes: normalize_identifiers(library, changes)
    state = ExtensionState(library.data / 'extensions.json', EXTENSIONS, library)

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
