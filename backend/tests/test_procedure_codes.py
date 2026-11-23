from datetime import datetime, timedelta, timezone

import pytest

from extensions import db
from models.procedure import Procedure
from services.procedure_code_service import increment_code
from tests.test_auth import citizen


@pytest.mark.parametrize('before,after', [
    ('TT-009', 'TT-010'), ('12.099', '12.100'), ('999', '1000'),
    ('TT-A', 'TT-B'), ('TT-Z', 'TT-AA'), ('TT-AZ', 'TT-BA'),
    ('TT-zz', 'TT-aaa'), ('TT-', 'TT-001'),
])
def test_increment_format(before, after):
    assert increment_code(before) == after


def test_next_code_uses_latest_creation_skips_duplicates_and_does_not_reserve(client, app):
    assert client.get('/api/procedures/next-code').json['code'] == 'TTHC-0001'
    now = datetime.now(timezone.utc)
    with app.app_context():
        db.session.add_all([
            Procedure(code='TT-010', name='Older', created_at=now - timedelta(days=2)),
            Procedure(code='OTHER-999', name='Older large number', created_at=now - timedelta(days=1)),
            Procedure(code='TT-009', name='Newest', status='archived', created_at=now),
        ])
        db.session.commit()
    for _ in range(2):
        response = client.get('/api/procedures/next-code')
        assert response.status_code == 200
        assert response.json['code'] == 'TT-011'
    with app.app_context():
        latest = db.session.get(Procedure, db.session.query(Procedure.id).filter_by(code='TT-009').scalar())
        latest.code = 'HS-Z'
        db.session.commit()
    assert client.get('/api/procedures/next-code').json['code'] == 'HS-AA'


def test_next_code_is_staff_only(client, app):
    assert citizen(app, 'code-citizen').get('/api/procedures/next-code').status_code == 403
    assert app.test_client().get('/api/procedures/next-code').status_code == 401
