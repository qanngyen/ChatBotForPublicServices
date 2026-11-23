"""Inputs for the local proposal/review workflow, not a Colab extraction API."""
from schemas.procedure import Identifier, InputModel


class ExtractionRequest(InputModel):
    document_id: Identifier
