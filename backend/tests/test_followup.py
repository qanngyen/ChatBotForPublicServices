import json

from tests.helpers import DRIVE, catalog


def ask(client, message, conversation_id=None):
    response = client.post('/api/chat', json={'message':message, 'conversation_id':conversation_id})
    events = [json.loads(line[6:]) for line in response.get_data(as_text=True).splitlines() if line.startswith('data: ') and line != 'data: [DONE]']
    return events


def setup_procedure(client, code='PROC-ALPHA', name='Thủ tục ALPHA'):
    doc = client.post('/api/documents', json={'title':name, 'content':'Thành phần hồ sơ\nVăn bản mô phỏng cho '+name, 'google_file_url':DRIVE}).json['document']
    return catalog(client, [doc['id']], code=code, name=name, aliases=[name.split()[-1]])


def resolved(events):
    return next(event for event in events if 'resolution_status' in event)


def test_followup_uses_previous_procedure_from_server_history(client):
    procedure = setup_procedure(client)
    first = ask(client, 'Tôi muốn làm thủ tục ALPHA')
    second = ask(client, 'Hồ sơ cần chuẩn bị gồm những gì?', first[0]['conversation_id'])
    assert resolved(second)['procedure']['id'] == procedure['id']
    assert next(event['sources'] for event in second if 'sources' in event)


def test_new_named_procedure_takes_priority(client):
    setup_procedure(client)
    beta = setup_procedure(client, 'PROC-BETA', 'Thủ tục BETA')
    first = ask(client, 'ALPHA')
    second = ask(client, 'Hồ sơ BETA', first[0]['conversation_id'])
    assert resolved(second)['procedure']['id'] == beta['id']


def test_unknown_new_subject_and_followup_do_not_reuse_old_procedure(client):
    setup_procedure(client)
    first = ask(client, 'ALPHA')
    conversation_id = first[0]['conversation_id']
    unknown = ask(client, 'Tôi muốn thủ tục đăng ký vệ tinh', conversation_id)
    assert resolved(unknown)['resolution_status'] == 'not_found'
    followup = ask(client, 'Hồ sơ cần gì?', conversation_id)
    assert resolved(followup)['resolution_status'] == 'not_found'


def test_generic_question_without_history_requires_procedure(client):
    setup_procedure(client)
    assert resolved(ask(client, 'Hồ sơ cần chuẩn bị gì?'))['resolution_status'] == 'not_found'
