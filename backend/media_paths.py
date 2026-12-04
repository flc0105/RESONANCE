"""Shared policy for files relative to a configured music/lyrics root."""
from pathlib import Path


def hidden_media_path(relative):
    """Ignore dot-prefixed entries, including AppleDouble and hidden directories."""
    return any(part.startswith('.') and part not in ('.', '..') for part in Path(relative).parts)
