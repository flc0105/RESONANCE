"""The composition root preserves HTTP contracts across domain Blueprints."""
import ast
import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path


class ControllerLayoutTests(unittest.TestCase):
    def test_blueprints_are_defined_only_in_api_package(self):
        backend = Path(__file__).resolve().parents[1] / 'backend'
        for path in backend.rglob('*.py'):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            declares_blueprint = any(isinstance(node, ast.Call)
                                     and isinstance(node.func, ast.Name)
                                     and node.func.id == 'Blueprint'
                                     for node in ast.walk(tree))
            if declares_blueprint:
                self.assertEqual(path.parent, backend / 'api', str(path))


@unittest.skipUnless(importlib.util.find_spec('flask'), 'Flask required')
class BackendBlueprintTests(unittest.TestCase):
    def setUp(self):
        # Do not mask other import failures as a missing Flask dependency.
        from backend.app import create_app

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = Path(tmp.name) / 'data'
        self.token = 'x' * 32
        with contextlib.redirect_stdout(io.StringIO()):
            self.app = create_app(dict(TESTING=True, ADMIN_TOKEN=self.token,
                                       SECRET_KEY='z' * 64, SESSION_COOKIE_SECURE=False,
                                       DATA_DIR=str(data), CONFIG_FILE=str(data / 'config.json')))
        self.addCleanup(self.app.extensions['streaming'].close)
        self.client = self.app.test_client()
        self.bearer = {'Authorization': 'Bearer ' + self.token}

    def test_domain_ownership_and_public_paths(self):
        rules = {(rule.rule, method): rule.endpoint.split('.')[0]
                 for rule in self.app.url_map.iter_rules() for method in rule.methods}
        expected = {
            ('/', 'GET'): 'web',
            ('/', 'HEAD'): 'web',
            ('/<path:path>', 'GET'): 'web',
            ('/<path:path>', 'HEAD'): 'web',
            ('/api/albums', 'GET'): 'albums',
            ('/api/albums', 'HEAD'): 'albums',
            ('/api/albums/<album_id>/favorite', 'PUT'): 'favorites',
            ('/api/albums/<album_id>/meta', 'PUT'): 'metadata',
            ('/api/albums/<album_id>/track-meta', 'GET'): 'metadata',
            ('/api/albums/<album_id>/track-meta', 'HEAD'): 'metadata',
            ('/api/artists', 'GET'): 'artists',
            ('/api/artists', 'HEAD'): 'artists',
            ('/api/artists/<int:artist>/avatar', 'DELETE'): 'artists',
            ('/api/artists/<int:artist>/avatar', 'GET'): 'artists',
            ('/api/artists/<int:artist>/avatar', 'HEAD'): 'artists',
            ('/api/artists/<int:artist>/avatar', 'POST'): 'artists',
            ('/api/artists/<int:artist_id>', 'GET'): 'artists',
            ('/api/artists/<int:artist_id>', 'HEAD'): 'artists',
            ('/api/artists/<int:artist_id>/aliases', 'PUT'): 'artists',
            ('/api/artists/<int:artist_id>/pin', 'PUT'): 'artists',
            ('/api/artists/<int:artist_id>/presentation', 'PUT'): 'artists',
            ('/api/artwork/<key>', 'GET'): 'artwork',
            ('/api/artwork/<key>', 'HEAD'): 'artwork',
            ('/api/cache/audio', 'DELETE'): 'streaming',
            ('/api/cache/audio', 'GET'): 'streaming',
            ('/api/cache/audio', 'HEAD'): 'streaming',
            ('/api/collection', 'GET'): 'collections',
            ('/api/collection', 'HEAD'): 'collections',
            ('/api/collection/export', 'GET'): 'collections',
            ('/api/collection/export', 'HEAD'): 'collections',
            ('/api/collection/import', 'POST'): 'collections',
            ('/api/collection/import/preview', 'POST'): 'collections',
            ('/api/composers', 'GET'): 'artists',
            ('/api/composers', 'HEAD'): 'artists',
            ('/api/composers/<int:artist_id>', 'GET'): 'artists',
            ('/api/composers/<int:artist_id>', 'HEAD'): 'artists',
            ('/api/composers/<int:artist_id>/pin', 'PUT'): 'artists',
            ('/api/download/<id>', 'GET'): 'streaming',
            ('/api/download/<id>', 'HEAD'): 'streaming',
            ('/api/events', 'GET'): 'events',
            ('/api/events', 'HEAD'): 'events',
            ('/api/extensions', 'GET'): 'extensions',
            ('/api/extensions', 'HEAD'): 'extensions',
            ('/api/extensions/dispatch', 'POST'): 'extensions',
            ('/api/extensions/manage', 'GET'): 'extensions',
            ('/api/extensions/manage', 'HEAD'): 'extensions',
            ('/api/extensions/manage/<extension_id>', 'PUT'): 'extensions',
            ('/api/favorites/<id>', 'PUT'): 'favorites',
            ('/api/folders/<root>', 'GET'): 'folders',
            ('/api/folders/<root>', 'HEAD'): 'folders',
            ('/api/folders/operate', 'POST'): 'folders',
            ('/api/genres', 'GET'): 'genres',
            ('/api/genres', 'HEAD'): 'genres',
            ('/api/home', 'GET'): 'home',
            ('/api/home', 'HEAD'): 'home',
            ('/api/login', 'POST'): 'auth',
            ('/api/logout', 'POST'): 'auth',
            ('/api/lyrics/<id>', 'GET'): 'lyrics',
            ('/api/lyrics/<id>', 'HEAD'): 'lyrics',
            ('/api/lyrics/<id>/offset', 'PUT'): 'lyrics',
            ('/api/password', 'POST'): 'auth',
            ('/api/play-events', 'POST'): 'listening',
            ('/api/playlists', 'GET'): 'playlists',
            ('/api/playlists', 'HEAD'): 'playlists',
            ('/api/playlists', 'POST'): 'playlists',
            ('/api/playlists/<int:id>', 'DELETE'): 'playlists',
            ('/api/playlists/<int:id>', 'GET'): 'playlists',
            ('/api/playlists/<int:id>', 'HEAD'): 'playlists',
            ('/api/playlists/<int:id>', 'PATCH'): 'playlists',
            ('/api/playlists/<int:id>/items', 'DELETE'): 'playlists',
            ('/api/playlists/<int:id>/items', 'POST'): 'playlists',
            ('/api/playlists/<int:id>/items/<int:item>', 'DELETE'): 'playlists',
            ('/api/playlists/<int:id>/order', 'PUT'): 'playlists',
            ('/api/quality-profiles', 'GET'): 'streaming',
            ('/api/quality-profiles', 'HEAD'): 'streaming',
            ('/api/scan', 'GET'): 'library',
            ('/api/scan', 'HEAD'): 'library',
            ('/api/scan', 'POST'): 'library',
            ('/api/search', 'GET'): 'search',
            ('/api/search', 'HEAD'): 'search',
            ('/api/session', 'GET'): 'auth',
            ('/api/session', 'HEAD'): 'auth',
            ('/api/settings', 'GET'): 'settings',
            ('/api/settings', 'HEAD'): 'settings',
            ('/api/settings', 'PUT'): 'settings',
            ('/api/sources', 'GET'): 'library',
            ('/api/sources', 'HEAD'): 'library',
            ('/api/stats', 'GET'): 'library',
            ('/api/stats', 'HEAD'): 'library',
            ('/api/stream/<id>', 'GET'): 'streaming',
            ('/api/stream/<id>', 'HEAD'): 'streaming',
            ('/api/stream/cached/<key>', 'GET'): 'streaming',
            ('/api/stream/cached/<key>', 'HEAD'): 'streaming',
            ('/api/stream/prepare', 'POST'): 'streaming',
            ('/api/stream/status/<key>', 'GET'): 'streaming',
            ('/api/stream/status/<key>', 'HEAD'): 'streaming',
            ('/api/tracks', 'GET'): 'tracks',
            ('/api/tracks', 'HEAD'): 'tracks',
            ('/api/tracks/<id>', 'GET'): 'tracks',
            ('/api/tracks/<id>', 'HEAD'): 'tracks',
            ('/api/tracks/<id>/artist-cover', 'GET'): 'artists',
            ('/api/tracks/<id>/artist-cover', 'HEAD'): 'artists',
            ('/api/tracks/<id>/merge', 'GET'): 'tracks',
            ('/api/tracks/<id>/merge', 'HEAD'): 'tracks',
            ('/api/tracks/<id>/merge', 'POST'): 'tracks',
            ('/api/tracks/<id>/related', 'GET'): 'tracks',
            ('/api/tracks/<id>/related', 'HEAD'): 'tracks',
            ('/api/tracks/artist-credits', 'POST'): 'artists',
            ('/api/tracks/random', 'POST'): 'tracks',
            ('/api/tracks/unavailable', 'GET'): 'tracks',
            ('/api/tracks/unavailable', 'HEAD'): 'tracks',
            ('/api/tracks/unavailable/remove', 'POST'): 'tracks',
            ('/api/tracks/unavailable/remove/preview', 'POST'): 'tracks',
            ('/api/waveform/<id>', 'GET'): 'waveform',
            ('/api/waveform/<id>', 'HEAD'): 'waveform',
        }
        self.assertEqual({key: owner for key, owner in rules.items() if key[1] != 'OPTIONS'}, expected)
        self.assertEqual(set(self.app.blueprints), set(expected.values()))
        self.assertTrue(all(bp.import_name.startswith('backend.api.') for bp in self.app.blueprints.values()))
        # The optional diagnostic was not registered by the original application.
        self.assertNotIn(('/api/audio-output', 'GET'), rules)
        self.assertTrue(all('.' in rule.endpoint for rule in self.app.url_map.iter_rules()))

    def test_application_guard_and_error_envelope_across_domains(self):
        self.assertEqual(self.client.get('/api/session').status_code, 200)
        for path in ('/api/settings', '/api/artists', '/api/albums/unknown/track-meta',
                     '/api/quality-profiles', '/api/collection', '/api/extensions'):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json['error'], 'Authentication required')
                self.assertEqual(response.headers['Cache-Control'], 'private, no-store')
                self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
        response = self.client.post('/api/extensions/dispatch', json={})
        self.assertEqual(response.status_code, 401)
        self.assertIs(response.json['ok'], False)
        self.assertEqual(self.client.get('/api/does-not-exist').status_code, 401)
        self.assertEqual(self.client.get('/api/does-not-exist', headers=self.bearer).status_code, 404)
        self.assertEqual(self.client.get('/api/settings', headers=self.bearer).status_code, 200)
        self.assertEqual(self.client.get('/api/collection', headers=self.bearer).status_code, 200)
        self.assertFalse(self.client.get('/api/session').json['authenticated'])

    def test_localized_validation_and_error_envelopes(self):
        from unittest.mock import patch

        for method, path, payload, message in (
            ('PUT', '/api/settings', [], '请求格式错误，请重试。'),
            ('PUT', '/api/extensions/manage/demo', [], '请求格式错误，请重试。'),
            ('POST', '/api/extensions/dispatch', [], '请求格式错误，请重试。'),
            ('POST', '/api/artists/1/avatar', {}, '请选择图片。'),
        ):
            with self.subTest(path=path):
                response = self.client.open(path, method=method, json=payload, headers=self.bearer)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json['error'], message)
        with patch('backend.extensions.state.ExtensionState.request_limit', return_value=1024):
            response = self.client.post('/api/extensions/dispatch',
                headers={**self.bearer, 'X-Resonance-Extension': 'demo', 'X-Resonance-Action': 'track.info'},
                json={'extension': 'demo', 'action': 'library.list', 'params': {}})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json, {'ok': False, 'error': '操作目标不一致，请重新打开页面后重试。'})
        for error, status, expected in (
            (FileNotFoundError(), 404, {'error': '文件或目录不可访问', 'code': 'resource_unavailable'}),
            (NotADirectoryError(), 404, {'error': '文件或目录不可访问', 'code': 'resource_unavailable'}),
            (PermissionError(), 403, {'error': '没有操作权限'}),
            (RuntimeError('private detail'), 500, {'error': '服务器处理失败，请稍后重试。'}),
        ):
            with self.subTest(error=type(error).__name__), patch.dict(self.app.view_functions, {'settings.settings': unittest.mock.Mock(side_effect=error)}):
                response = self.client.get('/api/settings', headers=self.bearer)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json, expected)
