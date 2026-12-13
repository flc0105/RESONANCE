"""Canonical library text keys."""
import unicodedata


def norm(s): return unicodedata.normalize('NFC', str(s)).casefold()

