"""Albums HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import paging


def create_blueprint(service):
    bp = Blueprint('albums', __name__)

    @bp.get('/api/albums')
    def albums(): return jsonify(service.albums(request.args.get('q',''),sort=request.args.get('sort',''),favorite=request.args.get('favorite')=='1',**paging()))

    return bp
