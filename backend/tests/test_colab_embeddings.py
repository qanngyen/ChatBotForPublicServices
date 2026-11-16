import copy
import importlib.util
import json
import asyncio
from pathlib import Path

import httpx
import pytest

from ai import colab_embeddings, embeddings
from ai.embedding_contract import EmbeddingProfileMismatch, EmbeddingProtocolError, EmbeddingServiceError, profile_id
from extensions import db
from models.chunk import Chunk
from tests.helpers import DRIVE, catalog
from sqlalchemy import select

PROFILE = {
    'implementation':'vilegalbert-encoder-v1', 'model':'ntphuc149/ViLegalBERT',
    'model_revision':'a' * 40, 'tokenizer':'vinai/phobert-base-v2', 'tokenizer_revision':'b' * 40,
    'segmenter':'pyvi', 'segmenter_version':'0.1.1', 'preprocessing':'nfc_whitespace_pyvi-v1',
    'pooling':'windowed_masked_mean-v1', 'max_length':256, 'window_overlap':0,
    'dimensions':3, 'normalized':True, 'dtype':'float32',
    'libraries':{'transformers':'test', 'torch':'test', 'numpy':'test', 'scikit-learn':'test'},
}


@pytest.fixture
def colab_config(app):
    app.config.update(EMBEDDING_PROVIDER='colab_http', EMBEDDING_MODEL=PROFILE['model'], EMBEDDING_BASE_URL='https://colab.example/v1', EMBEDDING_API_KEY='test-api-key-not-a-real-secret', EMBEDDING_PROFILE_ID=profile_id(PROFILE), EMBEDDING_DIMENSIONS=3, EMBEDDING_BATCH_SIZE=2)
    return app


def mock_remote(monkeypatch, handler):
    real = httpx.Client
    monkeypatch.setattr(colab_embeddings, 'new_client', lambda: real(transport=httpx.MockTransport(handler), headers={'Authorization':'Bearer test-api-key-not-a-real-secret'}))


def info(profile=None):
    profile = profile or PROFILE
    return httpx.Response(200, json={'profile':profile, 'profile_id':profile_id(profile)})


def vector_response(request, vectors=None):
    payload = json.loads(request.content)
    vectors = vectors or [[3.0, 4.0, 0.0] for _ in payload['input']]
    return httpx.Response(200, json={'model':PROFILE['model'], 'profile_id':profile_id(PROFILE), 'dimensions':3, 'data':[{'index':index, 'embedding':vector} for index, vector in enumerate(vectors)]})


def test_colab_batches_query_document_flags_and_normalization(colab_config, monkeypatch):
    calls = []
    def handler(request):
        assert request.headers['Authorization'] == 'Bearer test-api-key-not-a-real-secret'
        if request.url.path.endswith('/info'):
            return info()
        payload = json.loads(request.content)
        calls.append(payload)
        assert payload['profile_id'] == profile_id(PROFILE)
        return vector_response(request)
    mock_remote(monkeypatch, handler)
    with colab_config.app_context():
        vectors = embeddings.embed(['một', 'hai', 'ba'])
        embeddings.embed(['câu hỏi'], query=True)
    assert vectors == [[0.6, 0.8, 0.0]] * 3
    assert [len(call['input']) for call in calls] == [2, 1, 1]
    assert [call['input_type'] for call in calls] == ['document', 'document', 'query']


def test_url_change_does_not_change_vector_identity(colab_config):
    with colab_config.app_context():
        before = embeddings.model_key()
        colab_config.config['EMBEDDING_BASE_URL'] = 'https://new-session.example/v1'
        assert embeddings.model_key() == before
        colab_config.config['EMBEDDING_PROFILE_ID'] = 'c' * 64
        assert embeddings.model_key() != before


def test_changed_or_forged_remote_profile_is_rejected(colab_config, monkeypatch):
    changed = copy.deepcopy(PROFILE)
    changed['model_revision'] = 'c' * 40
    mock_remote(monkeypatch, lambda request: info(changed))
    with colab_config.app_context(), pytest.raises(EmbeddingProfileMismatch):
        embeddings.embed(['text'])
    mock_remote(monkeypatch, lambda request: httpx.Response(200, json={'profile':PROFILE, 'profile_id':'f' * 64}))
    with colab_config.app_context(), pytest.raises(EmbeddingProtocolError):
        embeddings.embed(['text'])


@pytest.mark.parametrize('bad_vector', [[1.0], [0, 0, 0], [True, 1, 0], ['1', 0, 0]])
def test_bad_vectors_are_not_stored(colab_config, monkeypatch, bad_vector):
    mock_remote(monkeypatch, lambda request: info() if request.method == 'GET' else vector_response(request, [bad_vector]))
    with colab_config.app_context(), pytest.raises(EmbeddingProtocolError):
        embeddings.embed(['text'])


