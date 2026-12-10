"""Core extension discovery, management and explicit JSON action dispatch."""
from flask import jsonify, request
from .demo import DemoService
from .apple_artist_artwork import AppleArtistArtwork
from .integrity.service import IntegrityScanner
from .mora.service import MoraScanner
from .state import ExtensionState
from .catalog.identifiers import normalize_links
from .catalog.registry import registry_for
from .qobuz.service import QobuzDownloader
from .organizer.service import AlbumOrganizer
from .metadata_manager.service import MetadataManager
from .online_lyrics.service import OnlineLyrics

EXTENSIONS = {
    'demo': DemoService,
    'integrity': IntegrityScanner,
    'mora': MoraScanner,
    'apple-artist-artwork': AppleArtistArtwork,
    'qobuz': QobuzDownloader,
    'organizer': AlbumOrganizer,
    'metadata-manager': MetadataManager,
    'online-lyrics': OnlineLyrics,
}


def register_extensions(app, library):
    # The standard metadata route accepts opaque identifier records. Only the
    # extension boundary interprets the external product-reference payload.
    app.extensions['album_identifier_normalizer'] = lambda changes: normalize_links(changes, registry_for(library.data))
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
        payload = request.get_json()
        if not isinstance(payload, dict):
            raise ValueError('JSON object required')
        return jsonify(ok=True, data=state.dispatch(payload.get('extension'), payload.get('action'), payload.get('params')))

    @app.after_request
    def dispatch_errors(response):
        # Keep the core authentication/error handling and its HTTP status codes.
        if request.endpoint == 'extension_dispatch' and response.status_code >= 400 and response.is_json:
            data = response.get_json()
            data['ok'] = False
            response.set_data(app.json.dumps(data))
        return response
