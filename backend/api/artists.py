"""Artists HTTP endpoints."""
from flask import Blueprint, request, jsonify, abort, send_file
from backend.api.http import body
from backend.media.artist_artwork import MAX_BYTES


def create_blueprint(lib):
    bp = Blueprint('artists', __name__)

    @bp.post('/api/tracks/artist-credits')
    def track_artist_credits(): return jsonify(lib.tracks.artist_credits(body().get('track_ids')))

    @bp.get('/api/tracks/<id>/artist-cover')
    def track_artist_cover(id): return jsonify(cover=lib.artist_artwork.track_cover(id))

    @bp.get('/api/artists')
    def artists(): return jsonify(lib.artist_queries.facets('artist',request.args.get('scope','primary'),q=request.args.get('q',''),pinned=request.args.get('pinned')=='1',sort=request.args.get('sort','')))

    @bp.get('/api/composers')
    def composers(): return jsonify(lib.artist_queries.facets('composer',q=request.args.get('q',''),pinned=request.args.get('pinned')=='1',sort=request.args.get('sort','')))

    @bp.get('/api/composers/<int:artist_id>')
    def composer_detail(artist_id): return jsonify(lib.artist_queries.artist_detail(artist_id,'composer'))

    @bp.get('/api/artists/<int:artist_id>')
    def artist_detail(artist_id): return jsonify(lib.artist_queries.artist_detail(artist_id))

    @bp.put('/api/artists/<int:artist_id>/aliases')
    def artist_aliases(artist_id):
        if lib.scanner.scan_status()['running']: abort(409,description='Wait for current scan')
        v=body(); return jsonify(lib.settings.set_artist_aliases(artist_id,v.get('aliases'),v.get('confirmed_merges')))

    @bp.put('/api/artists/<int:artist_id>/presentation')
    def artist_presentation(artist_id):
        return jsonify(lib.artist_artwork.set_presentation(artist_id,body()))

    @bp.put('/api/artists/<int:artist_id>/pin')
    def artist_pin(artist_id):
        return jsonify(lib.artists.set_pin(artist_id,body().get('pinned')))

    @bp.put('/api/composers/<int:artist_id>/pin')
    def composer_pin(artist_id):
        return jsonify(lib.artists.set_pin(artist_id,body().get('pinned'),role='composer'))

    @bp.route('/api/artists/<int:artist>/avatar', methods=['GET','POST','DELETE'])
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

    return bp
