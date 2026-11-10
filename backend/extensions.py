"""Các tiện ích dùng chung, khởi tạo ở đây rồi gắn vào app trong create_app()."""
from flask_cors import CORS
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()
cors = CORS()
