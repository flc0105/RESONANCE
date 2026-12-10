from ..qobuz_provider.client import album_id as qobuz_album_id


def qobuz_tag_id(fields):
    comments=set()
    for value in fields.get('comment', []):
        if isinstance(value,str) and value.startswith('https://'):
            try: comments.add(qobuz_album_id(value))
            except ValueError: pass
    albumids=set(fields.get('albumid', [])) - {''}
    return next(iter(comments)) if len(comments)==1 and (not albumids or comments==albumids) else None

