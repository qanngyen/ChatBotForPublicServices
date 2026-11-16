"""Check/create the configured PostgreSQL database without printing credentials."""
import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from config import Config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    url = make_url(Config.SQLALCHEMY_DATABASE_URI)
    if args.create and url.get_backend_name() == "postgresql":
        import psycopg
        from psycopg import sql

        with psycopg.connect(
            host=url.host, port=url.port or 5432, user=url.username,
            password=url.password, dbname="postgres", autocommit=True,
            connect_timeout=5,
        ) as connection:
            if not connection.execute("SELECT 1 FROM pg_database WHERE datname=%s", (url.database,)).fetchone():
                connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(url.database)))
                print("Created configured database.")
    engine = create_engine(url, connect_args={"connect_timeout": 5} if url.get_backend_name() == "postgresql" else {})
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
        print(f"Database connection OK ({url.get_backend_name()}).")
    engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Database operation failed: {type(exc).__name__}. Check backend/.env and PostgreSQL service.")
        sys.exit(1)
