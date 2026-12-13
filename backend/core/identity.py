"""Stable library identities."""
import hashlib
import json


def ident(*parts): return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:32]

