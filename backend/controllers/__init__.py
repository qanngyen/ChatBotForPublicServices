"""Request and database helpers shared by the API routes."""

from flask import abort, request
from sqlalchemy import func, select

from models import db


def json_body():
    payload = request.get_json()
    if not isinstance(payload, dict):
        abort(400, description="Yêu cầu phải là một đối tượng JSON.")
    return payload


def pagination(default_limit=50):
    offset = max(0, request.args.get("offset", 0, type=int))
    limit = min(100, max(1, request.args.get("limit", default_limit, type=int)))
    return offset, limit


def page_rows(query, *, include_total=True):
    offset, limit = pagination()
    rows = db.session.scalars(query.offset(offset).limit(limit)).all()
    total = None
    if include_total:
        count_query = select(func.count()).select_from(query.order_by(None).subquery())
        total = db.session.scalar(count_query)
    return rows, total
