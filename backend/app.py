"""Điểm khởi động của backend: tạo app Flask và đăng ký các route (blueprint)."""
from flask import Flask

from config import Config
from extensions import cors, db, migrate


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)

    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["FRONTEND_ORIGIN"]}})

    from routes.chat import chat_bp
    from routes.conversations import conversations_bp
    from routes.health import health_bp

    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(chat_bp, url_prefix="/api")
    app.register_blueprint(conversations_bp, url_prefix="/api")

    # Đăng ký thêm các blueprint cũ của thư viện (sách, tài khoản...) ở đây.

    return app


app = create_app()
