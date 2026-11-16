import io
import json
from unittest.mock import Mock

from werkzeug.exceptions import ServiceUnavailable

from services import drive_storage


def enable(app):
    app.config['GOOGLE_DRIVE_FOLDER_ID'] = 'test-folder'


def test_managed_upload_uses_returned_file_link_and_deduplicates(client, app, monkeypatch):
    enable(app)
    uploader = Mock(return_value=('uploaded-file', 'https://drive.google.com/file/d/uploaded-file/view'))
    monkeypatch.setattr(drive_storage, 'upload', uploader)
    payload = {'title': 'Managed document', 'content': 'Required documents and procedure steps.',
               'google_file_url': 'https://drive.google.com/file/d/unrelated-file/view'}
    first = client.post('/api/documents', json=payload)
    assert first.status_code == 201
    assert first.json['document']['google_file_id'] == 'uploaded-file'
    assert first.json['document']['google_file_url'].endswith('/uploaded-file/view')
    assert uploader.call_args.args == ('document.txt', payload['content'].encode())
    second = client.post('/api/documents', json=payload)
    assert second.status_code == 200
    assert uploader.call_count == 1


def test_managed_multipart_needs_no_drive_link(client, app, monkeypatch):
    enable(app)
    uploader = Mock(return_value=('original-file', 'https://drive.google.com/file/d/original-file/view'))
    monkeypatch.setattr(drive_storage, 'upload', uploader)
    raw = b'Original source document.'
    response = client.post('/api/documents', data={'file': (io.BytesIO(raw), 'original.txt'), 'metadata': json.dumps({'title': 'Original'})})
    assert response.status_code == 201
    uploader.assert_called_once_with('original.txt', raw)


def test_drive_failure_does_not_persist_document(client, app, monkeypatch):
    enable(app)
    monkeypatch.setattr(drive_storage, 'upload', Mock(side_effect=ServiceUnavailable('Drive unavailable')))
    response = client.post('/api/documents', json={'title': 'Failure', 'content': 'Some source text.'})
    assert response.status_code == 503
    assert client.get('/api/documents').json['total'] == 0


def test_invalid_content_never_uploads(client, app, monkeypatch):
    enable(app)
    uploader = Mock()
    monkeypatch.setattr(drive_storage, 'upload', uploader)
    response = client.post('/api/documents', data={'file': (io.BytesIO(b'not a pdf'), 'bad.pdf'), 'metadata': json.dumps({'title': 'Invalid'})})
    assert response.status_code == 400
    uploader.assert_not_called()


def test_database_failure_trashes_only_new_file(client, app, monkeypatch):
    from extensions import db
    enable(app)
    monkeypatch.setattr(drive_storage, 'upload', Mock(return_value=('new-file', 'https://drive.google.com/file/d/new-file/view')))
    trash = Mock()
    monkeypatch.setattr(drive_storage, 'trash', trash)
    with app.app_context():
        monkeypatch.setattr(db.session, 'commit', Mock(side_effect=RuntimeError('Database unavailable')))
        response = client.post('/api/documents', json={'title': 'Failure', 'content': 'Some source text.'})
    assert response.status_code == 500
    trash.assert_called_once_with('new-file')
    assert client.get('/api/documents').json['total'] == 0


def test_missing_oauth_returns_actionable_error(client, app, tmp_path):
    enable(app)
    app.config['GOOGLE_DRIVE_TOKEN_FILE'] = str(tmp_path / 'missing.json')
    status = client.get('/api/documents/storage')
    assert status.json['managed'] and not status.json['authorized']
    response = client.post('/api/documents', json={'title': 'Missing auth', 'content': 'Some source text.'})
    assert response.status_code == 503
    assert 'connect_drive.py' in response.json['message']


def test_drive_api_uses_configured_parent_and_original_bytes(app, monkeypatch):
    import pytest
    pytest.importorskip('googleapiclient')
    enable(app)
    api = Mock()
    api.files.return_value.get.return_value.execute.return_value = {'mimeType': 'application/vnd.google-apps.folder', 'capabilities': {'canAddChildren': True}}
    api.files.return_value.create.return_value.execute.return_value = {'id': 'new-file'}
    monkeypatch.setattr(drive_storage, 'service', Mock(return_value=api))
    with app.app_context():
        file_id, url = drive_storage.upload('source.txt', b'original bytes')
    assert file_id == 'new-file' and url.endswith('/new-file/view')
    args = api.files.return_value.create.call_args.kwargs
    assert args['body'] == {'name': 'source.txt', 'parents': ['test-folder']}
    assert args['media_body'].getbytes(0, 100) == b'original bytes'


def test_drive_api_rejects_non_writable_folder(app, monkeypatch):
    import pytest
    pytest.importorskip('googleapiclient')
    enable(app)
    api = Mock()
    api.files.return_value.get.return_value.execute.return_value = {'mimeType': 'application/vnd.google-apps.folder', 'capabilities': {'canAddChildren': False}}
    monkeypatch.setattr(drive_storage, 'service', Mock(return_value=api))
    with app.app_context(), pytest.raises(ServiceUnavailable):
        drive_storage.upload('source.txt', b'original bytes')
    api.files.return_value.create.assert_not_called()
