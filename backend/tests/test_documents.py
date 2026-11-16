import io
import json

import pytest

from extensions import db
from models.chunk import Chunk
from sqlalchemy import func, select
from tests.helpers import DRIVE, catalog


def upload(client, **overrides):
    return client.post('/api/documents', json={
        'title': 'Tài liệu thử nghiệm', 'google_file_url': DRIVE, 'content': 'Hồ sơ mô phỏng ALPHA gồm GIAY_TO_ALPHA. Không phải thông tin thủ tục thực tế.', **overrides,
    })


def search(client, **overrides):
    return client.post('/api/search', json={'message': 'GIAY_TO_ALPHA', **overrides})


def test_deduplication_and_metadata(client):
    first = upload(client)
    second = upload(client)
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json['document']['id'] == second.json['document']['id']
    assert client.get('/api/documents').json['total'] == 1


def test_effective_date_location_archive_and_delete(client, app):
    national = upload(client, title='Toàn quốc', effective_from='2025-01-01', effective_until='2027-01-01').json['document']['id']
    regional = upload(client, title='Địa phương', jurisdiction='Địa bàn A').json['document']['id']
    expired = upload(client, title='Đã hết hiệu lực', effective_until='2020-01-01').json['document']['id']
    catalog(client, [national, regional, expired])
    ids = lambda response: {source['document_id'] for source in response.json['sources']}
    assert ids(search(client, jurisdiction='Địa bàn B', as_of='2026-01-01')) == {national}
    assert ids(search(client, jurisdiction='Địa bàn A', as_of='2026-01-01')) == {national, regional}
    assert expired not in ids(search(client, as_of='2026-01-01'))
    assert national not in ids(search(client, as_of='2028-01-01'))
    assert client.patch(f'/api/documents/{regional}', json={'status': 'archived'}).status_code == 200
    assert regional not in ids(search(client, as_of='2026-01-01'))
    assert client.delete(f'/api/documents/{national}').status_code == 204
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Chunk).where(Chunk.document_id == national)) == 0


@pytest.mark.parametrize('extra', [
    {'source_url': 'javascript:alert(1)'},
    {'effective_from': '2027-01-01', 'effective_until': '2026-01-01'},
    {'title': '  '}, {'unexpected': 'field'},
])
def test_invalid_metadata(client, extra):
    assert upload(client, **extra).status_code == 400
    assert client.get('/api/documents').json['total'] == 0


def test_file_upload_utf8_and_unsupported_type(client):
    response = client.post('/api/documents', data={
        'file': (io.BytesIO('Thành phần hồ sơ\nNội dung thử nghiệm'.encode()), '../../sample.txt'),
        'metadata': json.dumps({'title': 'UTF-8', 'google_file_url': DRIVE}),
    })
    assert response.status_code == 201
    assert response.json['document']['filename'] == 'sample.txt'
    response = client.post('/api/documents', data={
        'file': (io.BytesIO(b'code'), 'script.exe'), 'metadata': json.dumps({'title':'Bad', 'google_file_url':DRIVE}),
    })
    assert response.status_code == 400


def test_corrupted_pdf_and_empty_file(client):
    for name, data in [('bad.pdf', b'not pdf'), ('empty.txt', b'')]:
        response = client.post('/api/documents', data={'file': (io.BytesIO(data), name), 'metadata': json.dumps({'title':'Bad', 'google_file_url':DRIVE})})
        assert response.status_code == 400


def test_docx_extracts_paragraphs_and_tables_in_order(client):
    from docx import Document
    document = Document()
    document.add_paragraph('NOI_DUNG_DAU')
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = 'NOI_DUNG_BANG'
    document.add_paragraph('NOI_DUNG_CUOI')
    buffer = io.BytesIO()
    document.save(buffer)
    buffer.seek(0)
    response = client.post('/api/documents', data={'file': (buffer, 'sample.docx'), 'metadata': json.dumps({'title':'DOCX', 'google_file_url':DRIVE})})
    assert response.status_code == 201
    chunks = client.get('/api/documents/' + response.json['document']['id'] + '/chunks').json['chunks']
    content = '\n'.join(chunk['content'] for chunk in chunks)
    assert content.index('NOI_DUNG_DAU') < content.index('NOI_DUNG_BANG') < content.index('NOI_DUNG_CUOI')
    assert content.count('NOI_DUNG_DAU') == 1
    assert chunks[0]['page_number'] is None


def test_pagination_and_not_found(client):
    assert client.get('/api/documents?limit=0').status_code == 400
    assert client.get('/api/documents?offset=abc').status_code == 400
    assert client.get('/api/documents/missing').status_code == 404


def test_atomic_embedding_failure(client, monkeypatch):
    def fail(chunks):
        raise RuntimeError('embedding unavailable')
    monkeypatch.setattr('services.ingestion_service.embed_chunks', fail)
    assert upload(client).status_code == 500
    assert client.get('/api/documents').json['total'] == 0
