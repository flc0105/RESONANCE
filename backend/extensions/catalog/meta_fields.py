"""Normalize the fields currently consumed by the album metadata editor."""
from datetime import time
from html.parser import HTMLParser
import re
from backend.metadata.album import release_date
from backend.metadata.contract import ReleaseType


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in ('br', 'p', 'div', 'li'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ('p', 'div', 'li'):
            self.parts.append('\n')



def release_type_from_title(title, compilation):
    if compilation is True:
        return ReleaseType.COMPILATION.value
    if not isinstance(title, str) or not title.strip():
        return None
    suffix = re.search(r'\s[-–—]\s*(Single|EP)\s*$', title, re.IGNORECASE)
    return {'single': ReleaseType.SINGLE.value, 'ep': ReleaseType.EP.value}[suffix.group(1).lower()] if suffix else ReleaseType.ALBUM.value


def external_release_date(value):
    """Convert a valid external date-time to its calendar date without changing the source day."""
    if not isinstance(value, str) or len(value) > 65536:
        raise ValueError('无效日期')
    match = re.fullmatch(r'([0-9]{4}[-/.][0-9]{2}[-/.][0-9]{2})[ T]([0-9]{2}):([0-9]{2}):([0-9]{2})', value.strip())
    if match:
        time(*(int(part) for part in match.groups()[1:]))
        value = match.group(1)
    return release_date(value)
