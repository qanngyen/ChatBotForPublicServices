"""Check configured remote profile and a test embedding, without printing secrets."""
import sys
import argparse
from types import SimpleNamespace
from uuid import uuid4
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import create_app
from ai import embeddings, colab_embeddings, colab_extraction
from ai.embedding_contract import EmbeddingServiceError


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--extraction', action='store_true', help='Also verify the Colab /v1/extract contract')
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        if app.config['EMBEDDING_PROVIDER'] != 'colab_http':
            print('Set EMBEDDING_PROVIDER=colab_http first; see colab/README.md.')
            return 1
        try:
            profile = colab_embeddings.check_connection()
            query = embeddings.embed(['Kiểm tra kết nối tiếng Việt.'], query=True)[0]
            document = embeddings.embed(['Kiểm tra kết nối tiếng Việt.'])[0]
            cosine = sum(a * b for a, b in zip(query, document))
            if cosine < 0.999:
                raise EmbeddingServiceError('Cùng văn bản nhưng query/document không nhất quán')
            if args.extraction:
                source = SimpleNamespace(id=str(uuid4()), position=0, content='Kiểm tra kết nối tiếng Việt.',
                    section=None, embedding=document, embedding_model=embeddings.model_key())
                result = colab_extraction.extract(SimpleNamespace(id='connection-test', name='Kiểm tra kết nối tiếng Việt.', aliases=[]),
                    SimpleNamespace(id=str(uuid4()), chunks=[source]))
                print('Extraction API OK:', result['contract'], result['method'])
        except EmbeddingServiceError as error:
            print(str(error))
            return 1
        print('Connection/profile OK; model:', profile['model'])
        print('Dimensions:', len(query), '| query/document cosine:', round(cosine, 6))
        print('Profile ID:', app.config['EMBEDDING_PROFILE_ID'])
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
