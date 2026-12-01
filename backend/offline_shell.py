"""Public cacheable document for the offline workspace."""
from pathlib import Path
from flask import request, send_file
from flask.sessions import SecureCookieSessionInterface


class ShellSessionInterface(SecureCookieSessionInterface):
    def save_session(self, app, session, response):
        # The public shell is identical for every session. Refreshing its Cookie
        # would vary the cached document by login state and prevent offline reuse.
        if request.path == '/' and response.headers.get('X-Resonance-Offline-Shell') == '1':
            return
        super().save_session(app, session, response)


def install_offline_shell(app):
    app.session_interface = ShellSessionInterface()

    @app.before_request
    def public_shell():
        if request.path != '/' or request.method not in ('GET', 'HEAD'):
            return None
        shell = Path(app.config['DIST']).resolve() / 'offline/index.html'
        if not shell.is_file():
            return None
        response = send_file(shell, conditional=True, max_age=31536000)
        response.headers['Cache-Control'] = 'private, max-age=31536000, immutable'
        response.headers['X-Resonance-Offline-Shell'] = '1'
        return response
