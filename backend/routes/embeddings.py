from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import func, select

from ai import embeddings, colab_embeddings
from ai.embedding_contract import EmbeddingServiceError
from extensions import db
from models.chunk import Chunk
from services.auth_service import require_staff

embeddings_bp = Blueprint('embeddings', __name__)


@embeddings_bp.before_request
def staff_only():
    if request.method != 'OPTIONS':
        require_staff()


@embeddings_bp.get('/embeddings/status')
def status():
    provider = current_app.config['EMBEDDING_PROVIDER']
    total = db.session.scalar(select(func.count()).select_from(Chunk))
    try:
        key = embeddings.model_key()
    except (EmbeddingServiceError, ValueError) as error:
        return jsonify(provider=provider, configured=False, message=str(error), total_chunks=total)
    matching = db.session.scalar(select(func.count()).select_from(Chunk).where(Chunk.embedding_model == key)) if key else 0
    return jsonify(provider=provider, configured=key is not None, model=current_app.config['EMBEDDING_MODEL'], profile_id=current_app.config['EMBEDDING_PROFILE_ID'] if provider == 'colab_http' else None, dimensions=current_app.config['EMBEDDING_DIMENSIONS'] if provider == 'colab_http' else None, total_chunks=total, chunks_matching_profile=matching, chunks_to_reindex=total - matching)


@embeddings_bp.post('/embeddings/check')
def check():
    if current_app.config['EMBEDDING_PROVIDER'] != 'colab_http':
        return jsonify(error='invalid_provider', message='Chọn EMBEDDING_PROVIDER=colab_http để kiểm tra kết nối Colab'), 400
    profile = colab_embeddings.check_connection()
    vectors = embeddings.embed(['Kiểm tra kết nối embedding tiếng Việt.'], query=True)
    return jsonify(status='ok', profile_id=current_app.config['EMBEDDING_PROFILE_ID'], profile=profile, dimensions=len(vectors[0]))
