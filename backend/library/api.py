"""Library HTTP endpoints."""
from flask import Blueprint, request, jsonify, abort, Response, session, current_app
from backend.web.http import body, paging
from backend.library.home import Home
from backend.library.locations import manage_location, RelocationRecoveryError


def create_blueprint(lib, credentials, bearer):
    bp = Blueprint('library', __name__)

    @bp.get('/api/settings')
    def settings(): return jsonify(lib.settings.config())

    @bp.put('/api/settings')
    def save_settings():
        if lib.scanner.scan_status()['running']: abort(409,description='Wait for current scan')
        return jsonify(lib.settings.set_config(body()))

    @bp.get('/api/stats')
    def stats(): return jsonify(lib.queries.stats())

    @bp.get('/api/home')
    def home(): return jsonify(Home(lib).read(request.args.get('period','30'),request.args.get('section',''),**paging(100)))

    @bp.get('/api/events')
    def events():
        if request.method == 'HEAD': return Response(mimetype='text/event-stream')
        external=bearer(); revision=session.get('auth')
        # The initial request is guarded normally; revalidate long-lived cookie
        # streams when sending events or heartbeats, including password changes.
        sub=lib.events.subscribe()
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

    @bp.get('/api/scan')
    def scan_status(): return jsonify(lib.scanner.scan_status())

    @bp.post('/api/scan')
    def scan():
        params=body()
        if not lib.scanner.start_scan(bool(params.get('force',False)),params.get('root'),params.get('folder')): abort(409,description='Scan already running')
        return jsonify(lib.scanner.scan_status()),202

    @bp.get('/api/search')
    def global_search(): return jsonify(lib.queries.global_search(request.args.get('q',''),request.args.get('type','all'),**paging()))

    @bp.get('/api/genres')
    def genres():
        return jsonify(lib.queries.genres(request.args.get('key'), request.args.get('scope','albums'), sort=request.args.get('sort',''), **paging()))

    @bp.get('/api/albums')
    def albums(): return jsonify(lib.queries.albums(request.args.get('q',''),sort=request.args.get('sort',''),favorite=request.args.get('favorite')=='1',**paging()))

    @bp.get('/api/tracks')
    def tracks():
        return jsonify(lib.queries.tracks(q=request.args.get('q',''),album=request.args.get('album',''),artist_id=request.args.get('artist_id',''),composer_id=request.args.get('composer_id',''),source=request.args.get('source',''),root=request.args.get('root',''),folder=request.args.get('folder'),favorite=request.args.get('favorite')=='1',sort=request.args.get('sort',''),**paging(1000)))

    @bp.post('/api/tracks/random')
    def random_tracks():
        p=body()
        return jsonify(lib.queries.random_tracks(p.get('selection',{}),p.get('exclude',[]),p.get('recent',[]),p.get('limit',100)))

    @bp.get('/api/tracks/unavailable')
    def unavailable_tracks(): return jsonify(lib.maintenance.unavailable_tracks(request.args.get('q',''),personal=request.args.get('personal','all'),**paging(100)))

    @bp.post('/api/tracks/unavailable/remove/preview')
    def removal_preview(): return jsonify(lib.maintenance.removal_preview(body().get('ids')))

    @bp.post('/api/tracks/unavailable/remove')
    def remove_unavailable():
        v=body(); return jsonify(lib.maintenance.remove_unavailable(v.get('ids'),v.get('safe_only'),v.get('personal'),v.get('signature')))

    @bp.get('/api/tracks/<id>/merge')
    def merge_preview(id): return jsonify(lib.maintenance.merge_preview(id,request.args.get('target')))

    @bp.post('/api/tracks/<id>/merge')
    def merge_tracks(id):
        v=body(); return jsonify(lib.maintenance.merge_tracks(id,v.get('target'),v.get('offsets'),v.get('offset_choice'),v.get('metadata_choice'),v.get('metadata_preview'),v.get('signature'),v.get('album_choice'),v.get('album_metadata_choice')))

    @bp.get('/api/tracks/<id>')
    def track(id): return jsonify(lib.queries.track(id,True))

    @bp.get('/api/tracks/<id>/related')
    def related_tracks(id): return jsonify(lib.queries.related_tracks(id))

    @bp.get('/api/sources')
    def sources(): return jsonify(lib.queries.facets('source'))

    @bp.get('/api/folders/<root>')
    def folder(root): return jsonify(lib.folders.folder(root,request.args.get('path',''),request.args.get('q','')))

    @bp.post('/api/folders/operate')
    def folder_operate():
        try: return jsonify(manage_location(lib,body()))
        except RelocationRecoveryError as e:
            current_app.logger.exception('File relocation recovery incomplete')
            return jsonify(error=str(e)),500
        except (PermissionError,FileNotFoundError,NotADirectoryError): raise
        except OSError as e: return jsonify(error='文件操作失败：'+(e.strerror or str(e))),400

    return bp
