import pytest

from tests.helpers import DRIVE, catalog
from tests.test_auth import citizen


def source(client, **extra):
    response = client.post('/api/documents', json={
        'title': 'Nguồn tổng hợp', 'google_file_url': DRIVE,
        'content': '# Điều kiện thực hiện\nPhải có điều kiện ALPHA.\n# Trình tự\nBước ALPHA.', **extra,
    })
    assert response.status_code == 201
    return response.json['document']


def test_summary_for_citizen_has_grounded_facts_and_conditions(client, app):
    doc = source(client)
    procedure = catalog(client, [doc['id']], description='Giải thích ALPHA', fee='100 đồng', details_source_document_id=doc['id'],
                        steps=[{'step_number': 2, 'name': 'Nộp hồ sơ', 'source_document_id': doc['id']}])
    reader = citizen(app, 'summary-reader')
    response = reader.get('/api/procedures/' + procedure['id'] + '/summary')
    assert response.status_code == 200
    summary = response.json['summary']
    assert summary['explanation']['text'] == 'Giải thích ALPHA'
    assert summary['fee']['text'] == '100 đồng'
    assert summary['steps'][0]['name'] == 'Nộp hồ sơ'
    assert any('Phải có điều kiện ALPHA' in item['text'] for item in summary['conditions'])
    for fact in [summary['explanation'], summary['fee'], *summary['conditions'], *summary['steps']]:
        assert summary['sources'][fact['citation'] - 1]['google_file_url'] == DRIVE


@pytest.mark.parametrize('metadata', [{'effective_until': '2020-01-01'}, {'status': 'archived'}])
def test_ineligible_source_cannot_back_summary(client, metadata):
    doc = source(client, **{key: value for key, value in metadata.items() if key != 'status'})
    procedure = catalog(client, [doc['id']], description='Hidden description', fee='Hidden fee', details_source_document_id=doc['id'],
                        steps=[{'step_number': 1, 'name': 'Hidden step', 'source_document_id': doc['id']}])
    if metadata.get('status'):
        assert client.patch('/api/documents/' + doc['id'], json={'status': metadata['status']}).status_code == 200
    summary = client.get('/api/procedures/' + procedure['id'] + '/summary').json['summary']
    assert summary['explanation'] is None and summary['fee'] is None
    assert summary['sources'] == [] and summary['steps'] == [] and summary['conditions'] == []


def test_unpublished_summary_is_not_public(client, app):
    procedure = catalog(client, [], status='archived')
    assert citizen(app, 'summary-private').get('/api/procedures/' + procedure['id'] + '/summary').status_code == 404
    assert app.test_client().get('/api/procedures/' + procedure['id'] + '/summary').status_code == 401
