"""Home HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import paging


def _flag(name, default=False):
    value = request.args.get(name)
    if value is None:
        return default
    if value not in ('0', '1'):
        raise ValueError('Invalid home option')
    return value == '1'


def create_blueprint(home_service):
    bp = Blueprint('home', __name__)

    @bp.get('/api/home')
    def home():
        args = request.args
        shelves = args.get('shelves')
        rank_keys = args.get('rank_keys')
        rankings = _flag('rankings', True)

        result = home_service.read(
            period=args.get('period', '30'),
            section=args.get('section', ''),
            **paging(100),
            shelves=tuple(shelves.split(',')) if shelves else (),
            rankings=rankings,
            summary=_flag('summary', rankings),
            rank_keys=tuple(filter(None, rank_keys.split(','))) if rank_keys is not None else None,
            calendar=_flag('calendar'),
            calendar_range=args.get('calendar_range', 'rolling'),
            sources=_flag('sources'),
            audioSpecs=_flag('audioSpecs'),
            libraryGenres=_flag('libraryGenres'),
            composers=_flag('composers'),
            timezone=args.get('timezone', 'UTC'),
        )
        return jsonify(result)

    return bp
