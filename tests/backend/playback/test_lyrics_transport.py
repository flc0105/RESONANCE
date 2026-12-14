import io
import json
import socket
import ssl
import unittest
from email.message import Message
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from backend.extensions.netease_lyrics import provider as online


class Response(io.BytesIO):
    def __init__(self, data, content_type='application/json'):
        super().__init__(data)
        self.headers = Message()
        self.headers['Content-Type'] = content_type


class TransportTests(unittest.TestCase):
    def request(self):
        return online.request_json('/api/search/get', {'s': 'A & B - 日本語', 'type': 1, 'limit': 30})

    def test_success_and_headers(self):
        expected = {'code': 200, 'result': {'songs': []}}
        with patch.object(online, 'urlopen', return_value=Response(json.dumps(expected).encode())) as call:
            self.assertEqual(self.request(), expected)
        req = call.call_args.args[0]
        self.assertIn('A%20%26%20B%20-%20%E6%97%A5', req.full_url)
        self.assertEqual(req.get_method(), 'GET')
        self.assertEqual(req.get_header('Referer'), online.BASE + '/')
        self.assertIn('RESONANCE', req.get_header('User-agent'))
        self.assertEqual(call.call_args.kwargs, {'timeout': 12})

    def error(self, exception, message, log):
        with patch.object(online, 'urlopen', side_effect=exception), self.assertLogs(online.logger, level='WARNING') as logs:
            with self.assertRaisesRegex(online.ProviderError, message): self.request()
        self.assertIn(log, logs.output[0])
        self.assertNotIn('日本語', logs.output[0])

    def test_http_status(self):
        self.error(HTTPError(online.BASE, 403, 'Forbidden', {}, io.BytesIO(b'private body')), 'HTTP 403', 'HTTP error')

    def test_tls(self):
        cert = ssl.SSLCertVerificationError('invalid certificate')
        cert.verify_code = 20
        self.error(URLError(cert), 'SSL_CERTIFICATE_VERIFY_FAILED', 'TLS certificate')

    def test_dns(self):
        self.error(URLError(socket.gaierror(-2, 'not found')), 'DNS', 'DNS resolution')

    def test_timeout(self):
        self.error(TimeoutError(), '超时', 'timeout')

    def test_invalid_json(self):
        with patch.object(online, 'urlopen', return_value=Response(b'<html>private body</html>', 'text/html')), self.assertLogs(online.logger, level='WARNING') as logs:
            with self.assertRaisesRegex(online.ProviderError, 'JSON'): self.request()
        self.assertNotIn('private body', logs.output[0])

    def test_provider_code(self):
        with patch.object(online, 'urlopen', return_value=Response(b'{"code":429}')), self.assertLogs(online.logger, level='WARNING'):
            with self.assertRaisesRegex(online.ProviderError, '429'): self.request()


if __name__ == '__main__': unittest.main()
