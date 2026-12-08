"""Business operations and shared transaction handling."""

from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import abort

from models import db


def commit():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, description="Dữ liệu trùng hoặc đã thay đổi. Vui lòng tải lại.")
