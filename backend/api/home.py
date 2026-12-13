"""Home HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import paging
from backend.library.home import Home


def create_blueprint(lib):
    bp = Blueprint('home', __name__)

    @bp.get('/api/home')
    def home(): return jsonify(Home(lib).read(request.args.get('period','30'),request.args.get('section',''),**paging(100)))

    return bp
