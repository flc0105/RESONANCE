"""Shared listening policy; seconds refer to accumulated advancing media time."""
import json
import re
from pathlib import Path

_POLICY = json.loads((Path(__file__).resolve().parents[3] / 'contracts/listening.json').read_text(encoding='utf-8'))
MINIMUM_HISTORY_SECONDS = _POLICY['minimumHistorySeconds']
PLAY_COUNT_SECONDS = _POLICY['playCountSeconds']
SHORT_TRACK_COMPLETION_RATIO = _POLICY['shortTrackCompletionRatio']

REPORT_BATCH_SECONDS = _POLICY['reportBatchSeconds']


def counted_event_sql(alias='e'):
    """SQL predicate for a session that contributes to play-count statistics."""
    if not isinstance(alias, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', alias):
        raise ValueError('Invalid play-event SQL alias')
    return f'{alias}.counted_at IS NOT NULL'


def qualified_history_event_sql(alias='e'):
    """Include counted sessions and sessions that reached the history threshold."""
    if not isinstance(alias, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', alias):
        raise ValueError('Invalid play-event SQL alias')
    return f'({counted_event_sql(alias)} OR {alias}.listened >= {float(MINIMUM_HISTORY_SECONDS)})'
