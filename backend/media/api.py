"""Media HTTP endpoints."""
import mimetypes
from flask import Blueprint, request, jsonify, abort, send_file
from backend.web.http import body
from backend.media.artist_artwork import PREFIX as ARTIST_ARTWORK_PREFIX
from backend.media.lyrics import resolve, save_lyric_offset
from backend.media.waveform import WaveformBusy


def create_blueprint(lib, streams, waveforms):
    bp = Blueprint('media', __name__)

    @bp.get('/api/quality-profiles')
    def quality_profiles(): return jsonify(**streams.capabilities(),settings=streams.config())

    @bp.post('/api/stream/prepare')
    def prepare_stream():
        v=body(); return jsonify(streams.prepare(v.get('track_id'),v.get('quality','original'),not bool(v.get('prefetch',False))))

    @bp.get('/api/stream/status/<key>')
    def stream_status(key): return jsonify(streams.status(key,lease=request.args.get('lease')=='1'))

    @bp.get('/api/stream/cached/<key>')
    def cached_stream(key):
        p,mime=streams.cached(key)
        return send_file(p,mimetype=mime,conditional=True,etag=True,max_age=0)

    @bp.get('/api/cache/audio')
    def cache_audio(): return jsonify(streams.stats())

    @bp.delete('/api/cache/audio')
    def clear_audio(): return jsonify(streams.stats(clear=True))

    @bp.get('/api/waveform/<id>')
    def waveform(id):
        try: return jsonify(levels=waveforms.get(id))
        except WaveformBusy: return jsonify(error='波形分析繁忙'),503

    @bp.get('/api/stream/<id>')
    @bp.get('/api/download/<id>')
    def stream(id):
        t=lib.queries.track(id)
        if not t['available']: abort(404,description='Track offline; scan library')
        p=lib.settings.path(t)
        mime={'FLAC':'audio/flac','AAC':'audio/mp4' if p.suffix.lower() in ('.m4a','.mp4') else 'audio/aac','ALAC':'audio/mp4','MP3':'audio/mpeg','WAV':'audio/wav','OGG':'audio/ogg','OPUS':'audio/ogg'}.get(t['codec'],mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
        return send_file(p,mimetype=mime,conditional=True,etag=True,max_age=0,
                         as_attachment=request.path.startswith('/api/download/'),download_name=p.name)

    @bp.get('/api/artwork/<key>')
    def artwork(key):
        if key.startswith(ARTIST_ARTWORK_PREFIX):
            p=lib.artist_artwork.preview_path(key)
        else:
            if len(key)!=64 or any(x not in '0123456789abcdef' for x in key): abort(404)
            p=lib.art/(key+'.jpg')
        if not p.is_file(): abort(404)
        resp=send_file(p,mimetype='image/jpeg',conditional=True,max_age=86400); resp.headers['Cache-Control']='private, no-cache' if key.startswith(ARTIST_ARTWORK_PREFIX) else 'private, max-age=86400'; return resp

    @bp.get('/api/lyrics/<id>')
    def lyrics(id): return jsonify(resolve(lib,id))

    @bp.put('/api/lyrics/<id>/offset')
    def lyrics_offset(id): return jsonify(save_lyric_offset(lib,id,body().get('offset_ms')))

    return bp
