"""Versioned contract shared conceptually with colab/embedding_server.py."""
import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EmbeddingProfile(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    implementation: Literal['vilegalbert-encoder-v1']
    model: str = Field(min_length=1, max_length=200)
    model_revision: str = Field(pattern=r'^[0-9a-f]{40}$')
    tokenizer: str = Field(min_length=1, max_length=200)
    tokenizer_revision: str = Field(pattern=r'^[0-9a-f]{40}$')
    segmenter: Literal['pyvi']
    segmenter_version: str = Field(min_length=1, max_length=50)
    preprocessing: Literal['nfc_whitespace_pyvi-v1']
    pooling: Literal['windowed_masked_mean-v1']
    max_length: Literal[256]
    window_overlap: Literal[0]
    dimensions: int = Field(gt=0, le=8192)
    normalized: Literal[True]
    dtype: Literal['float32']
    libraries: dict[str, str]


def profile_id(profile: dict) -> str:
    canonical = json.dumps(profile, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


class EmbeddingServiceError(RuntimeError):
    status_code = 503


class EmbeddingProtocolError(EmbeddingServiceError):
    status_code = 502


class EmbeddingProfileMismatch(EmbeddingServiceError):
    status_code = 409
