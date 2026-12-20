"""Carry album metadata and favorites across source-policy rescans."""
from collections import defaultdict
from backend.collections.favorites import repository as favorites
from backend.metadata.album import relocate_meta
from backend.metadata.repository import identifiers_for
from backend.library.tracks.repository import album_exists
from . import repository


def record(c, old, tid):
    if old:
        repository.remember_source_move(c, old, tid)


def finish(c):
    c.execute('BEGIN IMMEDIATE')
    changes = defaultdict(set)
    for old, target in repository.source_moves(c):
        if target:
            changes[old].add(target)
    for old, targets in changes.items():
        if album_exists(c, old):
            continue
        if len(targets) != 1:
            yield f'音源重判后专辑拆分，保留原专辑资料：{old}'
            continue
        target = next(iter(targets))
        links, other = identifiers_for(c, old), identifiers_for(c, target)
        if any(links[k] != other[k] for k in links.keys() & other.keys()):
            yield f'音源重判后商品关联冲突，保留原专辑资料：{old}'
            continue
        try:
            moves = relocate_meta(c, {old:targets})
        except ValueError as exc:
            yield f'音源重判后保留原专辑资料：{old}，{exc}'
            continue
        favorites.transfer_album_favorites(c,moves)
        repository.forget_source_move(c,old)
