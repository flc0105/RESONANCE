"""Home HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import paging


def create_blueprint(lib):
    bp = Blueprint('home', __name__)

    @bp.get('/api/home')
    def home(): return jsonify(lib.home.read(request.args.get('period','30'),request.args.get('section',''),**paging(100)))

    return bp
