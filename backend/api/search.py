"""Search HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import paging


def create_blueprint(discovery_service):
    bp = Blueprint('search', __name__)

    @bp.get('/api/search')
    def global_search(): return jsonify(discovery_service.global_search(request.args.get('q',''),request.args.get('type','all'),**paging()))

    return bp
