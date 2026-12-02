from ..scan_routes import scan_blueprint
from .service import MoraScanner


def blueprint(library):
    return scan_blueprint('extension_mora', MoraScanner(library))
