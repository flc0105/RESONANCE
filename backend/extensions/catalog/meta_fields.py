"""Normalize the fields currently consumed by the album metadata editor."""
from html.parser import HTMLParser
from ...album_meta import release_date, genre_values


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


def mapped_meta(description, date, fallback=None, *, copyright=None, record_label=None):
    meta = {}
    for value in (description, fallback):
        if not isinstance(value, str) or not value.strip():
            continue
        parser = PlainText()
        parser.feed(value)
        parser.close()
        text = ''.join(parser.parts).strip()
        if text:
            meta['description'] = text
            break
    try:
        meta['release_date'] = release_date(date)
    except ValueError:
        pass
    if isinstance(copyright, str) and copyright.strip():
        meta['copyright'] = copyright.strip()
    if isinstance(record_label, str) and record_label.strip():
        meta['record_label'] = record_label.strip()
    return meta


def mapped_genres(value):
    try:
        return genre_values(value)
    except ValueError:
        return []
