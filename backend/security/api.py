"""Auth HTTP endpoints."""
import time, threading, hmac
from flask import Blueprint, request, jsonify, session, abort, current_app
from backend.security.auth import USERNAME, verify_password
from backend.web.http import body


def create_blueprint(credentials):
    bp = Blueprint('auth', __name__)
    login_lock=threading.Lock(); failures={}
    session_routes={'/api/login','/api/session','/api/logout','/api/password'}

    def valid_token(value): return isinstance(value,str) and hmac.compare_digest(value.encode(),current_app.config['ADMIN_TOKEN'].encode())

    def bearer():
        header=request.headers.get('Authorization','')
        return header.startswith('Bearer ') and valid_token(header[7:])

    def browser_state():
        revision=session.get('auth')
        if not isinstance(revision,str): return None
        state=credentials.state()
        if not hmac.compare_digest(revision,state['revision']):
            session.clear(); return None
        return state

    def start_session(revision):
        session.clear(); session['auth']=revision; session.permanent=True

    @bp.before_app_request
    def guard():
        path=request.path
        if not path.startswith('/api/'): return
        # Bearer tokens authorize external API calls, never create a browser session.
        external=path not in session_routes and bearer()
        if path not in ('/api/login','/api/session') and not external:
            state=browser_state()
            if not state: abort(401,description='Authentication required')
            if state['must_change'] and path not in ('/api/password','/api/logout'):
                abort(403,description='Change the initial password before using the music library')
        if request.method not in ('GET','HEAD','OPTIONS') and not external:
            if request.headers.get('X-Resonance-Request')!='1': abort(403,description='Missing request header')
            if request.headers.get('Sec-Fetch-Site')=='cross-site': abort(403)

    @bp.get('/api/session')
    def auth_status():
        state=browser_state()
        return jsonify(authenticated=bool(state),must_change_password=bool(state and state['must_change']),username=USERNAME if state else None)

    @bp.post('/api/login')
    def login():
        now=time.monotonic(); ip=request.remote_addr or 'unknown'; payload=body()
        with login_lock:
            for k in list(failures):
                if now-failures[k][0]>300: failures.pop(k,None)
            if failures.get(ip,(now,0))[1]>=10: abort(429,description='Too many attempts; retry after five minutes')
            state=credentials.state()
            if not verify_password(payload.get('password'),state['password_hash']) or payload.get('username')!=USERNAME:
                start,count=failures.get(ip,(now,0)); failures[ip]=(start,count+1); abort(401,description='Invalid username or password')
            failures.pop(ip,None)
        start_session(state['revision'])
        return jsonify(ok=True,authenticated=True,must_change_password=bool(state['must_change']),username=USERNAME)

    @bp.post('/api/password')
    def change_password():
        payload=body()
        # Bound expensive password verification and serialize changes in this process.
        with login_lock:
            state=browser_state()
            if not state: abort(401,description='Authentication required')
            revision=credentials.change(payload.get('current_password'),payload.get('new_password'))
        start_session(revision)
        return jsonify(ok=True,authenticated=True,must_change_password=False,username=USERNAME)

    @bp.post('/api/logout')
    def logout(): session.clear(); return jsonify(ok=True)

    return bp, bearer
