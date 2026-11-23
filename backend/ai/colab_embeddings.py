"""Authenticated ViLegalBERT RPC; never imports torch or downloads weights locally."""
import re
from time import perf_counter
from urllib.parse import urlparse

import httpx
from flask import current_app
from pydantic import ValidationError

from ai.embedding_contract import EmbeddingProfile, EmbeddingProfileMismatch, EmbeddingProtocolError, EmbeddingServiceError, profile_id


def settings():
    config = current_app.config
    url = config['EMBEDDING_BASE_URL'].rstrip('/')
    parsed = urlparse(url)
    loopback = parsed.hostname in {'localhost', '127.0.0.1', '::1'}
    if not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or (parsed.scheme != 'https' and not (parsed.scheme == 'http' and loopback)):
        raise EmbeddingServiceError('EMBEDDING_BASE_URL cần HTTPS; HTTP chỉ dùng cho loopback để kiểm thử')
    if not config['EMBEDDING_API_KEY']:
        raise EmbeddingServiceError('Thiếu EMBEDDING_API_KEY của dịch vụ Colab')
    if not re.fullmatch(r'[0-9a-f]{64}', config['EMBEDDING_PROFILE_ID']):
        raise EmbeddingServiceError('Cần EMBEDDING_PROFILE_ID từ Colab; xem colab/README.md')
    if not config['EMBEDDING_MODEL'] or not 1 <= config['EMBEDDING_DIMENSIONS'] <= 8192:
        raise EmbeddingServiceError('Cần tên model và EMBEDDING_DIMENSIONS từ Colab')
    return url


def model_key():
    settings()
    config = current_app.config
    return f"colab_http:{config['EMBEDDING_MODEL']}:{config['EMBEDDING_PROFILE_ID']}"


def new_client():
    config = current_app.config
    timeout = config['EMBEDDING_TIMEOUT_SECONDS']
    return httpx.Client(
        timeout=httpx.Timeout(timeout, connect=min(10, timeout)), follow_redirects=False,
        headers={'Authorization': 'Bearer ' + config['EMBEDDING_API_KEY'], 'Accept': 'application/json'},
    )


def request_json(client, method, url, *, missing_message=None, **kwargs):
    try:
        response = client.request(method, url, **kwargs)
    except httpx.RequestError:
        raise EmbeddingServiceError('Không kết nối được Colab hoặc đã hết thời gian chờ; kiểm tra runtime và endpoint') from None
    if response.status_code == 404 and missing_message:
        raise EmbeddingServiceError(missing_message)
    if response.status_code in {401, 403}:
        raise EmbeddingServiceError('Colab từ chối API key; kiểm tra EMBEDDING_API_KEY')
    if response.status_code == 409:
        raise EmbeddingProfileMismatch('Profile trên Colab đã thay đổi; kiểm tra cấu hình và lập lại chỉ mục nếu model/pipeline đổi')
    if response.status_code != 200:
        raise EmbeddingServiceError(f'Dịch vụ embedding trả HTTP {response.status_code}; kiểm tra server Colab')
    try:
        body = response.json()
    except ValueError:
        raise EmbeddingProtocolError('Colab không trả JSON theo hợp đồng embedding') from None
    if not isinstance(body, dict):
        raise EmbeddingProtocolError('Response Colab phải là JSON object')
    return body


def validate_info(body):
    config = current_app.config
    try:
        profile = EmbeddingProfile.model_validate(body.get('profile')).model_dump()
    except ValidationError:
        raise EmbeddingProtocolError('Profile Colab không đúng hợp đồng ViLegalBERT v1') from None
    actual_id = profile_id(profile)
    if body.get('profile_id') != actual_id:
        raise EmbeddingProtocolError('Profile ID không khớp nội dung profile Colab')
    if actual_id != config['EMBEDDING_PROFILE_ID'] or profile['model'] != config['EMBEDDING_MODEL'] or profile['dimensions'] != config['EMBEDDING_DIMENSIONS']:
        raise EmbeddingProfileMismatch('Model, kích thước hoặc profile Colab khác cấu hình local; không trộn vector từ hai pipeline')
    return profile


def check_connection():
    url = settings()
    with new_client() as client:
        return validate_info(request_json(client, 'GET', url + '/info'))


def embed(texts, *, query=False):
    config = current_app.config
    url = settings()
    vectors = []
    with new_client() as client:
        current_app.logger.info('[Colab] Checking embedding profile')
        validate_info(request_json(client, 'GET', url + '/info'))
        size = config['EMBEDDING_BATCH_SIZE']
        for start in range(0, len(texts), size):
            batch = texts[start:start + size]
            started = perf_counter()
            current_app.logger.info('[Colab] Sending batch %d/%d (%d chunks); timeout=%ss', start // size + 1, (len(texts) + size - 1) // size, len(batch), config['EMBEDDING_TIMEOUT_SECONDS'])
            body = request_json(client, 'POST', url + '/embeddings', json={
                'model': config['EMBEDDING_MODEL'], 'profile_id': config['EMBEDDING_PROFILE_ID'],
                'input': batch, 'input_type': 'query' if query else 'document',
            })
            if body.get('profile_id') != config['EMBEDDING_PROFILE_ID'] or body.get('model') != config['EMBEDDING_MODEL'] or body.get('dimensions') != config['EMBEDDING_DIMENSIONS']:
                raise EmbeddingProfileMismatch('Response embedding khác profile/model/kích thước đã cấu hình')
            data = body.get('data')
            if not isinstance(data, list) or len(data) != len(batch) or any(not isinstance(entry, dict) or type(entry.get('index')) is not int for entry in data):
                raise EmbeddingProtocolError('Colab trả số lượng hoặc index embedding không hợp lệ')
            data.sort(key=lambda entry: entry['index'])
            if [entry['index'] for entry in data] != list(range(len(batch))):
                raise EmbeddingProtocolError('Colab trả index embedding trùng hoặc thiếu')
            for entry in data:
                vector = entry.get('embedding')
                if not isinstance(vector, list) or len(vector) != config['EMBEDDING_DIMENSIONS']:
                    raise EmbeddingProtocolError('Colab trả vector sai kích thước')
                vectors.append(vector)
            current_app.logger.info('[Colab] Batch %d/%d complete in %.1fs; progress %d/%d chunks', start // size + 1, (len(texts) + size - 1) // size, perf_counter() - started, len(vectors), len(texts))
    return vectors
