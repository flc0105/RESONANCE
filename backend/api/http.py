"""Application-wide HTTP parsing, headers and error responses."""
from flask import request, jsonify
from werkzeug.exceptions import HTTPException
from backend.collections.errors import DuplicatePlaylistTrack


def body():
    v=request.get_json()
    if not isinstance(v,dict): raise ValueError('JSON object required')
    return v

def paging(maximum=500): return dict(limit=max(1,min(maximum,request.args.get('limit',100,type=int))),offset=max(0,request.args.get('offset',0,type=int)))


def install_http_handlers(app):
    @app.after_request
    def headers(resp):
        resp.headers['X-Content-Type-Options']='nosniff'; resp.headers['Referrer-Policy']='no-referrer'; resp.headers['X-Frame-Options']='DENY'
        if request.path.startswith('/api/') and not request.path.startswith('/api/artwork/'): resp.headers['Cache-Control']='private, no-store'
        return resp

    @app.errorhandler(Exception)
    def errors(e):
        if isinstance(e,HTTPException): return jsonify(error=e.description),e.code
        if isinstance(e,KeyError): return jsonify(error=str(e.args[0])),404
        if isinstance(e,(FileNotFoundError,NotADirectoryError)): return jsonify(error='File or directory unavailable',code='resource_unavailable'),404
        if isinstance(e,DuplicatePlaylistTrack): return jsonify(error=str(e),code='duplicate_playlist_track'),409
        if isinstance(e,(ValueError,TypeError)): return jsonify(error=str(e)),400
        if isinstance(e,PermissionError): return jsonify(error='Permission denied'),403
        app.logger.exception('Request failed'); return jsonify(error='Internal server error'),500
