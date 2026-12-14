"""Shared listening policy; seconds refer to accumulated advancing media time."""
import json
from pathlib import Path

_POLICY = json.loads((Path(__file__).resolve().parents[3] / 'contracts/listening.json').read_text(encoding='utf-8'))
MINIMUM_HISTORY_SECONDS = _POLICY['minimumHistorySeconds']
PLAY_COUNT_SECONDS = _POLICY['playCountSeconds']
SHORT_TRACK_COMPLETION_RATIO = _POLICY['shortTrackCompletionRatio']

REPORT_BATCH_SECONDS = _POLICY['reportBatchSeconds']
