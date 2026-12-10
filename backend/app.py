import os, secrets, time, threading, hmac, mimetypes
from pathlib import Path
from flask import Flask, request, jsonify, session, send_file, abort, Response
from werkzeug.exceptions import HTTPException
from .library import Library, DuplicatePlaylistTrack
from .album_meta import save_meta
from .track_meta import album_tracks
from .collection_exchange import export_collection, preview_import, MAX_FILE_BYTES
from .file_locations import manage_location, RelocationRecoveryError
from .home import Home
from .artist_artwork import MAX_BYTES, PREFIX as ARTIST_ARTWORK_PREFIX
from .lyrics import resolve, lyric_offset, save_lyric_offset
from . import online_lyrics
from .streaming import Streaming
from .auth import AuthStore, USERNAME, verify_password
from .offline_shell import install_offline_shell

BASE=Path(__file__).resolve().parents[1]

def create_app(test_config=None):
    app=Flask(__name__,static_folder=None)
    token=os.environ.get('ADMIN_TOKEN','')
    secret=os.environ.get('SESSION_SECRET','')
    app.config.update(ADMIN_TOKEN=token, SECRET_KEY=secret, DATA_DIR=os.environ.get('DATA_DIR',str(BASE/'data')), CONFIG_FILE=os.environ.get('CONFIG_FILE',str(Path(os.environ.get('DATA_DIR',str(BASE/'data')))/'config.json')), DIST=str(BASE/'frontend/dist'), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict', SESSION_COOKIE_SECURE=os.environ.get('COOKIE_SECURE','1')!='0', PERMANENT_SESSION_LIFETIME=86400*30, MAX_CONTENT_LENGTH=1024*1024)
    if test_config: app.config.update(test_config)
    if len(app.config['ADMIN_TOKEN'])<24 or len(app.config['SECRET_KEY'] or '')<32: raise RuntimeError('Set ADMIN_TOKEN (24+ characters) and SESSION_SECRET (32+ characters)')
    lib=Library(app.config['DATA_DIR'],app.config['CONFIG_FILE']); app.extensions['library']=lib
    streams=Streaming(lib); app.extensions['streaming']=streams
    credentials=AuthStore(lib.data); app.extensions['auth_store']=credentials
    login_lock=threading.Lock(); failures={}
    session_routes={'/api/login','/api/session','/api/logout','/api/password'}
    def valid_token(value): return isinstance(value,str) and hmac.compare_digest(value.encode(),app.config['ADMIN_TOKEN'].encode())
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
    @app.before_request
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
    @app.after_request
    def headers(resp):
        resp.headers['X-Content-Type-Options']='nosniff'; resp.headers['Referrer-Policy']='no-referrer'; resp.headers['X-Frame-Options']='DENY'
        if request.path.startswith('/api/') and not request.path.startswith('/api/artwork/'): resp.headers['Cache-Control']='private, no-store'
        return resp
    @app.errorhandler(Exception)
    def errors(e):
        if isinstance(e,HTTPException): return jsonify(error=e.description),e.code
        if isinstance(e,KeyError): return jsonify(error=str(e.args[0])),404
        if isinstance(e,(FileNotFoundError,NotADirectoryError)): return jsonify(error='File or directory unavailable'),404
        if isinstance(e,online_lyrics.ProviderError): return jsonify(error=str(e)),502
        if isinstance(e,online_lyrics.SaveConflict): return jsonify(error=str(e)),409
        if isinstance(e,DuplicatePlaylistTrack): return jsonify(error=str(e),code='duplicate_playlist_track'),409
        if isinstance(e,(ValueError,TypeError)): return jsonify(error=str(e)),400
        if isinstance(e,PermissionError): return jsonify(error='Permission denied'),403
        app.logger.exception('Request failed'); return jsonify(error='Internal server error'),500
    def body():
        v=request.get_json()
        if not isinstance(v,dict): raise ValueError('JSON object required')
        return v
    def paging(maximum=500): return dict(limit=max(1,min(maximum,request.args.get('limit',100,type=int))),offset=max(0,request.args.get('offset',0,type=int)))
    @app.get('/api/session')
    def auth_status():
        state=browser_state()
        return jsonify(authenticated=bool(state),must_change_password=bool(state and state['must_change']),username=USERNAME if state else None)
    @app.post('/api/login')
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
    @app.post('/api/password')
    def change_password():
        payload=body()
        # Bound expensive password verification and serialize changes in this process.
        with login_lock:
            state=browser_state()
            if not state: abort(401,description='Authentication required')
            revision=credentials.change(payload.get('current_password'),payload.get('new_password'))
        start_session(revision)
        return jsonify(ok=True,authenticated=True,must_change_password=False,username=USERNAME)
    @app.post('/api/logout')
    def logout(): session.clear(); return jsonify(ok=True)
    @app.get('/api/settings')
    def settings(): return jsonify(lib.config())
    @app.put('/api/settings')
    def save_settings():
        if lib.scan_status()['running']: abort(409,description='Wait for current scan')
        return jsonify(lib.set_config(body()))
    @app.get('/api/stats')
    def stats(): return jsonify(lib.stats())
    @app.get('/api/home')
    def home(): return jsonify(Home(lib).read(request.args.get('period','30'),request.args.get('section',''),**paging(100)))
    @app.get('/api/events')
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
    @app.get('/api/scan')
    def scan_status(): return jsonify(lib.scan_status())
    @app.post('/api/scan')
    def scan():
        params=body()
        if not lib.start_scan(bool(params.get('force',False)),params.get('root'),params.get('folder')): abort(409,description='Scan already running')
        return jsonify(lib.scan_status()),202
    @app.get('/api/search')
    def global_search(): return jsonify(lib.global_search(request.args.get('q',''),request.args.get('type','all'),**paging()))
    @app.get('/api/genres')
    def genres():
        return jsonify(lib.genres(request.args.get('key'), request.args.get('scope','albums'), sort=request.args.get('sort',''), **paging()))
    @app.get('/api/albums')
    def albums(): return jsonify(lib.albums(request.args.get('q',''),sort=request.args.get('sort',''),favorite=request.args.get('favorite')=='1',**paging()))
    @app.put('/api/albums/<album_id>/favorite')
    def album_favorite(album_id): return jsonify(lib.collections.favorite_album(album_id,body().get('favorite')))
    @app.put('/api/albums/<album_id>/meta')
    def album_metadata(album_id):
        v=body()
        changes=v.get('links')
        if changes is not None and changes != {}:
            normalize=app.extensions.get('album_identifier_normalizer')
            if normalize is None:
                raise ValueError('无效平台商品关联')
            changes=normalize(changes)
        return jsonify(save_meta(lib,album_id,v.get('meta'),v.get('sources'),v.get('track_changes'),changes,clear_tracks=v.get('clear_tracks',False)))
    @app.get('/api/albums/<album_id>/track-meta')
    def album_track_metadata(album_id): return jsonify(album_tracks(lib,album_id))
    @app.get('/api/tracks')
    def tracks():
        return jsonify(lib.tracks(q=request.args.get('q',''),album=request.args.get('album',''),artist_id=request.args.get('artist_id',''),composer_id=request.args.get('composer_id',''),source=request.args.get('source',''),root=request.args.get('root',''),folder=request.args.get('folder'),favorite=request.args.get('favorite')=='1',sort=request.args.get('sort',''),**paging(1000)))
    @app.post('/api/tracks/artist-credits')
    def track_artist_credits(): return jsonify(lib.artist_credits(body().get('track_ids')))
    @app.post('/api/tracks/random')
    def random_tracks():
        p=body()
        return jsonify(lib.random_tracks(p.get('selection',{}),p.get('exclude',[]),p.get('recent',[]),p.get('limit',100)))
    @app.get('/api/tracks/unavailable')
    def unavailable_tracks(): return jsonify(lib.unavailable_tracks(request.args.get('q',''),personal=request.args.get('personal','all'),**paging(100)))
    @app.post('/api/tracks/unavailable/remove/preview')
    def removal_preview(): return jsonify(lib.removal_preview(body().get('ids')))
    @app.post('/api/tracks/unavailable/remove')
    def remove_unavailable():
        v=body(); return jsonify(lib.remove_unavailable(v.get('ids'),v.get('safe_only'),v.get('personal'),v.get('signature')))
    @app.get('/api/tracks/<id>/merge')
    def merge_preview(id): return jsonify(lib.merge_preview(id,request.args.get('target')))
    @app.post('/api/tracks/<id>/merge')
    def merge_tracks(id):
        v=body(); return jsonify(lib.merge_tracks(id,v.get('target'),v.get('offsets'),v.get('offset_choice'),v.get('metadata_choice'),v.get('metadata_preview'),v.get('signature'),v.get('album_choice'),v.get('album_metadata_choice'),v.get('discard_source_fields',False)))
    @app.get('/api/tracks/<id>')
    def track(id): return jsonify(lib.track(id,True))
    @app.get('/api/tracks/<id>/artist-cover')
    def track_artist_cover(id): return jsonify(cover=lib.artist_artwork.track_cover(id))
    @app.get('/api/tracks/<id>/related')
    def related_tracks(id): return jsonify(lib.related_tracks(id))
    @app.get('/api/artists')
    def artists(): return jsonify(lib.facets('artist',request.args.get('scope','primary'),q=request.args.get('q',''),pinned=request.args.get('pinned')=='1',sort=request.args.get('sort','')))
    @app.get('/api/composers')
    def composers(): return jsonify(lib.facets('composer',q=request.args.get('q',''),pinned=request.args.get('pinned')=='1',sort=request.args.get('sort','')))
    @app.get('/api/composers/<int:artist_id>')
    def composer_detail(artist_id): return jsonify(lib.artist_detail(artist_id,'composer'))
    @app.get('/api/artists/<int:artist_id>')
    def artist_detail(artist_id): return jsonify(lib.artist_detail(artist_id))
    @app.put('/api/artists/<int:artist_id>/aliases')
    def artist_aliases(artist_id):
        if lib.scan_status()['running']: abort(409,description='Wait for current scan')
        v=body(); return jsonify(lib.set_artist_aliases(artist_id,v.get('aliases'),v.get('confirmed_merges')))
    @app.put('/api/artists/<int:artist_id>/presentation')
    def artist_presentation(artist_id):
        return jsonify(lib.artist_artwork.set_presentation(artist_id,body()))
    @app.put('/api/artists/<int:artist_id>/pin')
    def artist_pin(artist_id):
        return jsonify(lib.artists.set_pin(artist_id,body().get('pinned')))
    @app.put('/api/composers/<int:artist_id>/pin')
    def composer_pin(artist_id):
        return jsonify(lib.artists.set_pin(artist_id,body().get('pinned'),role='composer'))
    @app.route('/api/artists/<int:artist>/avatar', methods=['GET','POST','DELETE'])
    def artist_avatar(artist):
        if request.method == 'POST':
            request.max_content_length = MAX_BYTES + 64 * 1024
            upload = request.files.get('image')
            if upload is None: raise ValueError('Image required')
            return jsonify(lib.artist_artwork.replace(artist, upload.stream.read(MAX_BYTES + 1), upload.filename))
        if request.method == 'DELETE':
            return jsonify(lib.artist_artwork.delete(artist))
        path, name = lib.artist_artwork.original(artist)
        return send_file(path, as_attachment=True, download_name=name, conditional=True, max_age=0)
    @app.get('/api/sources')
    def sources(): return jsonify(lib.facets('source'))
    @app.get('/api/folders/<root>')
    def folder(root): return jsonify(lib.folder(root,request.args.get('path',''),request.args.get('q','')))
    @app.post('/api/folders/operate')
    def folder_operate():
        try: return jsonify(manage_location(lib,body()))
        except RelocationRecoveryError as e:
            app.logger.exception('File relocation recovery incomplete')
            return jsonify(error=str(e)),500
        except (PermissionError,FileNotFoundError,NotADirectoryError): raise
        except OSError as e: return jsonify(error='文件操作失败：'+(e.strerror or str(e))),400
    @app.get('/api/quality-profiles')
    def quality_profiles(): return jsonify(**streams.capabilities(),settings=streams.config())
    @app.post('/api/stream/prepare')
    def prepare_stream():
        v=body(); return jsonify(streams.prepare(v.get('track_id'),v.get('quality','original'),not bool(v.get('prefetch',False))))
    @app.get('/api/stream/status/<key>')
    def stream_status(key): return jsonify(streams.status(key,lease=request.args.get('lease')=='1'))
    @app.get('/api/stream/cached/<key>')
    def cached_stream(key):
        p,mime=streams.cached(key)
        return send_file(p,mimetype=mime,conditional=True,etag=True,max_age=0)
    @app.get('/api/cache/audio')
    def cache_audio(): return jsonify(streams.stats())
    @app.delete('/api/cache/audio')
    def clear_audio(): return jsonify(streams.stats(clear=True))
    @app.get('/api/stream/<id>')
    @app.get('/api/download/<id>')
    def stream(id):
        t=lib.track(id)
        if not t['available']: abort(404,description='Track offline; scan library')
        p=lib.path(t)
        mime={'FLAC':'audio/flac','AAC':'audio/mp4' if p.suffix.lower() in ('.m4a','.mp4') else 'audio/aac','ALAC':'audio/mp4','MP3':'audio/mpeg','WAV':'audio/wav','OGG':'audio/ogg','OPUS':'audio/ogg'}.get(t['codec'],mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
        return send_file(p,mimetype=mime,conditional=True,etag=True,max_age=0,
                         as_attachment=request.path.startswith('/api/download/'),download_name=p.name)
    @app.get('/api/artwork/<key>')
    def artwork(key):
        if key.startswith(ARTIST_ARTWORK_PREFIX):
            p=lib.artist_artwork.preview_path(key)
        else:
            if len(key)!=64 or any(x not in '0123456789abcdef' for x in key): abort(404)
            p=lib.art/(key+'.jpg')
        if not p.is_file(): abort(404)
        resp=send_file(p,mimetype='image/jpeg',conditional=True,max_age=86400); resp.headers['Cache-Control']='private, no-cache' if key.startswith(ARTIST_ARTWORK_PREFIX) else 'private, max-age=86400'; return resp
    @app.get('/api/lyrics/<id>')
    def lyrics(id): return jsonify(resolve(lib,id))
    @app.put('/api/lyrics/<id>/offset')
    def lyrics_offset(id): return jsonify(save_lyric_offset(lib,id,body().get('offset_ms')))
    @app.get('/api/lyrics/<id>/online-context')
    def lyrics_context(id): return jsonify(online_lyrics.context(lib,id))
    @app.post('/api/lyrics/<id>/search')
    def lyrics_search(id):
        lib.track(id); return jsonify(items=online_lyrics.search(body().get('keyword')))
    @app.post('/api/lyrics/<id>/preview')
    def lyrics_preview(id):
        lib.track(id); return jsonify(dict(online_lyrics.fetch_preview(body().get('result')),offset_ms=lyric_offset(lib,id)))
    @app.post('/api/lyrics/<id>/check-update')
    def lyrics_update(id): return jsonify(online_lyrics.check_update(lib,id))
    @app.post('/api/lyrics/<id>/save')
    def lyrics_save(id):
        v=body(); return jsonify(online_lyrics.save(lib,id,v.get('text'),v.get('expected'),v.get('directory'),v.get('filename')))
    @app.get('/api/collection')
    def collection(): return jsonify(lib.collections.state())
    @app.put('/api/favorites/<id>')
    def favorite(id): return jsonify(lib.collections.favorite(id,body().get('favorite')))
    @app.post('/api/play-events')
    def play_event():
        v=body(); return jsonify(lib.collections.record(v.get('track_id'),v.get('session_id'),v.get('segments')))
    @app.get('/api/collection/export')
    def collection_export():
        return jsonify(export_collection(lib,request.args.get('target'),request.args.get('playlist_id',type=int),request.args.get('format'),request.args.get('sort','')))
    @app.post('/api/collection/import/preview')
    def collection_import_preview():
        request.max_content_length=MAX_FILE_BYTES+65536
        file=request.files.get('file')
        if file is None: raise ValueError('请选择导入文件')
        raw=file.read(MAX_FILE_BYTES+1)
        if len(raw)>MAX_FILE_BYTES: raise ValueError('导入文件不能超过 16 MiB')
        try: text=raw.decode('utf-8-sig')
        except UnicodeDecodeError: raise ValueError('导入文件必须使用 UTF-8 编码') from None
        return jsonify(preview_import(lib,text,request.form.get('format'),request.form.get('mode')))
    @app.post('/api/collection/import')
    def collection_import():
        v=body()
        return jsonify(lib.import_collection(v.get('target'),v.get('track_ids'),name=v.get('name'),playlist_id=v.get('playlist_id')))
    @app.get('/api/playlists')
    def playlists(): return jsonify(lib.playlists())
    @app.post('/api/playlists')
    def create_playlist(): return jsonify(lib.create_playlist(body().get('name',''))),201
    @app.get('/api/playlists/<int:id>')
    def playlist(id): return jsonify(lib.playlist(id))
    @app.patch('/api/playlists/<int:id>')
    def rename(id): lib.rename_playlist(id,body().get('name','')); return jsonify(lib.playlist(id))
    @app.delete('/api/playlists/<int:id>')
    def delete(id): lib.delete_playlist(id); return jsonify(ok=True)
    @app.post('/api/playlists/<int:id>/items')
    def add(id): lib.add_items(id,body().get('track_ids')); return jsonify(lib.playlist(id))
    @app.delete('/api/playlists/<int:id>/items')
    def remove_items(id): lib.remove_items(id,body().get('item_ids')); return jsonify(lib.playlist(id))
    @app.delete('/api/playlists/<int:id>/items/<int:item>')
    def remove(id,item): lib.remove_item(id,item); return jsonify(lib.playlist(id))
    @app.put('/api/playlists/<int:id>/order')
    def reorder(id): lib.reorder(id,body().get('item_ids')); return jsonify(lib.playlist(id))
    @app.get('/')
    @app.get('/<path:path>')
    def frontend(path=''):
        if path == 'api' or path.startswith('api/'): abort(404)
        dist=Path(app.config['DIST']).resolve(); p=(dist/path).resolve()
        if not p.is_relative_to(dist): abort(404)
        if path and p.is_file(): return send_file(p,conditional=True)
        # Do not return HTML for missing JS/CSS/images from an older build.
        if path.startswith('assets/') or Path(path).suffix: abort(404)
        if not (dist/'index.html').exists(): return 'Frontend not built. Run ./setup.sh',503
        return send_file(dist/'index.html',max_age=0)
    from .flac_manager.routes import blueprint
    app.register_blueprint(blueprint(lib))
    from .extensions.registry import register_extensions
    register_extensions(app, lib)
    install_offline_shell(app)
    return app
