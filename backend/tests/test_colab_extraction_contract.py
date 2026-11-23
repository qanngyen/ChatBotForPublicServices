import asyncio
import json
import threading
from pathlib import Path
from uuid import uuid4

import httpx

from tests.test_colab_embeddings import PROFILE, profile_id, info
from tests.test_extraction import extraction  # noqa: F401 - shared fixture


def test_remote_extract_requires_auth_profile_and_valid_source(colab_rpc):
    async def verify():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=colab_rpc), base_url='https://colab.example') as remote:
            payload = {'contract': 'procedure-extraction-v1', 'model': PROFILE['model'], 'profile_id': profile_id(PROFILE),
                'procedure': {'name': 'ALPHA', 'aliases': []}, 'document_id': str(uuid4()),
                'chunks': [{'id': str(uuid4()), 'position': 0, 'section': 'Trình tự thực hiện', 'content': 'Bước 1: Nộp hồ sơ ALPHA'}]}
            assert (await remote.post('/v1/extract', json=payload)).status_code == 401
            headers = {'Authorization': 'Bearer test-api-key-not-a-real-secret'}
            result = await remote.post('/v1/extract', json=payload, headers=headers)
            assert result.status_code == 200, result.text
            assert result.json()['steps'][0]['source_chunk_id'] == payload['chunks'][0]['id']
            payload['profile_id'] = 'f' * 64
            assert (await remote.post('/v1/extract', json=payload, headers=headers)).status_code == 409
            payload['profile_id'] = profile_id(PROFILE)
            payload['chunks'][0]['position'] = True
            assert (await remote.post('/v1/extract', json=payload, headers=headers)).status_code == 422
    asyncio.run(verify())


def test_local_rejects_unknown_remote_source_ids(client, extraction, monkeypatch):
    from colab.procedure_extraction import FIELD_QUERIES
    procedure, document = extraction
    body = {'contract': 'procedure-extraction-v1', 'method': 'vilegalbert_embeddings_structure_v1',
        'model': PROFILE['model'], 'profile_id': profile_id(PROFILE), 'selected_chunk_ids': ['not-a-source'],
        'steps': [], 'requirements': [], 'details': {}, 'warnings': [],
        'groups': [{'field': field, 'label': label, 'candidates': []} for field, label in FIELD_QUERIES.items()]}
    real_client = httpx.Client
    monkeypatch.setattr('ai.colab_extraction.new_client', lambda: real_client(transport=httpx.MockTransport(
        lambda request: info() if request.method == 'GET' else httpx.Response(200, json=body))))
    response = client.post(f"/api/procedures/{procedure['id']}/extract", json={'document_id': document['id']})
    assert response.status_code == 502
    assert client.get('/api/procedure-drafts').json['drafts'] == []


def test_notebook_addon_runs_without_reloading_model_and_is_idempotent(colab_rpc):
    from colab import procedure_extraction
    source = Path(procedure_extraction.__file__).read_text(encoding='utf-8')
    notebook = json.loads((Path(__file__).resolve().parents[2] / 'colab/ViLegalBERT_Colab_API.ipynb').read_text(encoding='utf-8'))
    cell = next(''.join(cell['source']) for cell in notebook['cells'] if 'COLAB_EXTRACTION_CELL' in ''.join(cell['source']))
    assert source in cell
    namespace = {'__name__': 'notebook_extraction_test', 'app': colab_rpc,
        'embed_texts': lambda texts: [[1., 0., 0.] for _ in texts], 'profile': PROFILE,
        'profile_id': profile_id(PROFILE), 'check_key': lambda: None, 'model_lock': threading.Lock()}
    exec(compile(cell, '<notebook-addon>', 'exec'), namespace)
    exec(compile(cell, '<notebook-addon>', 'exec'), namespace)
    assert sum(getattr(route, 'path', None) == '/v1/extract' for route in colab_rpc.routes) == 1
