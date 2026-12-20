"""Library read contract. Saved fields follow the live metadata declarations."""
import json
from pathlib import Path
from backend.metadata.contract import keys

# Each target accepts only compatible inputs. The JSON determines their precedence.
_INPUTS = {
    'track.effective.primary_artist': {'track.tag.albumartist', 'track.tag.album artist'},
    'album.effective.record_label': {'album.saved.record_label', 'album.tracks.label', 'album.tracks.organization'},
    'album.effective.copyright': {'album.saved.copyright', 'album.tracks.copyright'},

    'album.effective.release_date': {'album.saved.release_date', 'album.tracks.release_date'},
    'album.effective.release_year': {'album.effective.release_date'},
    'album.effective.genre': {'album.saved.genre', 'album.tracks.genre'},
    'track.effective.composer': {'track.saved.credits.Composer', 'track.tag.composer'},
    'track.effective.genre': {'track.saved.genre', 'track.tag.genre', 'album.effective.genre'},
    'track.effective.isrc': {'track.saved.isrc', 'track.tag.isrc'},
    'track.effective.release_date': {'track.saved.release_date', 'track.tag.date', 'track.date'},
    'track.effective.release_year': {'track.effective.release_date'},
    'track.effective.copyright': {'track.saved.copyright', 'album.saved.copyright', 'track.tag.copyright'},
}


def read_rules(path):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('Duplicate library field')
        return result

    data = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)
    if not isinstance(data, dict) or data.keys() != _INPUTS.keys():
        raise ValueError('Invalid effective field contract')
    for name, chain in data.items():
        if (not isinstance(chain, list) or not chain
                or any(not isinstance(key, str) or key not in _INPUTS[name] for key in chain)
                or len(set(chain)) != len(chain)):
            raise ValueError(f'Invalid inputs for {name}')
    return {name: tuple(chain) for name, chain in data.items()}


RULES = read_rules(Path(__file__).resolve().parents[3] / 'contracts/fields.json')
SAVED = {f'{scope}.saved.{key}': (scope, key) for scope in ('album', 'track') for key in keys(scope)}
FACTS = {
    'track.added_at': 'added_at', 'track.file.modified_at': 'mtime',
    'track.id': 'id', 'track.title': 'title', 'track.artist': 'artist',
    'track.album_id': 'album_id', 'track.album': 'album', 'track.albumartist': 'albumartist',
    'track.library_id': 'library_id', 'track.source': 'source', 'track.date': 'date',
    'track.file.relative_path': 'rel', 'track.file.size': 'size',
    'track.audio.codec': 'codec', 'track.audio.bit_depth': 'bits',
    'track.audio.sample_rate_hz': 'rate', 'track.audio.channels': 'channels',
    'track.audio.bitrate': 'bitrate', 'track.duration': 'duration',
    'track.disc': 'disc', 'track.number': 'track', 'track.available': 'available',
}


def audio_spec(bits, rate):
    if type(bits) is int and bits > 0 and type(rate) is int and rate > 0:
        return bits, rate


def spec_label(bits, rate):
    if audio_spec(bits, rate):
        return f'{bits}bit/{(rate / 1000):.3f}'.rstrip('0').rstrip('.') + 'kHz'


ALBUM_COLUMNS = {'album.id':'album_id', 'album.title':'album', 'album.artist':'albumartist',
                 'album.library_id':'library_id', 'album.source':'source'}
ALBUM_FACTS = set(ALBUM_COLUMNS) | {'album.track_count', 'album.disc_count', 'album.duration',
    'album.added_at', 'album.first_added_at', 'album.audio.specs', 'album.audio.codecs'}
TRACK_FACTS = set(FACTS) | {'track.file.extension','track.file.directory','track.file.name',
                            'track.source_id','track.audio.spec'}


def credit_role(path):
    prefix = 'track.saved.credits'
    if path.startswith(prefix + '.'):
        role = path[len(prefix)+1:]
        return role if role.isidentifier() else None
    if path.startswith(prefix + '[') and path.endswith(']'):
        try:
            role = json.loads(path[len(prefix)+1:-1])
        except ValueError:
            return None
        return role if isinstance(role, str) and role else None
