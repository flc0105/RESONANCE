"""Decode Qobuz's performers text into its native role-to-names credits."""

_BRACKETS = {'(': ')', '（': '）', '[': ']', '［': '］'}
_CLOSING = frozenset(_BRACKETS.values())


def _split(text, separator):
    """Separate only outside parenthesized/bracketed names (e.g. CV credits)."""
    parts, stack = [], []
    start = i = 0
    while i < len(text):
        char = text[i]
        if char in _BRACKETS:
            stack.append(_BRACKETS[char])
        elif char in _CLOSING:
            if not stack or stack.pop() != char:
                raise ValueError('Qobuz Credits: unbalanced name brackets')
        elif not stack and text.startswith(separator, i):
            parts.append(text[start:i].strip())
            i += len(separator)
            start = i
            continue
        i += 1
    if stack:
        raise ValueError('Qobuz Credits: unbalanced name brackets')
    parts.append(text[start:].strip())
    if not all(parts):
        raise ValueError('Qobuz Credits: empty attribution component')
    return parts


def _components(segment):
    parts = _split(segment, ', ')
    # A trailing "with" qualifies AssociatedPerformer, not a new role.
    # Separately credited names such as Aimer with chelly remain literal.
    with_modifier = parts[-1] == 'with'
    if with_modifier:
        parts.pop()
    if len(parts) < 2 or 'with' in parts[1:]:
        raise ValueError(f'Qobuz Credits: invalid attribution: {segment}')
    return parts, with_modifier


def value(row):
    """Decode open-ended role names without a role vocabulary.

    The ordinary attribution is name, role[, role ...]. A leading group of
    names is recognized only with independent single-person credits in this
    track. A token without name evidence is a role by the ordinary grammar;
    unescaped commas without independent evidence cannot be disambiguated.
    """
    raw = row.get('performers')
    if raw is None or isinstance(raw, str) and not raw.strip():
        return {}
    if not isinstance(raw, str):
        raise ValueError('Qobuz Credits: performers must be text')
    entries = [_components(segment) for segment in _split(raw, ' - ')]
    heads = {parts[0] for parts, _ in entries}
    # Two components necessarily mean one name and one role. Longer entries
    # whose first role is not another credited name also establish evidence.
    singles = [parts for parts, _ in entries if len(parts) == 2 or parts[1] not in heads]
    individual = {parts[0] for parts in singles}
    observed_roles = {role for parts in singles for role in parts[1:]}
    result = {}
    for parts, with_modifier in entries:
        boundary = 1
        # Always leave at least one role. Do not split an uncorroborated name
        # group, or use a token known as both a person and a role to guess it.
        while boundary < len(parts) - 1 and parts[boundary] in heads:
            boundary += 1
        names, roles = parts[:boundary], parts[boundary:]
        if boundary > 1 and (not all(name in individual for name in names)
                             or any(name in observed_roles for name in names[1:])):
            raise ValueError(f'Qobuz Credits: ambiguous comma-separated attribution: {", ".join(parts)}')
        if with_modifier and 'AssociatedPerformer' not in roles:
            raise ValueError(f'Qobuz Credits: invalid with modifier: {", ".join(parts)}')
        for name in names:
            if name.casefold() == 'not applicable':
                continue
            for role in roles:
                people = result.setdefault(role, [])
                if name not in people:
                    people.append(name)
    return result