def test_profile_cannot_change_between_info_and_batch(colab_config, monkeypatch):
    def handler(request):
        if request.method == 'GET':
            return info()
        body = json.loads(vector_response(request).content)
        body['profile_id'] = 'd' * 64
        return httpx.Response(200, json=body)
    mock_remote(monkeypatch, handler)
    with colab_config.app_context(), pytest.raises(EmbeddingProfileMismatch):
        embeddings.embed(['text'])


@pytest.mark.parametrize('status', [401, 403, 429, 500, 502])
def test_http_failures_hide_upstream_details(colab_config, monkeypatch, status):
    mock_remote(monkeypatch, lambda request: httpx.Response(status, text='upstream-secret-and-internals'))
    with colab_config.app_context(), pytest.raises(EmbeddingServiceError) as error:
        embeddings.embed(['text'])
    assert 'upstream-secret' not in str(error.value)


def test_timeout_is_actionable_and_has_no_url_or_key(colab_config, monkeypatch):
    def handler(request):
        raise httpx.ReadTimeout('secret server info', request=request)
    mock_remote(monkeypatch, handler)
    with colab_config.app_context(), pytest.raises(EmbeddingServiceError) as error:
        embeddings.embed(['text'])
    assert 'Colab' in str(error.value) and 'secret' not in str(error.value)


def test_failed_reindex_keeps_previous_vectors(colab_config, client, monkeypatch):
    colab_config.config['EMBEDDING_PROVIDER'] = 'disabled'
    doc = client.post('/api/documents', json={'title':'Source', 'google_file_url':DRIVE, 'content':'Thành phần hồ sơ\nTài liệu mô phỏng.'}).json['document']
    with colab_config.app_context():
        chunk = db.session.scalar(select(Chunk))
        chunk.embedding, chunk.embedding_model = [1.0, 0.0, 0.0], 'previous-profile'
        db.session.commit()
    colab_config.config['EMBEDDING_PROVIDER'] = 'colab_http'
    mock_remote(monkeypatch, lambda request: httpx.Response(503))
    response = client.post('/api/documents/' + doc['id'] + '/reindex')
    assert response.status_code == 503
    with colab_config.app_context():
        chunk = db.session.scalar(select(Chunk))
        assert chunk.embedding == [1.0, 0.0, 0.0] and chunk.embedding_model == 'previous-profile'


def test_unknown_procedure_does_not_contact_colab(colab_config, client, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('Do not contact Colab before identifying a procedure')
    monkeypatch.setattr(colab_embeddings, 'new_client', forbidden)
    assert client.post('/api/search', json={'message':'unknown'}).json['sources'] == []


def test_staff_status_and_check_do_not_expose_api_key(colab_config, client, monkeypatch):
    mock_remote(monkeypatch, lambda request: info() if request.method == 'GET' else vector_response(request))
    status = client.get('/api/embeddings/status')
    assert status.status_code == 200 and status.json['configured'] is True
    assert 'test-api-key' not in status.get_data(as_text=True)
    assert client.post('/api/embeddings/check').json['status'] == 'ok'
    outsider = colab_config.test_client()
    registered = outsider.post('/api/auth/register', json={'username':'colab-citizen','password':'test-pass-123','full_name':'Test'})
    outsider.environ_base['HTTP_X_CSRF_TOKEN'] = registered.json['csrf_token']
    assert outsider.get('/api/embeddings/status').status_code == 403
    assert outsider.post('/api/embeddings/check').status_code == 403


def test_remote_server_contract_with_fake_encoder(colab_config):
    pytest.importorskip('fastapi')
    module = load_colab_module()
    class FakeEncoder:
        profile = PROFILE
        profile_id = profile_id(PROFILE)
        def encode(self, texts):
            return [[1.0, 0.0, 0.0] for _ in texts]
    server = module.create_app(FakeEncoder(), 'test-api-key-not-a-real-secret')
    async def verify():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server), base_url='https://test.example') as remote:
            assert (await remote.get('/v1/info')).status_code == 401
            headers = {'Authorization':'Bearer test-api-key-not-a-real-secret'}
            assert (await remote.get('/v1/info', headers=headers)).json()['profile_id'] == profile_id(PROFILE)
            payload = {'model':PROFILE['model'], 'profile_id':profile_id(PROFILE), 'input':['Một câu tiếng Việt'], 'input_type':'query'}
            response = await remote.post('/v1/embeddings', json=payload, headers=headers)
            assert response.status_code == 200 and response.json()['dimensions'] == 3
            payload['profile_id'] = 'f' * 64
            assert (await remote.post('/v1/embeddings', json=payload, headers=headers)).status_code == 409
    asyncio.run(verify())


