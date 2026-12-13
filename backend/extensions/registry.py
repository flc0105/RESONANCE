"""Core extension discovery and service factories."""
from importlib import import_module
from pathlib import Path
import json
import re


def service_factory(extension_id):
    def create(library):
        return import_module(f'.{extension_id}.service', __package__).create(library)
    return create


def invalid_factory(reason):
    def create(library):
        raise ValueError(reason)
    return create


def discover_extensions(root=None):
    root = Path(root) if root is not None else Path(__file__).parent
    entries = []
    for path in sorted(root.glob('*/extension.json')):
        extension_id = path.parent.name
        if not (path.parent / 'service.py').is_file():
            continue
        try:
            spec = json.loads(path.read_text(encoding='utf-8'))
            if (not re.fullmatch(r'[a-z][a-z0-9_]*', extension_id)
                    or spec['id'] != extension_id or set(spec) - {'id', 'name', 'order'}
                    or not isinstance(spec['name'], str) or not spec['name'].strip()
                    or type(spec.get('order', 100)) is not int):
                raise ValueError('Invalid extension declaration')
            entries.append((spec.get('order', 100), extension_id, service_factory(extension_id)))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            entries.append((100, extension_id, invalid_factory(str(exc))))
    return {extension_id: factory for _, extension_id, factory in sorted(entries, key=lambda item: item[:2])}
