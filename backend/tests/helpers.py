DRIVE = 'https://drive.google.com/file/d/TEST_ONLY_NOT_A_REAL_FILE/view'


def catalog(client, document_ids, *, code='TEST-ALPHA', name='Thủ tục ALPHA', **extra):
    response = client.post('/api/procedures', json={
        'code': code, 'name': name, 'aliases': ['GIAY_TO_ALPHA'] if code == 'TEST-ALPHA' else [],
        'documents': [{'document_id': document_id} for document_id in document_ids], **extra,
    })
    assert response.status_code == 201, response.json
    return response.json['procedure']