def test_full_local_to_colab_api_contract_without_weights(colab_config, client, monkeypatch):
    pytest.importorskip('fastapi')
    module = load_colab_module()
    class FakeEncoder:
        profile = PROFILE
        profile_id = profile_id(PROFILE)
        def encode(self, texts):
            return [[1.0, 0.0, 0.0] for _ in texts]
    server = module.create_app(FakeEncoder(), 'test-api-key-not-a-real-secret')
    async def forward(request):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=server), base_url='https://test.example') as remote:
            response = await remote.request(request.method, request.url.path, content=request.content, headers=dict(request.headers))
            return httpx.Response(response.status_code, content=response.content, headers={'Content-Type':'application/json'})
    mock_remote(monkeypatch, lambda request: asyncio.run(forward(request)))
    response = client.post('/api/documents', json={'title':'Nguồn Colab', 'google_file_url':DRIVE, 'content':'Thành phần hồ sơ\nDữ liệu mô phỏng.'})
    assert response.status_code == 201, response.json
    document_id = response.json['document']['id']
    procedure = catalog(client, [document_id])
    result = client.post('/api/search', json={'message':'semantic query', 'procedure_id':procedure['id']})
    assert result.status_code == 200
    assert result.json['sources'][0]['document_id'] == document_id
    with colab_config.app_context():
        assert db.session.scalar(select(Chunk)).embedding_model == embeddings.model_key()


@pytest.mark.parametrize('url', ['http://remote.example/v1', 'https://user:password@remote.example/v1', 'https://remote.example/v1?token=secret'])
def test_remote_key_not_sent_to_unsafe_url(colab_config, url):
    colab_config.config['EMBEDDING_BASE_URL'] = url
    with colab_config.app_context(), pytest.raises(EmbeddingServiceError):
        embeddings.model_key()


def test_partial_batch_failure_does_not_partially_reindex(colab_config, client, monkeypatch):
    colab_config.config['EMBEDDING_PROVIDER'] = 'disabled'
    content = 'Trình tự thực hiện\nBước mô phỏng.\nThành phần hồ sơ\nGiấy tờ mô phỏng.'
    doc = client.post('/api/documents', json={'title':'Two chunks', 'google_file_url':DRIVE, 'content':content}).json['document']
    with colab_config.app_context():
        chunks = list(db.session.scalars(select(Chunk)))
        assert len(chunks) == 2
        for chunk in chunks:
            chunk.embedding, chunk.embedding_model = [0.0, 1.0, 0.0], 'previous'
        db.session.commit()
    colab_config.config.update(EMBEDDING_PROVIDER='colab_http', EMBEDDING_BATCH_SIZE=1)
    posts = []
    def handler(request):
        if request.method == 'GET':
            return info()
        posts.append(request)
        return vector_response(request) if len(posts) == 1 else httpx.Response(503)
    mock_remote(monkeypatch, handler)
    assert client.post('/api/documents/' + doc['id'] + '/reindex').status_code == 503
    assert len(posts) == 2
    with colab_config.app_context():
        assert all(chunk.embedding_model == 'previous' and chunk.embedding == [0.0, 1.0, 0.0] for chunk in db.session.scalars(select(Chunk)))


def test_disabled_reindex_does_not_erase_existing_vectors(app, client):
    doc = client.post('/api/documents', json={'title':'Source', 'google_file_url':DRIVE, 'content':'Văn bản mô phỏng.'}).json['document']
    with app.app_context():
        chunk = db.session.scalar(select(Chunk))
        chunk.embedding, chunk.embedding_model = [1.0, 0.0, 0.0], 'previous'
        db.session.commit()
    assert client.post('/api/documents/' + doc['id'] + '/reindex').status_code == 400
    with app.app_context():
        chunk = db.session.scalar(select(Chunk))
        assert chunk.embedding == [1.0, 0.0, 0.0] and chunk.embedding_model == 'previous'


def load_colab_module():
    path = Path(__file__).resolve().parents[2] / 'colab' / 'embedding_server.py'
    spec = importlib.util.spec_from_file_location('colab_embedding_server', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_windows_cover_long_document_and_profile_hash_is_identical():
    module = load_colab_module()
    ids = list(range(1200))
    windows = module.token_windows(ids, 254)
    assert [token for window in windows for token in window] == ids
    assert all(len(window) <= 254 for window in windows)
    assert module.profile_id(PROFILE) == profile_id(PROFILE)
