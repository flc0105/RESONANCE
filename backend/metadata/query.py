"""Composable SQLite relations for declared saved metadata."""
import json
from backend.metadata.contract import field_type, keys


def saved_field(scope, key):
    """Return a SQL relation (entity_id, value, type), empty for absent fields."""
    if key not in keys(scope):
        return 'SELECT NULL AS entity_id, NULL AS value, NULL AS type WHERE 0'
    # scope and key are validated by the server-owned field contract.
    return f"""SELECT m.{scope}_id AS entity_id, f.value, f.type
        FROM {scope}_meta m JOIN json_each(m.meta) f ON f.key='{key}'"""


def projected_input(scope, key, value):
    """Convert a single saved_field result into a value-only input for field resolution."""
    meta = {}
    if value is not None and key in keys(scope):
        meta[key] = json.loads(value) if scope == 'track' or field_type(scope, key) == 'genre' else value
    return {'meta': meta, 'sources': {}}


def members(scope, key):
    sql = saved_field(scope, key)
    kind = field_type(scope, key)
    if kind == 'credits':
        return f"""SELECT entity_id, roles.key AS role, names.value, names.type FROM ({sql}) f
          JOIN json_each(CASE WHEN f.type='object' THEN f.value ELSE '{{}}' END) roles
          JOIN json_each(CASE WHEN roles.type='array' THEN roles.value ELSE '[]' END) names"""
    if scope == 'track' or kind == 'genre':
        return f"""SELECT entity_id, names.value, names.type FROM ({sql}) f
          JOIN json_each(CASE WHEN f.type='array' THEN f.value ELSE '[]' END) names"""
    return sql


def credit_members():
    if field_type('track', 'credits') != 'credits':
        return 'SELECT NULL AS entity_id, NULL AS role, NULL AS value, NULL AS type WHERE 0'
    return members('track', 'credits')
