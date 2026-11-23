"""Shared bounded pagination for list endpoints."""
from flask import abort, request


def pagination():
    try:
        limit = int(request.args.get("limit", 50))
        offset = int(request.args.get("offset", 0))
    except ValueError:
        abort(400, description="Phân trang không hợp lệ")
    if not 1 <= limit <= 100 or offset < 0:
        abort(400, description="Phân trang không hợp lệ")
    return limit, offset
