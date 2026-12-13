"""Administrator persistence; no credential generation or transaction ownership."""
def exists(c):
    return c.execute('SELECT 1 FROM administrator WHERE id=1').fetchone()


def insert(c, digest, revision):
    return c.execute('INSERT INTO administrator VALUES(1,?,?,1)',
                             (digest, revision))


def state(c):
    return c.execute('SELECT password_hash, revision, must_change FROM administrator WHERE id=1').fetchone()


def change(c, digest, revision, expected_revision):
    return c.execute('UPDATE administrator SET password_hash=?, revision=?, must_change=0 WHERE id=1 AND revision=?',
                                   (digest, revision, expected_revision)).rowcount
