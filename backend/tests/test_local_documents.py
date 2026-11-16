from unittest.mock import Mock

from tests.helpers import catalog


def test_local_upload_retrieval_and_source_download(client, app, tmp_path, monkeypatch):
    app.config.update(LOCAL_DOCUMENTS_ENABLED=True, DATA_DIR=tmp_path)
    drive = Mock(side_effect=AssertionError('Drive must not be called'))
    monkeypatch.setattr('services.drive_storage.upload', drive)
    response = client.post('/api/documents', json={'title': 'Local source', 'content': 'GIAY_TO_ALPHA is required for this test.'})
    assert response.status_code == 201
    document = response.json['document']
    assert document['google_file_url'] is None
    assert document['file_url'] == '/api/documents/' + document['id'] + '/file'
    procedure = catalog(client, [document['id']])
    sources = client.post('/api/search', json={'message': 'GIAY_TO_ALPHA', 'procedure_id': procedure['id']}).json['sources']
    assert sources and sources[0]['source_url'] == document['file_url']
    download = client.get(document['file_url'])
    assert download.status_code == 200
    assert download.data == b'GIAY_TO_ALPHA is required for this test.'
    assert client.post('/api/documents', json={'title': 'Local source', 'content': 'GIAY_TO_ALPHA is required for this test.'}).status_code == 200
    assert app.test_client().get(document['file_url']).status_code == 401
    drive.assert_not_called()


def test_missing_local_file_is_not_used_as_evidence(client, app, tmp_path):
    app.config.update(LOCAL_DOCUMENTS_ENABLED=True, DATA_DIR=tmp_path)
    document = client.post('/api/documents', json={'title': 'Local source', 'content': 'GIAY_TO_ALPHA test source.'}).json['document']
    procedure = catalog(client, [document['id']])
    for file in (tmp_path / 'raw').iterdir():
        file.unlink()
    assert client.post('/api/search', json={'message': 'GIAY_TO_ALPHA', 'procedure_id': procedure['id']}).json['sources'] == []
    assert client.get(document['file_url']).status_code == 404
