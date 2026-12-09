"""Stable field result contract shared by catalog consumers."""
from urllib.error import HTTPError, URLError

class CatalogError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def field_result(status, value=None, reason=None, message=None):
    return dict(status=status, value=value, reason=reason, message=message)


def failure(exc):
    if isinstance(exc, CatalogError):
        return field_result('unavailable', reason=exc.code, message=str(exc))
    if isinstance(exc, HTTPError):
        code='auth_required' if exc.code in (401,403) else 'product_not_found' if exc.code==404 else 'network_error'
        return field_result('unavailable',reason=code,message=f'请求失败 ({exc.code})')
    if isinstance(exc, URLError):
        if isinstance(exc.reason,TimeoutError): return field_result('unavailable',reason='timeout',message='请求超时')
        return field_result('unavailable',reason='network_error',message='连接失败')
    if isinstance(exc, FileNotFoundError):
        return field_result('unavailable', reason='cache_missing', message=str(exc))
    if isinstance(exc, TimeoutError):
        return field_result('unavailable', reason='timeout', message='请求超时')
    if isinstance(exc, OSError):
        return field_result('unavailable', reason='network_error', message=str(exc))
    return field_result('unavailable', reason='response_invalid', message=str(exc))
