from ..scan_routes import scan_blueprint
from .service import IntegrityScanner


def blueprint(library):
    return scan_blueprint('extension_integrity', IntegrityScanner(library))
