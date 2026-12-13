"""Shared policy for files relative to a configured music/lyrics root."""
from pathlib import Path


def hidden_media_path(relative):
    """Ignore dot-prefixed entries, including AppleDouble and hidden directories."""
    return any(part.startswith('.') and part not in ('.', '..') for part in Path(relative).parts)


def safe_path(root, rel):
    base = Path(root).resolve(strict=True)
    rel = Path(rel)
    if rel.is_absolute() or '..' in rel.parts or hidden_media_path(rel): raise ValueError('Invalid path')
    p = (base / rel).resolve(strict=True)
    if not p.is_relative_to(base): raise ValueError('Path outside library')
    if hidden_media_path(p.relative_to(base)): raise ValueError('Invalid path')
    return p

