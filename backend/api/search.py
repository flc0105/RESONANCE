"""Search HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import paging


def create_blueprint(lib):
    bp = Blueprint('search', __name__)

    @bp.get('/api/search')
    def global_search(): return jsonify(lib.discovery.global_search(request.args.get('q',''),request.args.get('type','all'),**paging()))

    return bp
