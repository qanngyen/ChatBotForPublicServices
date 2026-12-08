"""Database session and tables used by the Flask app."""

from datetime import datetime, timezone
from uuid import uuid4

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

PROCEDURE_NAME_MAX_LENGTH = 500


def new_id():
    return str(uuid4())


def public_procedure_fields(fields):
    visible = {key: value for key, value in fields.items() if key != "situations" and not key.startswith("_")}
    if isinstance(visible.get("field_sources"), dict):
        visible["field_sources"] = {key: value for key, value in visible["field_sources"].items()
                                    if key != "situations"}
    return visible


class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.String(36), primary_key=True, default=new_id)
    username = db.Column(db.String(64), nullable=False, unique=True)
    full_name = db.Column(db.String(200), nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    role = db.Column(db.String(20), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    __table_args__ = (db.CheckConstraint("role IN ('citizen','staff')", name='ck_user_role'),)

    def public(self):
        return {'id': self.id, 'username': self.username, 'full_name': self.full_name, 'role': self.role}


class AuthSession(db.Model):
    __tablename__ = 'auth_sessions'
    token_hash = db.Column(db.String(64), primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    csrf_token = db.Column(db.String(64), nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=True, index=True)
    user = db.relationship('User')


class Document(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=new_id)
    title = db.Column(db.String(300), nullable=False)
    filename = db.Column(db.String(300), nullable=False)
    file = db.deferred(db.Column(db.LargeBinary, nullable=False))
    text = db.deferred(db.Column(db.Text, nullable=False))
    metadata_fields = db.Column(db.JSON, nullable=False, default=dict)
    chunks = db.relationship("Chunk", cascade="all, delete-orphan", order_by="Chunk.position")


class Chunk(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=new_id)
    document_id = db.Column(db.ForeignKey("document.id"), index=True, nullable=False)
    position = db.Column(db.Integer, nullable=False)
    content = db.Column(db.Text, nullable=False)
    contextual_description = db.Column(db.Text, nullable=False)
    scope = db.Column(db.String(20), nullable=False)
    procedure_name = db.Column(db.String(300))
    procedure_key = db.Column(db.String(600), index=True)
    vector = db.Column(db.JSON, nullable=False)


class Procedure(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=new_id)
    code = db.Column(db.String(100), nullable=False, unique=True)
    name = db.Column(db.String(PROCEDURE_NAME_MAX_LENGTH), nullable=False)
    fields = db.Column(db.JSON, nullable=False, default=dict)
    source_ids = db.Column(db.JSON, nullable=False, default=list)

    def public(self):
        return {**public_procedure_fields(self.fields), "id": self.id, "code": self.code, "name": self.name}


class Draft(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=new_id)
    procedure_id = db.Column(db.ForeignKey("procedure.id"), index=True, nullable=False)
    proposal = db.Column(db.JSON, nullable=False)
    evidence = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Conversation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("users.id"), index=True, nullable=False)
    title = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    messages = db.relationship("Message", cascade="all, delete-orphan", order_by="Message.id")

    def public(self):
        return {"id": self.id, "title": self.title, "created_at": self.created_at.isoformat()}


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.ForeignKey("conversation.id"), index=True, nullable=False)
    role = db.Column(db.String(12), nullable=False)
    content = db.Column(db.Text, nullable=False)
    sources = db.Column(db.JSON, nullable=False, default=list)
    procedure_id = db.Column(db.String(36))
    answer_data = db.Column(db.JSON)

    def public(self):
        return {"id": self.id, "role": self.role, "content": self.content, "sources": self.sources,
                "status": "completed", "procedure_id": self.procedure_id, "answer_data": self.answer_data}
