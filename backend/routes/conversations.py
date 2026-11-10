"""Quản lý lịch sử hội thoại. TODO: nối với models/conversation.py ở bước lưu lịch sử."""
from flask import Blueprint, jsonify

conversations_bp = Blueprint("conversations", __name__)


@conversations_bp.get("/conversations")
def list_conversations():
    return jsonify(conversations=[])  # TODO: lấy từ DB
