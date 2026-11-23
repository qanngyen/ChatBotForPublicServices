import { api } from './api';
import type { ExtractionDraft, Link, Step, Requirement } from '../types/procedures';

export function documentMetadata(fields: FormData, title: string, jurisdiction: unknown) {
  const metadata: Record<string, unknown> = { title, jurisdiction: jurisdiction || null };
  for (const key of ['issuer', 'category', 'version', 'effective_from', 'effective_until', 'source_url']) {
    metadata[key] = String(fields.get(key) || '').trim() || null;
  }
  return metadata;
}

export function createExtractionDraft(procedureId: string, documentId: string) {
  return api<{ draft: ExtractionDraft }>(`/procedures/${procedureId}/extract`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ document_id: documentId }),
  });
}

/** Shared serialization for manual saves, draft saves and explicit approval. */
export function procedurePayload(fields: FormData, links: Link[], scopes: Record<string, string>,
  steps: Step[], requirements: Requirement[]): Record<string, unknown> {
  const value = (key: string) => String(fields.get(key) || '').trim();
  const list = (key: string) => value(key).split(/[\n,]/).map(item => item.trim()).filter(Boolean);
  const payload: Record<string, unknown> = {
    code: value('code'), name: value('name'), aliases: list('aliases'), status: value('status'),
    documents: links.map(link => {
      if (!(link.document_id in scopes)) return link;
      const ids = scopes[link.document_id].split(',').map(id => id.trim()).filter(Boolean);
      return { ...link, chunk_ids: ids.length ? ids : null };
    }),
    steps,
    requirements: requirements.map((item, index) => ({ ...item, display_order: index })),
    submission_methods: list('submission_methods'),
  };
  for (const key of ['description', 'jurisdiction', 'processing_agency', 'receiving_agency',
    'processing_time', 'fee', 'result_description', 'details_source_document_id']) {
    payload[key] = value(key) || null;
  }
  return payload;
}
