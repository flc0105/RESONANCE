"""Register the built-in extensions and expose their available IDs."""
from flask import jsonify
from . import demo
from .integrity import routes as integrity

EXTENSIONS = {
    'demo': demo.blueprint,
    'integrity': integrity.blueprint,
}


def register_extensions(app, library):
    registered = list(EXTENSIONS)
    for extension_id, factory in EXTENSIONS.items():
        app.register_blueprint(factory(library), url_prefix=f'/api/extensions/{extension_id}')

    @app.get('/api/extensions')
    def extension_list():
        return jsonify(registered)
