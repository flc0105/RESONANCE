"""Metadata browse HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import paging


def create_blueprint(discovery):
    bp = Blueprint('browse', __name__)

    @bp.get('/api/browse/fields')
    def fields():
        return jsonify(discovery.browse_fields())

    @bp.get('/api/browse/values')
    def values():
        return jsonify(discovery.browse_values(request.args.get('field')))

    @bp.get('/api/browse/results')
    def results():
        return jsonify(discovery.browse_results(request.args.get('field'), request.args.get('value'),
            request.args.get('scope', 'albums'), sort=request.args.get('sort', ''), **paging()))

    return bp
