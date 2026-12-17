"""Decode Qobuz's performers text into its native role-to-names credits."""

# Exact role spellings observed in catalog responses. Keep this vocabulary
# local to Qobuz: spacing variants and compound roles are distinct source keys.
_ROLES = frozenset('''MainArtist
Composer
Producer
Lyricist
RecordingEngineer
ComposerLyricist
MixingEngineer
Arranger
AssociatedPerformer
Vocalist
MasteringEngineer
RecordingArranger
BackgroundVocalist
WorkArranger
RecordingSecondEngineer
Engineer
VocalEngineer
StudioPersonnel
Programmer
AdditionalEngineer
Other
DrumProgrammer
DigitalEditingEngineer
Writer
ProgrammingEngineer
Recording Engineer
Mastering Engineer
Recording Arranger
FeaturedArtist
Main Artist
Vocal
Vocals
MusicPublisher
MixingSecondEngineer
AdditionalProducer
PrincipalDirectorofMusic
Mixer
Author
Keyboards
ImmersiveMixingEngineer
Drums
Programming
Electric Guitar
Synthesizer Programming
StringArranger
SoundEditor
Drum Programming
Unknown
BassVocalist
Mixing Engineer
Bass Guitar
Vocal Engineer
ChoirArranger
AdditionalVocalist
Mix Engineer
CoArranger
Acoustic Guitar
Conductor
Principal Director of Music
Background Vocalist
Executive Producer
All Instruments
ExecutiveProducer
Asst. Recording Engineer
VocalProducer
Chorus Master
CoProducer
Bass
Concertmaster
HornArranger
Synth Bass
Viola
Violin
Guitar
Pedal Steel
Director
AssistantProducer
Immersive Mix Engineer
AssistantEngineer
Piano
Re-Mixer
Slide Guitar
Wurlitzer Organ
Saxophones
Electric Bass'''.splitlines())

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


def _attribution(segment):
    parts = _split(segment, ', ')
    # In the catalog, trailing "with" qualifies AssociatedPerformer. The
    # separately credited combined name (e.g. Aimer with chelly) is untouched.
    with_modifier = parts[-1] == 'with'
    if with_modifier:
        parts.pop()
    start = len(parts)
    while start and parts[start - 1] in _ROLES:
        start -= 1
    names, roles = parts[:start], parts[start:]
    if not names or not roles or (with_modifier and 'AssociatedPerformer' not in roles):
        raise ValueError(f'Qobuz Credits: unrecognized attribution: {segment}')
    return names, roles


def value(row):
    """Return one track's complete, validated-by-mapping Credits candidate.

    A comma-separated name group is accepted only when every member also has
    an individual attribution in this track. Otherwise its boundary (or an
    unfamiliar role before a known role) is ambiguous: reject this field rather
    than inventing people or returning a partial list.
    """
    raw = row.get('performers')
    if raw is None or isinstance(raw, str) and not raw.strip():
        return {}
    if not isinstance(raw, str):
        raise ValueError('Qobuz Credits: performers must be text')
    entries = [_attribution(segment) for segment in _split(raw, ' - ')]
    individual = {names[0] for names, _ in entries if len(names) == 1}
    result = {}
    for names, roles in entries:
        if len(names) > 1 and not all(name in individual for name in names):
            raise ValueError(f'Qobuz Credits: ambiguous comma-separated attribution: {", ".join(names)}')
        for name in names:
            if name.casefold() == 'not applicable':
                continue
            for role in roles:
                people = result.setdefault(role, [])
                if name not in people:
                    people.append(name)
    return result
