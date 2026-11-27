"""Single local administrator. No registration, no reversible passwords."""
import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

USERNAME = 'admin'
ITERATIONS = 600_000
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 1024


def _password_bytes(value):
    if not isinstance(value, str) or len(value) > MAX_PASSWORD_BYTES:
        return None
    try:
        encoded = value.encode('utf-8')
    except UnicodeError:
        return None
    return encoded if len(encoded) <= MAX_PASSWORD_BYTES else None


def password_hash(password):
    value = _password_bytes(password)
    if value is None:
        raise ValueError('Invalid password')
    salt = secrets.token_bytes(32)
    digest = hashlib.pbkdf2_hmac('sha256', value, salt, ITERATIONS)
    return f'pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}'


def verify_password(password, encoded):
    value = _password_bytes(password)
    if value is None:
        return False
    try:
        algorithm, rounds, salt, digest = encoded.split('$')
        if algorithm != 'pbkdf2_sha256' or not 100_000 <= int(rounds) <= 2_000_000:
            return False
        candidate = hashlib.pbkdf2_hmac('sha256', value, bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(candidate, bytes.fromhex(digest))
    except (ValueError, TypeError, AttributeError):
        return False


class AuthStore:
    def __init__(self, data_dir):
        self.path = Path(data_dir) / 'auth.sqlite3'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Do not put the hash in the music-library settings returned by the API.
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if self.path.is_symlink() or not self.path.is_file():
                raise RuntimeError('Invalid authentication database path')
        else:
            os.close(fd)
        os.chmod(self.path, 0o600)
        initial = None
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('''CREATE TABLE IF NOT EXISTS administrator(
                id INTEGER PRIMARY KEY CHECK(id=1), password_hash TEXT NOT NULL,
                revision TEXT NOT NULL, must_change INTEGER NOT NULL CHECK(must_change IN(0,1)))''')
            if conn.execute('SELECT 1 FROM administrator WHERE id=1').fetchone() is None:
                initial = secrets.token_urlsafe(24)
                conn.execute('INSERT INTO administrator VALUES(1,?,?,1)',
                             (password_hash(initial), secrets.token_hex(32)))
        if initial is not None:
            print('[RESONANCE] First-start administrator credentials (shown once):', flush=True)
            print(f'[RESONANCE] Username: {USERNAME}', flush=True)
            print(f'[RESONANCE] Initial password: {initial}', flush=True)
            print('[RESONANCE] Change this password on first login. Keep this startup log private.', flush=True)

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def state(self):
        with self.db() as conn:
            row = conn.execute('SELECT password_hash, revision, must_change FROM administrator WHERE id=1').fetchone()
        if row is None:
            raise RuntimeError('Administrator credentials missing; restart server')
        return dict(row)

    def change(self, current, new):
        if _password_bytes(new) is None or len(new) < MIN_PASSWORD_LENGTH:
            raise ValueError(f'New password must have at least {MIN_PASSWORD_LENGTH} characters and at most {MAX_PASSWORD_BYTES} UTF-8 bytes')
        state = self.state()
        if not verify_password(current, state['password_hash']):
            raise ValueError('Current password is incorrect')
        if new == current:
            raise ValueError('Choose a different password')
        revision = secrets.token_hex(32)
        digest = password_hash(new)
        with self.db() as conn:
            updated = conn.execute('UPDATE administrator SET password_hash=?, revision=?, must_change=0 WHERE id=1 AND revision=?',
                                   (digest, revision, state['revision']))
            if updated.rowcount != 1:
                raise ValueError('Password changed in another session; sign in again')
        return revision
