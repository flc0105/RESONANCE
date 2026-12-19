"""Apply metadata edits without overwriting fields outside the active contract."""
from backend.metadata.contract import keys


def selection(scope, values):
    if not isinstance(values, list) or any(not isinstance(key, str) for key in values):
        raise ValueError('无效元数据字段')
    return set(values).intersection(keys(scope))


def apply(scope, current, change, remove=None):
    allowed = set(keys(scope))
    # A scoped replacement is the existing PUT representation. Field edits use
    # an explicit remove list, and only touch the supplied values.
    deletion = allowed if remove is None else selection(scope, remove)
    return {part: {**{key: value for key, value in current[part].items() if key not in deletion},
                   **{key: value for key, value in change[part].items() if key in allowed}}
            for part in ('meta', 'sources')}


def hidden_conflict(scope, first, second):
    allowed = set(keys(scope))
    dormant = (first['meta'].keys() | first['sources'].keys()) & (second['meta'].keys() | second['sources'].keys())
    for key in dormant - allowed:
        if any((key in first[part], first[part].get(key)) != (key in second[part], second[part].get(key))
               for part in ('meta', 'sources')):
            raise ValueError('合并会覆盖未启用的元数据')
