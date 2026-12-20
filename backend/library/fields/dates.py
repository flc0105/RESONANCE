"""Calendar precision and ranking for library releases. Never inspect paths."""
import re
from datetime import date
from backend.media.audio_info import row_tag_fields

DATE = ('date', '©day', 'tdrc')
RELEASE = ('releasedate', 'release date', 'release_date', 'tdrl')
YEAR = ('year', 'tyer', 'releaseyear', 'release year', 'release_year')
ORIGINAL = ('originaldate', 'original date', 'original_date', 'originalreleasedate',
            'original release date', 'original_release_date', 'tdor')
ORIGINAL_YEAR = ('originalyear', 'original year', 'original_year', 'originalreleaseyear', 'tory')


def calendar_value(raw):
    text = str(raw or '').strip()
    match = re.fullmatch(r'([0-9]{4})(?:[-/.年]([0-9]{1,2})(?:[-/.月]([0-9]{1,2})日?)?月?)?(?:[ T][0-9]{2}:[0-9]{2}.*)?', text)
    if not match:
        return None
    year, month, day = match.groups()
    try:
        value = date(int(year), int(month or 1), int(day or 1)).isoformat()
    except ValueError:
        return None
    return value[:10 if day else 7 if month else 4]


def first_date(tags, aliases):
    for key in aliases:
        for raw in tags.get(key, ()):
            if value := calendar_value(raw):
                return value


def track_tag_date(tags):
    return first_date(tags, DATE + RELEASE + YEAR + ORIGINAL + ORIGINAL_YEAR)


def ranked_date(tags, indexed):
    for rank, aliases in enumerate((YEAR, DATE + RELEASE, ORIGINAL + ORIGINAL_YEAR)):
        if value := first_date(tags, aliases):
            return rank, value
    if value := calendar_value(indexed):
        return 3, value


def album_tag_date(rows):
    winner = None
    for row in rows:
        candidate = ranked_date(row_tag_fields(row), row['date'])
        if candidate and (winner is None or candidate < winner):
            winner = candidate
    return winner[1] if winner else None
