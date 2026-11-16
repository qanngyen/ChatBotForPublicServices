"""Atomic document ingestion: validate -> extract -> chunk -> embed -> persist."""
import hashlib
import json
from time import perf_counter
from uuid import uuid4

from flask import current_app
from sqlalchemy.exc import IntegrityError

from extensions import db
from ingestion.indexer import embed_chunks
from ingestion.metadata_extractor import normalize_metadata
from ingestion.pipeline import prepare_document
from models.chunk import Chunk
from models.document import Document
from repositories.document_repository import by_checksum
from schemas.drive import drive_reference
from ai import embeddings
from services import drive_storage


def ingest(filename, data, metadata):
    started = perf_counter()
    log = current_app.logger
    job = uuid4().hex[:8]
    # No document body, metadata, credentials or remote response bodies in logs.
    def progress(message, *args):
        log.info('[ingest:%s +%.1fs] ' + message, job, perf_counter() - started, *args)
    progress('START received file (%d bytes)', len(data))
    try:
        return _ingest(filename, data, metadata, progress)
    except Exception as error:
        progress('FAILED (%s): %s', type(error).__name__,
                 'No successful ingestion; inspect the stage above and UI error.')
        raise


def _ingest(filename, data, metadata, progress):
    config = current_app.config
    progress('1/6 Validating metadata')
    validated = normalize_metadata(metadata)
    progress('2/6 Extracting text and splitting chunks')
    pages, chunks = prepare_document(filename, data, max_characters=config["MAX_DOCUMENT_CHARACTERS"], chunk_size=config["CHUNK_SIZE"], overlap=config["CHUNK_OVERLAP"])
    progress('2/6 Complete: %d pages/sections, %d chunks', len(pages), len(chunks))
    fingerprint = json.dumps({"pages": pages, "metadata": validated.model_dump(mode="json")}, sort_keys=True, ensure_ascii=False)
    local = config.get('LOCAL_DOCUMENTS_ENABLED', False)
    if local:
        fingerprint += 'local:' + hashlib.sha256(data).hexdigest()
    elif config.get('GOOGLE_DRIVE_FOLDER_ID'):
        fingerprint += config['GOOGLE_DRIVE_FOLDER_ID'] + hashlib.sha256(data).hexdigest()
    checksum = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()
    existing = by_checksum(checksum)
    if existing:
        progress('DONE duplicate found; reusing existing document')
        return existing, False
    progress('3/6 Embedding %d chunks (provider=%s)', len(chunks), config['EMBEDDING_PROVIDER'])
    indexed = embed_chunks(chunks)
    progress('3/6 Embedding complete')
    uploaded_id = None
    if local:
        progress('4/6 Saving original file locally')
        from pathlib import Path
        root = Path(config['DATA_DIR']) / 'raw'
        root.mkdir(parents=True, exist_ok=True)
        (root / checksum).write_bytes(data)
    elif config.get('GOOGLE_DRIVE_FOLDER_ID'):
        progress('4/6 Uploading original file to Google Drive')
        uploaded_id, validated.google_file_url = drive_storage.upload(filename, data)
        progress('4/6 Drive upload complete')
    else:
        progress('4/6 Using supplied Drive reference')
    file_id = drive_reference(validated.google_file_url)[1] if validated.google_file_url else None
    document = Document(**validated.model_dump(), google_file_id=file_id, filename=filename, checksum=checksum)
    document.chunks = [Chunk(position=index, **chunk) for index, chunk in enumerate(indexed)]
    db.session.add(document)
    try:
        progress('5/6 Saving document and %d chunks to database', len(indexed))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if uploaded_id:
            progress('Database write failed; cleaning up newly uploaded Drive file')
            drive_storage.trash(uploaded_id)
        existing = by_checksum(checksum)
        if existing:
            progress('DONE concurrent duplicate found; reusing existing document')
            return existing, False
        raise
    except Exception:
        db.session.rollback()
        if uploaded_id:
            progress('Database write failed; cleaning up newly uploaded Drive file')
            drive_storage.trash(uploaded_id)
        raise
    progress('6/6 DONE document saved and indexed')
    return document, True


def reindex(document):
    if embeddings.model_key() is None:
        raise ValueError('Chưa bật dịch vụ embedding; giữ nguyên vector đã lưu, không thể lập lại chỉ mục')
    chunks = list(document.chunks)
    indexed = embed_chunks([{"content": chunk.content, "section": chunk.section} for chunk in chunks])
    for chunk, values in zip(chunks, indexed):
        chunk.embedding = values["embedding"]
        chunk.embedding_model = values["embedding_model"]
        chunk.content_kind = values["content_kind"]
    db.session.commit()
    return len(chunks)
