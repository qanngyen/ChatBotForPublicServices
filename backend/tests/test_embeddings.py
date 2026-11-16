import math

import pytest

from ai.embeddings import normalize
from ingestion.chunker import chunk_pages
from sqlalchemy import select
from extensions import db
from models.chunk import Chunk
from tests.helpers import DRIVE, catalog


def test_chunking_keeps_pages_headings_and_bounds():
    text = 'Thành phần hồ sơ\n' + ('Hồ sơ kiểm thử. ' * 100) + '\nLệ phí\nDữ liệu mô phỏng.'
    chunks = chunk_pages([(1, text), (2, 'Trang hai của tài liệu.')], size=200, overlap=30)
    assert all(len(chunk['content']) <= 200 for chunk in chunks)
    assert chunks[-1]['page_number'] == 2
    assert any(chunk['section'] == 'Lệ phí' for chunk in chunks)


@pytest.mark.parametrize('vector', [[], [0, 0], [math.nan], [math.inf]])
def test_invalid_vectors(vector):
    with pytest.raises(ValueError):
        normalize(vector)


def test_hybrid_retrieval_and_model_change(client, app, monkeypatch):
    app.config.update(EMBEDDING_PROVIDER='local_http', EMBEDDING_MODEL='fake-embedding')
    monkeypatch.setattr('ai.embeddings.embed', lambda texts, **kwargs: [[1.0, 0.0] for _ in texts])
    doc = client.post('/api/documents', json={'title': 'Mẫu kiểm thử', 'google_file_url': DRIVE, 'content': 'Văn bản mô phỏng dùng kiểm tra embedding.'})
    assert doc.status_code == 201
    procedure = catalog(client, [doc.json['document']['id']])
    question = {'message': 'semantic question', 'procedure_id': procedure['id']}
    result = client.post('/api/search', json=question)
    assert result.status_code == 200
    assert result.json['sources'][0]['document_id'] == doc.json['document']['id']
    app.config['EMBEDDING_MODEL'] = 'changed-model'
    assert client.post('/api/search', json=question).status_code == 400
    assert client.post('/api/documents/' + doc.json['document']['id'] + '/reindex').status_code == 200
    assert client.post('/api/search', json=question).status_code == 200
    with app.app_context():
        assert db.session.scalar(select(Chunk)).embedding_model == 'local_http:changed-model'
