"""Home HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import paging


def create_blueprint(home_service):
    bp = Blueprint('home', __name__)

    @bp.get('/api/home')
    def home():
        def flag(name, default):
            value = request.args.get(name, default)
            if value not in ('0','1'):
                raise ValueError('Invalid home option')
            return value == '1'
        return jsonify(home_service.read(request.args.get('period','30'),request.args.get('section',''),
            **paging(100), shelves=tuple(request.args['shelves'].split(',')) if request.args.get('shelves') else (), rankings=flag('rankings','1'), summary=flag('summary',request.args.get('rankings','1')),
            rank_keys=tuple(filter(None, request.args['rank_keys'].split(','))) if 'rank_keys' in request.args else None,
            calendar=flag('calendar','0'), sources=flag('sources','0'), audioSpecs=flag('audioSpecs','0'), composers=flag('composers','0'),
            timezone=request.args.get('timezone','UTC')))

    return bp
