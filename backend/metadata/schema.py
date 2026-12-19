"""Saved metadata overlay tables."""
METADATA_SCHEMA = f'''
CREATE TABLE IF NOT EXISTS track_meta(track_id TEXT PRIMARY KEY NOT NULL, meta TEXT NOT NULL, sources TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS album_meta(album_id TEXT PRIMARY KEY NOT NULL, meta TEXT NOT NULL, sources TEXT NOT NULL, identifiers TEXT NOT NULL DEFAULT '{{}}' CHECK(json_valid(identifiers) AND json_type(identifiers)='object'));
'''


def field_change_triggers(prefix, scope, field, invalidate):
    """Invalidate a projection when an entity's saved field changes."""
    table = f'{scope}_meta'
    statements = []
    for event, row in (('INSERT', 'NEW'), ('UPDATE', 'NEW'), ('DELETE', 'OLD')):
        when = ''
        if event == 'UPDATE':
            when = f" WHEN json_extract(OLD.meta,'$.{field}') IS NOT json_extract(NEW.meta,'$.{field}')"
        statements.append(f'''CREATE TRIGGER IF NOT EXISTS {prefix}_{table}_{event.lower()}
            AFTER {event} ON {table}{when} BEGIN {invalidate(f'{row}.{scope}_id')}; END;''')
    return '\n'.join(statements) + '\n'
