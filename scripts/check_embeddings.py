"""Check configured remote profile and a test embedding, without printing secrets."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app import create_app
from ai import embeddings, colab_embeddings
from ai.embedding_contract import EmbeddingServiceError


def main():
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
