from .admin import bp as admin_bp
from .api_routes import api_bp
from .auth_routes import auth_bp
from .identities import bp as identities_bp
from .views import views_bp


def register_blueprints(app):
    app.register_blueprint(admin_bp)
    app.register_blueprint(identities_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)
