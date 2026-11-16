"""Deterministic offline retrieval/refusal baseline, never modifies the configured DB.

Use a real annotated corpus separately before assessing Vietnamese legal accuracy.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'backend'))
from app import create_app
from config import Config
from extensions import db
from services.auth_service import create_user


class EvalConfig(Config):
    TESTING = True
    LOCAL_DOCUMENTS_ENABLED = False
    GOOGLE_DRIVE_FOLDER_ID = ''
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    EMBEDDING_PROVIDER = 'disabled'
    ANSWER_MODE = 'extractive'
    PASSWORD_HASH_METHOD = 'scrypt:1024:8:1'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--questions', type=Path, default=ROOT / 'questions.jsonl')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    app = create_app(EvalConfig)
    with app.app_context():
        db.create_all()
        create_user('eval-staff', 'eval-test-password', 'Evaluation only', 'staff')
        db.session.commit()
    client = app.test_client()
    login = client.post('/api/auth/login', json={'username':'eval-staff','password':'eval-test-password'})
    if login.status_code != 200:
        raise RuntimeError('Evaluation login failed')
    client.environ_base['HTTP_X_CSRF_TOKEN'] = login.json['csrf_token']
    for index, fixture in enumerate(json.loads((ROOT / 'fixtures.json').read_text(encoding='utf-8')), 1):
        fixture['google_file_url'] = f'https://drive.google.com/file/d/TEST_ONLY_EVAL_{index}/view'
        response = client.post('/api/documents', json=fixture)
        if response.status_code != 201:
            raise RuntimeError('Could not create evaluation corpus')
        document_id = response.json['document']['id']
        response = client.post('/api/procedures', json={'code':f'EVAL-{index}', 'name':fixture['title'], 'aliases':[['GIAY_TO_ALPHA'], ['GIAY_TO_BETA'], ['GIAY_TO_GAMMA']][index - 1], 'documents':[{'document_id':document_id}]})
        if response.status_code != 201:
            raise RuntimeError('Could not create evaluation procedure catalog')
    results = []
    for line in args.questions.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        payload = {key: case[key] for key in ('jurisdiction', 'as_of') if key in case}
        payload['message'] = case['question']
        response = client.post('/api/search', json=payload)
        sources = response.json.get('sources', [])
        retrieval_pass = response.status_code == 200 and (not sources if case.get('expect_empty') else bool(sources) and sources[0]['title'] == case['expected_title'])
        answer = client.post('/api/chat', json=payload).get_data(as_text=True)
        stream_pass = answer.endswith('data: [DONE]\n\n')
        events = [json.loads(frame[6:]) for frame in answer.splitlines() if frame.startswith('data: ') and frame != 'data: [DONE]']
        reply = ''.join(event.get('delta', '') for event in events)
        grounded_pass = 'Chưa tìm thấy tài liệu' in reply if case.get('expect_empty') else '[1]' in reply
        results.append({'question': case['question'], 'retrieval_pass': retrieval_pass, 'grounded_pass': grounded_pass and stream_pass, 'passed': retrieval_pass and grounded_pass and stream_pass})
    report = {'mode': 'offline_lexical_extractive', 'passed': sum(result['passed'] for result in results), 'total': len(results), 'results': results}
    print(json.dumps(report, ensure_ascii=True, indent=2))
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if report['passed'] == report['total'] else 1


if __name__ == '__main__':
    sys.exit(main())
