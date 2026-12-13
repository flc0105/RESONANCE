"""User lyric offsets, with no independent transaction ownership."""


def offset_row(c, track_id):
    return c.execute('SELECT offset_ms FROM lyric_offsets WHERE track_id=?', (track_id,)).fetchone()


def upsert_offset(c, track_id, offset_ms):
    c.execute('INSERT INTO lyric_offsets(track_id,offset_ms) VALUES(?,?) '
              'ON CONFLICT(track_id) DO UPDATE SET offset_ms=excluded.offset_ms', (track_id, offset_ms))


def delete_offset(c, track_id):
    c.execute('DELETE FROM lyric_offsets WHERE track_id=?', (track_id,))


def transfer_offset(c, source, target, offset):
    c.execute('DELETE FROM lyric_offsets WHERE track_id IN (?,?)',(source,target))
    if offset is not None: c.execute('INSERT INTO lyric_offsets(track_id,offset_ms) VALUES(?,?)',(target,offset))
