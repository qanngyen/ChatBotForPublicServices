"""Validate operator-supplied metadata; do not infer legal validity from text."""
from schemas.document import DocumentMetadata
from flask import current_app


def normalize_metadata(metadata: dict) -> DocumentMetadata:
    return DocumentMetadata.model_validate(metadata, context={'managed_drive': bool(current_app.config.get('GOOGLE_DRIVE_FOLDER_ID')), 'local_documents': current_app.config.get('LOCAL_DOCUMENTS_ENABLED', False)})
