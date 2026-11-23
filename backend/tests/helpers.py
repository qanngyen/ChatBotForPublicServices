DRIVE = 'https://drive.google.com/file/d/TEST_ONLY_NOT_A_REAL_FILE/view'


def catalog(client, document_ids, *, code='TEST-ALPHA', name='Thủ tục ALPHA', **extra):
    if not document_ids and not extra.get('documents'):
        # Legacy catalogs without files remain readable; public creation now
        # requires an upload. Seed this historical state explicitly for routing tests.
        from extensions import db
        from models.procedure import Procedure
        from services.procedure_service import serialize
        with client.application.app_context():
            procedure = Procedure(code=code, name=name, aliases=extra.pop('aliases', []), **extra)
            db.session.add(procedure)
            db.session.commit()
            return serialize(procedure)
    response = client.post('/api/procedures', json={
        'code': code, 'name': name, 'aliases': ['GIAY_TO_ALPHA'] if code == 'TEST-ALPHA' else [],
        'documents': [{'document_id': document_id} for document_id in document_ids], **extra,
    })
    assert response.status_code == 201, response.json
    return response.json['procedure']
