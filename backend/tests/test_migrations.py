from pathlib import Path

from flask_migrate import upgrade
from sqlalchemy import inspect

from app import create_app
from config import Config
from extensions import db


def test_initial_migration_runs_on_fresh_database(tmp_path):
    class MigrationConfig(Config):
        SQLALCHEMY_DATABASE_URI = 'sqlite:///' + str(tmp_path / 'migration.db')
        ANSWER_MODE = 'extractive'
        EMBEDDING_PROVIDER = 'disabled'

    application = create_app(MigrationConfig)
    with application.app_context():
        upgrade(directory=str(Path(__file__).resolve().parents[1] / 'migrations'))
        tables = inspect(db.engine).get_table_names()
        assert {'documents', 'chunks', 'messages', 'conversations', 'alembic_version'} <= set(tables)
        assert 'procedure_drafts' in tables
        assert 'procedure_uploads' in tables
        assert 'sources' in {column['name'] for column in inspect(db.engine).get_columns('messages')}
        assert {'procedures', 'procedure_documents', 'procedure_chunks', 'procedure_steps', 'procedure_requirements'} <= set(tables)


def test_upgrade_preserves_existing_conversation_and_backfills_valid_drive(tmp_path):
    from sqlalchemy import text

    class LegacyConfig(Config):
        SQLALCHEMY_DATABASE_URI = 'sqlite:///' + str(tmp_path / 'legacy.db')
        ANSWER_MODE = 'extractive'
        EMBEDDING_PROVIDER = 'disabled'
    application = create_app(LegacyConfig)
    directory = str(Path(__file__).resolve().parents[1] / 'migrations')
    with application.app_context():
        upgrade(directory=directory, revision='500fa15559b5')
        db.session.execute(text("INSERT INTO conversations (id,title) VALUES (1,'keep me')"))
        db.session.execute(text("INSERT INTO messages (id,conversation_id,role,content,sources,status) VALUES (1,1,'assistant','keep content','[]','completed')"))
        db.session.execute(text("INSERT INTO documents (id,title,checksum,source_url,status,created_at) VALUES ('legacy','legacy','checksum','https://drive.google.com/file/d/LEGACY_TEST_FILE/view','active',CURRENT_TIMESTAMP)"))
        db.session.commit()
        upgrade(directory=directory)
        assert db.session.scalar(text('SELECT content FROM messages WHERE id=1')) == 'keep content'
        assert db.session.scalar(text("SELECT google_file_id FROM documents WHERE id='legacy'")) == 'LEGACY_TEST_FILE'
        assert db.session.scalar(text('SELECT count(*) FROM procedures')) == 0
