"""Shared Apple Music catalog transport and developer-token lifecycle."""
import base64
import json
import os
import re
import time
from html.parser import HTMLParser
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

BASE = 'https://music.apple.com'
API = 'https://amp-api.music.apple.com'
JWT = re.compile(r'eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')
META_LIMIT = 16 * 1024**2

class AppleTransportError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code=code

def country_code(value):
    if not isinstance(value, str) or not re.fullmatch('[a-z]{2}', value):
        raise ValueError('Invalid storefront')
    return value


class Redirect(HTTPRedirectHandler):
    def __init__(self, allow):
        self.allow = allow

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Only public Apple pages may redirect, and only to the same HTTPS origin.
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if not self.allow or new.scheme != 'https' or new.netloc != old.netloc:
            raise ValueError('Unexpected Apple redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, *, limit=META_LIMIT, headers=None, redirect=False, deadline=None):
    end = deadline if deadline is not None else time.monotonic() + 90
    remaining = end - time.monotonic()
    if remaining <= 0:
        raise AppleTransportError('timeout','Apple Music request timed out')
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                               'Referer': BASE + '/', **(headers or {})})
    try:
        with build_opener(Redirect(redirect)).open(req, timeout=min(15, remaining)) as response:
            length = response.headers.get('Content-Length')
            if length and int(length) > limit:
                raise ValueError('Apple response exceeds size limit')
            raw = bytearray()
            while True:
                if time.monotonic() >= end:
                    raise AppleTransportError('timeout','Apple Music request timed out')
                chunk = response.read1(min(65536, limit + 1 - len(raw)))
                if not chunk:
                    break
                raw.extend(chunk)
                if len(raw) > limit:
                    raise ValueError('Apple response exceeds size limit')
            return bytes(raw), response.geturl()
    except HTTPError as e:
        e.close()
        raise
    except (URLError, OSError) as e:
        raise AppleTransportError('timeout' if isinstance(e,TimeoutError) or isinstance(getattr(e,'reason',None),TimeoutError) else 'network_error','Apple Music network request failed') from e


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.scripts, self.ld = [], []
        self.og = self.canonical = ''
        self.capture = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'script':
            if a.get('src'):
                self.scripts.append(a['src'])
            if a.get('type') == 'application/ld+json':
                self.capture = []
        elif tag == 'link':
            if a.get('rel') == 'modulepreload' and a.get('href'):
                self.scripts.append(a['href'])
            if a.get('rel') == 'canonical':
                self.canonical = a.get('href', '')
        elif tag == 'meta' and a.get('property') == 'og:image':
            self.og = a.get('content', '')

    def handle_data(self, data):
        if self.capture is not None:
            self.capture.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.capture is not None:
            try:
                self.ld.append(json.loads(''.join(self.capture)))
            except ValueError:
                pass
            self.capture = None


def token_expiry(token):
    try:
        head, payload, _ = token.split('.')
        def decode(value):
            return json.loads(base64.urlsafe_b64decode(value + '=' * (-len(value) % 4)))
        h, claims = decode(head), decode(payload)
        return float(claims['exp']) if h.get('alg') == 'ES256' else 0
    except (ValueError, TypeError, KeyError, AttributeError):
        return 0


class AppleCatalog:
    def __init__(self):
        self.lock = Lock()
        self.token = ''

    def get_token(self, country, deadline):
        configured = os.environ.get('AM_DEVELOPER_TOKEN')
        if configured:
            return configured
        with self.lock:
            cached = self.token
        if token_expiry(cached) > time.time() + 30:
            return cached
        raw, final = fetch(f'{BASE}/{country}', redirect=True, deadline=deadline)
        page = Page(raw.decode('utf-8', errors='replace'))
        urls = sorted({urljoin(final, x) for x in page.scripts}, key=lambda x: ('index' not in x, x))
        for url in urls[:24]:
            u = urlsplit(url)
            if u.scheme != 'https' or u.netloc not in ('music.apple.com', 'js-cdn.music.apple.com'):
                continue
            try:
                script, _ = fetch(url, deadline=deadline)
            except (ValueError, HTTPError):
                continue
            for token in JWT.findall(script.decode('utf-8', errors='replace')):
                if token_expiry(token) > time.time() + 30:
                    with self.lock:
                        self.token = token
                    return token
        raise AppleTransportError('auth_required','Apple Music web token unavailable')

    def catalog(self, country, path, deadline):
        for attempt in range(2):
            token = self.get_token(country, deadline)
            try:
                raw, _ = fetch(f'{API}/v1/catalog/{country}/{path}', headers={
                    'Authorization': 'Bearer ' + token, 'Origin': BASE, 'Accept': 'application/json'}, deadline=deadline)
                return json.loads(raw)
            except HTTPError as e:
                if e.code not in (401, 403) or attempt or os.environ.get('AM_DEVELOPER_TOKEN'):
                    raise
                with self.lock:
                    if self.token == token:
                        self.token = ''

