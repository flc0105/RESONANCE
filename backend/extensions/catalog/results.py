"""Stable field result contract shared by catalog consumers."""
from urllib.error import HTTPError, URLError
from dataclasses import dataclass
from .contracts import FieldStatus

class CatalogError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class FieldResult:
    status: FieldStatus
    value: str | list[str] | dict[str, list[str]] | None = None
    reason: str | None = None
    message: str | None = None

    def __post_init__(self):
        if not isinstance(self.status, FieldStatus):
            raise TypeError('FieldResult requires FieldStatus')

    def to_wire(self):
        return dict(status=self.status.value, value=self.value, reason=self.reason, message=self.message)


def field_result(status: FieldStatus, value=None, reason=None, message=None) -> FieldResult:
    return FieldResult(status, value, reason, message)


def wire_results(value):
    """Serialize typed field outcomes at the catalog service response boundary."""
    if isinstance(value, FieldResult):
        return value.to_wire()
    if isinstance(value, dict):
        return {k: wire_results(v) for k,v in value.items()}
    if isinstance(value, list):
        return [wire_results(v) for v in value]
    return value


def failure(exc):
    if isinstance(exc, CatalogError):
        return field_result(FieldStatus.UNAVAILABLE, reason=exc.code, message=str(exc))
    if isinstance(exc, HTTPError):
        code='auth_required' if exc.code in (401,403) else 'product_not_found' if exc.code==404 else 'network_error'
        return field_result(FieldStatus.UNAVAILABLE,reason=code,message=f'请求失败 ({exc.code})')
    if isinstance(exc, URLError):
        if isinstance(exc.reason,TimeoutError): return field_result(FieldStatus.UNAVAILABLE,reason='timeout',message='请求超时')
        return field_result(FieldStatus.UNAVAILABLE,reason='network_error',message='连接失败')
    if isinstance(exc, FileNotFoundError):
        return field_result(FieldStatus.UNAVAILABLE, reason='cache_missing', message=str(exc))
    if isinstance(exc, TimeoutError):
        return field_result(FieldStatus.UNAVAILABLE, reason='timeout', message='请求超时')
    if isinstance(exc, OSError):
        return field_result(FieldStatus.UNAVAILABLE, reason='network_error', message=str(exc))
    return field_result(FieldStatus.UNAVAILABLE, reason='response_invalid', message=str(exc))
