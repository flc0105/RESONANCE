"""Genres HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import paging


def create_blueprint(discovery_service):
    bp = Blueprint('genres', __name__)

    @bp.get('/api/genres')
    def genres():
        return jsonify(discovery_service.genres(request.args.get('key'), request.args.get('scope','albums'), sort=request.args.get('sort',''), **paging()))

    return bp
