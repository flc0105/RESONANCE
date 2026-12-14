"""Streaming HTTP endpoints."""
from flask import Blueprint, request, jsonify, abort, send_file
from backend.api.http import body
import mimetypes
from backend.media.audio_formats import codec_classifications


def create_blueprint(tracks_service, settings_service, streams):
    bp = Blueprint('streaming', __name__)

    @bp.get('/api/playback/codec-diagnostics')
    def codec_diagnostics():
        response = jsonify(codecs=codec_classifications())
        response.headers['Cache-Control'] = 'no-store'
        return response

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

    @bp.get('/api/stream/<id>')
    @bp.get('/api/download/<id>')
    def stream(id):
        t=tracks_service.track(id)
        if not t['available']: abort(404,description='Track offline; scan library')
        p=settings_service.path(t)
        mime={'FLAC':'audio/flac','AAC':'audio/mp4' if p.suffix.lower() in ('.m4a','.mp4') else 'audio/aac','ALAC':'audio/mp4','MP3':'audio/mpeg','WAV':'audio/wav','OGG':'audio/ogg','OPUS':'audio/ogg'}.get(t['codec'],mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
        return send_file(p,mimetype=mime,conditional=True,etag=True,max_age=0,
                         as_attachment=request.path.startswith('/api/download/'),download_name=p.name)

    return bp
