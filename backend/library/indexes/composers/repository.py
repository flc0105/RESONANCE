"""Derived index queries and writes on the caller connection."""
def dirty(c):
    return c.execute('SELECT 1 FROM composer_dirty')


def performer_identities(c):
    # Global identity resolution must not change when a music library is disabled.
    return c.execute('SELECT artist_id FROM track_artists UNION SELECT artist_id FROM primary_track_artists')


def identities(c):
    return c.execute('SELECT id,name FROM artists ORDER BY id')


def clear_memberships(c):
    return c.execute('DELETE FROM track_composers')


def track_cursor(c):
    # Keep global memberships for hidden records; artist query repositories apply visibility.
    return c.execute('SELECT id,tags,codec FROM tracks WHERE available=1 ORDER BY id')


def insert_memberships(c, memberships):
    c.executemany('INSERT INTO track_composers(artist_id,track_id) VALUES(?,?) ON CONFLICT DO NOTHING', memberships)


def clear_dirty(c):
    return c.execute('DELETE FROM composer_dirty')


def invalidate(c):
    c.execute('INSERT INTO composer_dirty VALUES(1) ON CONFLICT(id) DO NOTHING')

