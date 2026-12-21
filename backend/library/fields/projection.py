"""Library read projections. Editing and acquisition use saved values separately."""
from backend.metadata.contract import keys, field
from .contract import RULES
from .dates import calendar_value, track_tag_date
from .values import MISSING


def album_details(album):
    meta = dict(album.saved['meta'])
    sources = dict(album.saved['sources'])
    for key in ('genre', 'release_date', 'release_year', 'record_label', 'copyright'):
        resolved = album.resolve('album.effective.' + key)
        if resolved is not MISSING:
            meta[key] = resolved.value
            sources[key] = resolved.source
    return {'meta': meta, 'sources': sources}


def track_details(track):
    effective = {name: track.get(name) for name in RULES if name.startswith('track.')}
    label = track.album.resolve('album.effective.record_label')
    credits = {
        'primary_artist': effective['track.effective.primary_artist'] or [],
        'composer': effective['track.effective.composer'] or [],
        'copyright': effective['track.effective.copyright'] or [],
        'record_label': [label.value] if label.value else [],
    }
    info = []
    for key in keys('track'):
        path = 'track.effective.' + key
        value = effective[path] if path in effective else track.get('track.saved.' + key)
        if value:
            info.append({'key': key, 'label': field('track', key)['label'],
                         'value': [value] if isinstance(value, str) else value})
    original = track_tag_date(track.tags) or calendar_value(track.get('track.date'))
    if original and any(row['key'] == 'release_date' and row['value'] == [original] for row in info):
        original = None
    return dict(credits=credits, record_label_origin=label.origin, metadata_info=info,
                effective=effective, original_date=original)
