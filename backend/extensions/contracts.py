"""Common extension action identifiers (no Catalog or Provider dependency)."""
import json
from enum import Enum
from pathlib import Path

_CONTRACT = json.loads((Path(__file__).resolve().parents[2] / 'contracts/extensions.json').read_text(encoding='utf-8'))
SettingsAction = Enum('SettingsAction', _CONTRACT['settingsActions'], type=str)
