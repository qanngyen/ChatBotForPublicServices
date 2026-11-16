"""Reindex documents one transaction each; old vectors survive a failed document."""
import argparse
from pathlib import Path
import sys

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import create_app
from extensions import db
from models.document import Document
from services.ingestion_service import reindex
from ai import colab_embeddings
from ai.embedding_contract import EmbeddingServiceError


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--all', action='store_true', help='All documents, including archived')
    group.add_argument('--document', help='One document UUID')
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        try:
            if app.config['EMBEDDING_PROVIDER'] != 'colab_http':
                raise EmbeddingServiceError('Chỉ chạy script này khi EMBEDDING_PROVIDER=colab_http')
            colab_embeddings.check_connection()
            query = select(Document.id).order_by(Document.id)
            if args.document:
                query = query.where(Document.id == args.document)
            ids = list(db.session.scalars(query))
            if not ids:
                print('No matching documents. Upload a source document first.')
                return 0 if args.all else 1
            for index, document_id in enumerate(ids, 1):
                count = reindex(db.session.get(Document, document_id))
                print(f'{index}/{len(ids)} | {document_id} | {count} chunks OK')
        except (EmbeddingServiceError, ValueError) as error:
            db.session.rollback()
            print(str(error))
            print('Stopped; completed documents remain committed, the failed document keeps its previous vectors.')
            return 1
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
