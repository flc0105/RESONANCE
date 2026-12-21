"""The project's authoritative automatic metadata acquisition policy."""
import json
from pathlib import Path

from backend.core.json_store import atomic_json
from backend.metadata.contract import TAG_SOURCE, keys
from backend.metadata.effective import can_read_tags
from backend.extensions.catalog.registry import ID

SOURCE_POLICY_PATH = Path(__file__).with_name('source-policy.json')
FIELD_KEYS = {scope: keys(scope) for scope in ('album', 'track')}


def validate_profile(profile):
    if not isinstance(profile, dict) or set(profile) != set(FIELD_KEYS):
        raise ValueError('无效来源获取规范')
    normalized = {}
    for scope, fields in FIELD_KEYS.items():
        values = profile[scope]
        if not isinstance(values, dict) or not set(fields).issubset(values):
            raise ValueError('来源获取规范必须声明全部 ' + scope + ' 字段')
        normalized[scope] = {}
        for field in fields:
            providers = values[field]
            if (not isinstance(providers, list)
                    or any(not isinstance(provider, str) or not ID.fullmatch(provider)
                           or provider == 'custom'
                           or (provider == TAG_SOURCE and not can_read_tags(scope, field))
                           for provider in providers)
                    or len(set(providers)) != len(providers)):
                raise ValueError('无效来源获取规范来源')
            normalized[scope][field] = list(providers)
    return normalized


class SourcePolicy:
    def __init__(self, registry, path=None):
        self.registry = registry
        self.path = Path(path) if path is not None else SOURCE_POLICY_PATH

    def read(self):
        profile = json.loads(self.path.read_text(encoding='utf-8'))
        return validate_profile(profile)

    def save(self, profile):
        normalized = validate_profile(profile)
        # A field temporarily absent from the metadata contract is inactive,
        # not erased from the same authoritative policy file.
        stored = json.loads(self.path.read_text(encoding='utf-8'))
        validate_profile(stored)
        atomic_json(self.path, {scope: {**stored[scope], **normalized[scope]} for scope in FIELD_KEYS})
        return normalized

    def association_targets(self, profile=None):
        profile = self.read() if profile is None else validate_profile(profile)
        providers = dict.fromkeys(
            provider
            for scope in ('album', 'track')
            for field in FIELD_KEYS[scope]
            for provider in profile[scope][field]
            if provider != TAG_SOURCE and provider in self.registry.ids()
            and self.registry.supports(provider, scope, field)
        )
        return self.registry.association_targets(providers)
