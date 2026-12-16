"""Library membership predicates shared by read repositories.

Availability is independent of membership. Personal records can include unavailable
tracks of removed libraries; disabled libraries are always hidden.
"""


def enabled_library(alias='tracks'):
    return f"{alias}.library_id IN (SELECT id FROM library WHERE enabled=1)"


def visible_personal_track(alias='tracks'):
    return f"({enabled_library(alias)} OR ({alias}.available=0 AND {alias}.library_id NOT IN (SELECT id FROM library)))"


def not_disabled_library(alias='tracks'):
    return f"{alias}.library_id NOT IN (SELECT id FROM library WHERE enabled=0)"
