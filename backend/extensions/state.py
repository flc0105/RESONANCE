"""Persist extension choices and own the live services and their dispatch leases."""
import json
import logging
from collections import Counter
from threading import Condition, Lock
from backend.core.json_store import atomic_json


class ExtensionState:
    def __init__(self, path, factories, library):
        self.path = path
        self.factories = dict(factories)
        self.library = library
        self.condition = Condition()
        self.changes = Lock()
        self.services = {}
        self.errors = {}
        self.inflight = Counter()
        self.config_error = None
        try:
            try:
                config = json.loads(path.read_text(encoding='utf-8'))
            except FileNotFoundError:
                config = {'disabled': []}
            disabled = config.get('disabled') if isinstance(config, dict) else None
            if not isinstance(disabled, list) or any(not isinstance(i, str) for i in disabled):
                raise ValueError('Invalid extension settings')
            self.disabled = set(disabled)
        except (OSError, ValueError) as exc:
            logging.getLogger(__name__).exception('Extension settings unavailable: %s', path)
            self.config_error = '插件配置无法读取，请修复 extensions.json 后重启（' + type(exc).__name__ + '）'
            # Preserve the user's original settings. Do not start optional services
            # when their persisted enable/disable choices cannot be read.
            self.disabled = set(self.factories)
        for extension_id, factory in self.factories.items():
            if extension_id not in self.disabled:
                try:
                    self.services[extension_id] = factory(library)
                except Exception as exc:
                    self._initialization_failed(extension_id, exc)

    def available(self):
        with self.condition:
            return [i for i in self.factories if i in self.services and i not in self.disabled]

    def _initialization_failed(self, extension_id, exc):
        logging.getLogger(__name__).exception('Extension %s initialization failed', extension_id)
        self.errors[extension_id] = type(exc).__name__

    def items(self):
        with self.condition:
            items = []
            for i in self.factories:
                if self.config_error:
                    items.append(dict(id=i, enabled=False, state='error', error=self.config_error, configError=True))
                elif i in self.errors:
                    items.append(dict(id=i, enabled=i not in self.disabled, state='error', error=self.errors[i]))
                else:
                    items.append(dict(id=i, enabled=i not in self.disabled,
                                      state='enabled' if i not in self.disabled else
                                      'stopping' if i in self.services else 'disabled'))
            return items

    def request_limit(self, extension_id, action, default):
        if not isinstance(extension_id, str) or not extension_id or not isinstance(action, str) or not action:
            raise ValueError('extension and action must be non-empty strings')
        with self.condition:
            if extension_id not in self.services or extension_id in self.disabled:
                raise KeyError('Extension unavailable')
            service = self.services[extension_id]
            if action not in service.actions:
                raise KeyError('Extension action not found')
            return getattr(service, 'action_limits', {}).get(action, default)

    def dispatch(self, extension_id, action, params):
        if not isinstance(extension_id, str) or not extension_id or not isinstance(action, str) or not action:
            raise ValueError('extension and action must be non-empty strings')
        if not isinstance(params, dict):
            raise ValueError('params must be a JSON object')
        with self.condition:
            if extension_id not in self.services or extension_id in self.disabled:
                raise KeyError('Extension unavailable')
            handler = self.services[extension_id].actions.get(action)
            if handler is None:
                raise KeyError('Extension action not found')
            self.inflight[extension_id] += 1
        # Never hold the registry lock while executing plugin code.
        try:
            return handler(params)
        finally:
            with self.condition:
                self.inflight[extension_id] -= 1
                self.condition.notify_all()

    def _save(self, disabled):
        if disabled != self.disabled:
            atomic_json(self.path, {'disabled': sorted(disabled)})
            self.disabled = disabled

    def _stop(self, extension_id):
        with self.condition:
            service = self.services.get(extension_id)
            if service is None:
                return
            # Admission is closed before this wait; existing handlers may finish.
            self.condition.wait_for(lambda: not self.inflight[extension_id])
        service.close()
        with self.condition:
            del self.services[extension_id]
            self.inflight.pop(extension_id, None)

    def set_enabled(self, extension_id, enabled):
        if extension_id not in self.factories:
            raise KeyError(extension_id)
        if type(enabled) is not bool:
            raise ValueError('enabled must be a boolean')
        # Serialize transitions, not ordinary plugin requests.
        with self.changes:
            if self.config_error:
                raise ValueError(self.config_error)
            if enabled:
                if extension_id in self.disabled or extension_id in self.errors:
                    # A prior failed cleanup must finish before a new instance exists.
                    self._stop(extension_id)
                    try:
                        service = self.factories[extension_id](self.library)
                    except Exception as exc:
                        with self.condition:
                            self._initialization_failed(extension_id, exc)
                        raise
                    try:
                        with self.condition:
                            self._save(self.disabled - {extension_id})
                            self.services[extension_id] = service
                            self.errors.pop(extension_id, None)
                    except Exception:
                        service.close()
                        raise
            else:
                with self.condition:
                    self._save(self.disabled | {extension_id})
                    self.errors.pop(extension_id, None)
                self._stop(extension_id)
            return self.items()
