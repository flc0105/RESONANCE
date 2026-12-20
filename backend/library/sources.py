"""Read-only source detection and native platform identities."""
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Mapping, Sequence
from urllib.parse import urlsplit

Fields = Mapping[str, Sequence[str]]
# Shared mora Vorbis identifiers used by source detection and metadata tools.
MORA_MARKER = '45b1d925-1448-5784-b4da-b89901050a13'
MORA_TRACK = 'be242671-3d48-5ac8-b762-7d2db4f584b8'
MORA_PRODUCT = '8e90f26b-372a-5c8c-bb05-1ec0f36ee60c'
MORA_ISRC = '93a74bea-ce97-5571-a56a-c5084dba9873'


def first(fields: Fields, key: str) -> str:
    values = fields.get(key.casefold(), ())
    return values[0] if values else ''


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate key in sources.json')
    return result


def _predicate(rule):
    if set(rule) != {'tag', 'op', 'value'} or not all(isinstance(v, str) and v for v in rule.values()):
        raise ValueError('Invalid source rule')
    value = rule['value']
    op = rule['op']
    if op == 'equals':
        return lambda text: text == value
    if op == 'starts_with':
        return lambda text: text.startswith(value)
    if op == 'contains':
        return lambda text: value in text
    if op == 'regex':
        return re.compile(value).fullmatch
    raise ValueError(f'Unknown source operation {op}')


class SourcePolicy:
    """The order of JSON keys determines priority. Match any value of a named tag."""
    def __init__(self, data):
        fallback = data['_fallback']
        self.unknown = fallback['label']
        self.directory = re.compile(fallback['directory']) if fallback['directory'] else None
        if (set(fallback) != {'label', 'directory'} or not isinstance(self.unknown, str)
                or not self.unknown.strip() or (self.directory and self.directory.groups != 1)):
            raise ValueError('Invalid source fallback')
        self.ids = {}
        self.rules = []
        for key, item in data.items():
            if key == '_fallback':
                continue
            if (not re.fullmatch(r'[a-z][a-z0-9_]*', key) or set(item) != {'label', 'match'}
                    or not isinstance(item['match'], list)):
                raise ValueError(f'Invalid source {key}')
            label = item['label']
            if (not isinstance(label, str) or not label.strip() or label.casefold() in self.ids
                    or label.casefold() == self.unknown.casefold()):
                raise ValueError(f'Invalid or duplicate source label {key}')
            self.ids[label.casefold()] = key
            for rule in item['match']:
                match = _predicate(rule)
                self.rules.append((rule['tag'].casefold(), match, label))
        self.version = hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()[:16]

    def detect(self, fields, relative_path):
        for tag, predicate, label in self.rules:
            if any(predicate(value) for value in fields.get(tag, ())):
                return label
        if self.directory:
            for part in reversed(PurePosixPath(relative_path).parts[:-1]):
                if match := self.directory.search(part):
                    return match[1]
        return self.unknown


POLICY = SourcePolicy(json.loads((Path(__file__).resolve().parents[2] / 'contracts/sources.json')
                                .read_text(encoding='utf-8'), object_pairs_hook=_unique))


def detect_source(fields: Fields, relative_path: str) -> str:
    return POLICY.detect(fields, relative_path)


def source_id(label):
    return POLICY.ids.get((label or '').casefold())


def tag_source_id(fields):
    return source_id(detect_source(fields, ''))


def source_group(label):
    # Preserve existing album identities for files without any source evidence.
    return '' if label == POLICY.unknown else label


def mora_track_identity(material):
    """Native mora track materialNo; distPartNo can change or be shared across formats."""
    return str(material) if re.fullmatch(r'[0-9]+', str(material)) else ''


def mora_local_track_id(tags: Fields) -> str:
    def unique(key):
        values = set(tags.get(key, ()))
        return next(iter(values)) if len(values) == 1 else ''
    if tag_source_id(tags) != 'mora':
        return ''
    # Exact native product matching requires unambiguous identity evidence.
    if len(set(tags.get(MORA_MARKER, ()))) > 1:
        return ''
    return mora_track_identity(unique(MORA_TRACK))


def qobuz_link_target(value: str) -> str | None:
    """Extract the album identity segment from a native Qobuz link."""
    u = urlsplit(value)
    if (u.scheme != 'https' or u.netloc not in ('play.qobuz.com','open.qobuz.com','www.qobuz.com','qobuz.com')
            or '/album/' not in u.path):
        return None
    return u.path.rstrip('/').rsplit('/', 1)[-1]


def qobuz_native_id(value) -> str:
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value) else ''


def qobuz_tag_id(fields: Fields) -> str | None:
    comments=set()
    for value in fields.get('comment', []):
        if isinstance(value,str) and value.startswith('https://'):
            try:
                if identity := qobuz_native_id(qobuz_link_target(value.strip())):
                    comments.add(identity)
            except ValueError: pass
    albumids=set(fields.get('albumid', [])) - {''}
    return next(iter(comments)) if len(comments)==1 and (not albumids or comments==albumids) else None

RELEASE_TAGS = (('catalogs', MORA_PRODUCT), ('trackIds', MORA_TRACK))
RELEASE_LINKS = (('qobuzId', qobuz_tag_id),)


def release_identities(fields: Fields, *, first_tag_only=False):
    """Original identifiers are independent of source labels and classification."""
    tags = {}
    for name, key in RELEASE_TAGS:
        values = fields.get(key, ())
        tags[name] = {v for v in (values[:1] if first_tag_only else values) if v}
    return tags, {name: read(fields) for name, read in RELEASE_LINKS}
