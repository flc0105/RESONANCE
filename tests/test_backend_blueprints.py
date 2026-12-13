"""The composition root preserves HTTP contracts across domain Blueprints."""
import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path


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
        for rule, method, owner in (
            ('/api/session', 'GET', 'auth'),
            ('/api/login', 'POST', 'auth'),
            ('/api/settings', 'PUT', 'library'),
            ('/api/events', 'HEAD', 'library'),
            ('/api/tracks', 'GET', 'library'),
            ('/api/folders/operate', 'POST', 'library'),
            ('/api/artists/<int:artist>/avatar', 'DELETE', 'artists'),
            ('/api/albums/<album_id>/meta', 'PUT', 'metadata'),
            ('/api/stream/<id>', 'GET', 'media'),
            ('/api/download/<id>', 'GET', 'media'),
            ('/api/waveform/<id>', 'GET', 'media'),
            ('/api/albums/<album_id>/favorite', 'PUT', 'collections'),
            ('/api/playlists/<int:id>/order', 'PUT', 'collections'),
            ('/api/extensions/dispatch', 'POST', 'extensions'),
            ('/', 'GET', 'web'),
            ('/<path:path>', 'GET', 'web'),
        ):
            with self.subTest(rule=rule, method=method):
                self.assertEqual(rules[(rule, method)], owner)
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
