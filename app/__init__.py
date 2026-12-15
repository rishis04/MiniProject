
from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

from config import Config

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()

login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "warning"


def create_app(config_class=Config):
    """Application factory for the Blood Donor Finder platform."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app import models  # noqa: F401
    from app.ai import models as ai_models  # noqa: F401
    from app.routes.ai_chat import ai_chat_bp
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.donors import donors_bp
    from app.routes.main import main_bp
    from app.routes.ml_demo import ml_demo_bp
    from app.routes.requests import requests_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(donors_bp)
    app.register_blueprint(requests_bp)
    app.register_blueprint(ml_demo_bp)
    app.register_blueprint(ai_chat_bp)

    if not app.config.get("TESTING"):
        with app.app_context():
            try:
                db.create_all()
            except Exception:
                app.logger.exception("Database initialization failed while ensuring tables exist.")

    return app
