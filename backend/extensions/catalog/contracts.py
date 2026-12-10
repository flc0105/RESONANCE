"""Catalog wire values shared by its Python and browser consumers."""
import json
from enum import Enum
from pathlib import Path

_CONTRACT = json.loads((Path(__file__).resolve().parents[3] / 'contracts/catalog.json').read_text(encoding='utf-8'))

class FieldStatus(str, Enum):
    AVAILABLE = _CONTRACT['fieldStatus']['AVAILABLE']
    MISSING = _CONTRACT['fieldStatus']['MISSING']
    UNSUPPORTED = _CONTRACT['fieldStatus']['UNSUPPORTED']
    UNAVAILABLE = _CONTRACT['fieldStatus']['UNAVAILABLE']

ProductMatch = Enum('ProductMatch', _CONTRACT['productMatch'], type=str)

MetadataAction = Enum('MetadataAction', _CONTRACT['actions'], type=str)
