"""Events HTTP endpoints."""
from flask import Blueprint, request, abort, Response, session


def create_blueprint(events_service, credentials, bearer):
    bp = Blueprint('events', __name__)

    @bp.get('/api/events')
    def events():
        if request.method == 'HEAD': return Response(mimetype='text/event-stream')
        external=bearer(); revision=session.get('auth')
        # The initial request is guarded normally; revalidate long-lived cookie
        # streams when sending events or heartbeats, including password changes.
        sub=events_service.subscribe()
        if sub is None: abort(503,description='Event connection limit reached')
        def generate():
            try:
                yield sub.snapshot
                while True:
                    frames=sub.wait()
                    if frames is None: return
                    if not external:
                        state=credentials.state()
                        if state['must_change'] or state['revision']!=revision: return
                    if frames: yield ''.join(frames)
                    else: yield ': keepalive\n\n'
            finally: sub.close()
        resp=Response(generate(),mimetype='text/event-stream')
        resp.headers['X-Accel-Buffering']='no'
        resp.call_on_close(sub.close)
        return resp

    return bp
