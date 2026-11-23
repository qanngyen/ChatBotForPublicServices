"""ViLegalBERT encoder API for an interactive, permitted Colab runtime.

Heavy dependencies load only when constructing ViLegalBertEncoder, never on import.
"""
import hashlib
import importlib.metadata
import json
import re
import secrets
import threading
import unicodedata
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


def profile_id(profile):
    raw = json.dumps(profile, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def token_windows(token_ids, window_size):
    if window_size <= 0:
        raise ValueError('Invalid content window size')
    # Every content token is included exactly once; no silent 256-token truncation.
    return [token_ids[start:start + window_size] for start in range(0, len(token_ids), window_size)]


class ViLegalBertEncoder:
    def __init__(self, *, hf_token=None, model_id='ntphuc149/ViLegalBERT', model_revision='main', tokenizer_id='vinai/phobert-base-v2', tokenizer_revision='main', device=None):
        import torch
        from huggingface_hub import HfApi
        from transformers import AutoModel, AutoTokenizer
        from pyvi import ViTokenizer

        api = HfApi(token=hf_token)
        model_sha = api.model_info(model_id, revision=model_revision).sha
        tokenizer_sha = api.model_info(tokenizer_id, revision=tokenizer_revision).sha
        self.tokenizer = AutoTokenizer.from_pretrained(tokenizer_id, revision=tokenizer_sha, token=hf_token, use_fast=False, trust_remote_code=False)
        self.model = AutoModel.from_pretrained(model_id, revision=model_sha, token=hf_token, trust_remote_code=False)
        self.device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
        self.model = self.model.float().to(self.device).eval()
        self.torch = torch
        self.segment = ViTokenizer.tokenize
        self.max_length = 256
        self.window_size = self.max_length - self.tokenizer.num_special_tokens_to_add(pair=False)
        self.dimensions = int(self.model.config.hidden_size)
        libraries = {package: importlib.metadata.version(package) for package in ('transformers', 'torch', 'numpy', 'scikit-learn')}
        self.profile = {
            'implementation': 'vilegalbert-encoder-v1', 'model': model_id,
            'model_revision': model_sha, 'tokenizer': tokenizer_id, 'tokenizer_revision': tokenizer_sha,
            'segmenter': 'pyvi', 'segmenter_version': importlib.metadata.version('pyvi'),
            'preprocessing': 'nfc_whitespace_pyvi-v1', 'pooling': 'windowed_masked_mean-v1',
            'max_length': 256, 'window_overlap': 0, 'dimensions': self.dimensions,
            'normalized': True, 'dtype': 'float32', 'libraries': libraries,
        }
        self.profile_id = profile_id(self.profile)

    def encode(self, texts):
        torch = self.torch
        result = []
        with torch.inference_mode():
            for text in texts:
                text = re.sub(r'\s+', ' ', unicodedata.normalize('NFC', text)).strip()
                if not text:
                    raise ValueError('Empty input text')
                segmented = self.segment(text)
                ids = self.tokenizer.encode(segmented, add_special_tokens=False, truncation=False, verbose=False)
                windows = token_windows(ids, self.window_size)
                if not windows or len(windows) > 128:
                    raise ValueError('Input has no tokens or exceeds 128 token windows')
                summed = torch.zeros(self.dimensions, device=self.device, dtype=torch.float32)
                count = 0
                for start in range(0, len(windows), 8):
                    features = [self.tokenizer.prepare_for_model(window, add_special_tokens=True, return_attention_mask=True, return_special_tokens_mask=True, truncation=False) for window in windows[start:start + 8]]
                    batch = self.tokenizer.pad(features, padding=True, return_tensors='pt')
                    special = batch.pop('special_tokens_mask').to(self.device)
                    inputs = {key: batch[key].to(self.device) for key in ('input_ids', 'attention_mask')}
                    hidden = self.model(**inputs).last_hidden_state.float()
                    mask = inputs['attention_mask'].bool() & ~special.bool()
                    summed += (hidden * mask.unsqueeze(-1)).sum(dim=(0, 1))
                    count += int(mask.sum().item())
                if not count:
                    raise ValueError('Input has no content tokens')
                vector = summed / count
                norm = torch.linalg.vector_norm(vector)
                if not torch.isfinite(vector).all() or not torch.isfinite(norm) or norm.item() == 0:
                    raise ValueError('Invalid model embedding')
                result.append((vector / norm).cpu().tolist())
        return result


Text = Annotated[str, Field(min_length=1, max_length=16000)]


class EmbeddingRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    model: str = Field(min_length=1, max_length=200)
    profile_id: str = Field(pattern=r'^[0-9a-f]{64}$')
    input: list[Text] = Field(min_length=1, max_length=32)
    input_type: Literal['query', 'document']


def create_app(encoder, api_key):
    from fastapi import Depends, FastAPI, Header, HTTPException
    from fastapi.responses import JSONResponse

    if len(api_key) < 24:
        raise ValueError('Use an independent API key with at least 24 characters')
    app = FastAPI(title='ViLegalBERT Embeddings', docs_url=None, redoc_url=None, openapi_url=None)
    lock = threading.Lock()

    @app.middleware('http')
    async def body_limit(request, call_next):
        length = request.headers.get('content-length')
        maximum = 16 * 1024 * 1024 if request.url.path == '/v1/extract' else 2_000_000
        if length and (not length.isdigit() or int(length) > maximum):
            return JSONResponse({'detail': 'Invalid or oversized request'}, status_code=413)
        return await call_next(request)

    def authorized(authorization: str | None = Header(default=None)):
        if not authorization or not secrets.compare_digest(authorization, 'Bearer ' + api_key):
            raise HTTPException(status_code=401, detail='Invalid API key')

    @app.get('/health')
    def health():
        return {'status': 'ok'}

    @app.get('/v1/info', dependencies=[Depends(authorized)])
    def info():
        return {'profile': encoder.profile, 'profile_id': encoder.profile_id}

    @app.post('/v1/embeddings', dependencies=[Depends(authorized)])
    def embed(payload: EmbeddingRequest):
        if payload.model != encoder.profile['model'] or payload.profile_id != encoder.profile_id:
            raise HTTPException(status_code=409, detail='Model/profile mismatch')
        # Both input types deliberately use the exact same preprocessing and pooling.
        try:
            with lock:
                vectors = encoder.encode(payload.input)
        except ValueError:
            raise HTTPException(status_code=422, detail='Invalid text or model output') from None
        return {'model': encoder.profile['model'], 'profile_id': encoder.profile_id, 'dimensions': encoder.profile['dimensions'], 'data': [{'index': index, 'embedding': vector} for index, vector in enumerate(vectors)]}

    try:
        from .procedure_extraction import register_procedure_extraction
    except ImportError:
        from procedure_extraction import register_procedure_extraction
    register_procedure_extraction(app, encoder.encode, encoder.profile, encoder.profile_id, authorized, lock)
    return app
