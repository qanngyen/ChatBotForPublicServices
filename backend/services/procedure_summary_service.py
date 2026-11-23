"""Read-only summary from published, currently eligible procedure evidence."""
from ai.text import normalize
from services import answer_service, retrieval_service


def summarize(procedure):
    ranked = retrieval_service.search(
        procedure.name + ' giải thích điều kiện yêu cầu trình tự các bước lệ phí',
        procedure_id=procedure.id, top_k=20,
    )
    sources, data = answer_service.build(procedure, ranked)
    # These are source excerpts, not inferred conditions or generated legal advice.
    conditions = [
        {'text': source['content'], 'citation': source['citation']}
        for source in sources
        if source.get('evidence_type') == 'chunk'
        and any(term in normalize(source.get('section') or '') for term in ('dieu kien', 'yeu cau thuc hien'))
    ]
    details_citation = data['details'].get('citation')
    # A description is shown only when its approved general source remains eligible.
    description_source = next((source for source in sources if source['document_id'] == procedure.details_source_document_id), None)
    explanation = {'text': procedure.description, 'citation': description_source['citation']} if procedure.description and description_source else None
    return {
        'procedure': data['procedure'], 'as_of': data['as_of'],
        'explanation': explanation, 'conditions': conditions,
        'steps': sorted(data['steps'], key=lambda step: step['number']),
        'fee': {'text': data['details']['fee'], 'citation': details_citation} if data['details'].get('fee') else None,
        'sources': sources,
    }
