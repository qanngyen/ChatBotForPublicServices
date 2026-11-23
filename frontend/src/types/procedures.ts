import type { ProcedureSummary } from './index';

export type Link = { document_id: string; chunk_ids: string[] | null; role?: string };
export type Step = { step_number: number; name: string; description?: string | null; responsible_agency?: string | null; processing_time?: string | null; source_document_id: string; source_chunk_id?: string | null };
export type Requirement = { name: string; description?: string | null; quantity?: number | null; document_format?: string | null; notes?: string | null; is_required: boolean | null; display_order: number; source_document_id: string; source_chunk_id?: string | null };
export type Detail = ProcedureSummary & {
  description?: string | null; processing_agency?: string | null; receiving_agency?: string | null;
  processing_time?: string | null; fee?: string | null; submission_methods: string[]; result_description?: string | null;
  details_source_document_id?: string | null; documents: Link[]; steps: Step[]; requirements: Requirement[];
};

export type Evidence = { chunk_id: string; document_id: string; title: string; page_number: number | null; section: string | null; content: string };
export type ExtractionDraft = { id: string; procedure_id: string; document_id: string; status: string; method: string; proposal: Omit<Detail, 'id'>; warnings: string[]; evidence: { chunks: Evidence[]; groups: { field: string; label: string; candidates: { chunk_id: string; score: number | null }[] }[] } };
export type DraftSummary = { id: string; procedure_id: string; document_id: string; created_at: string };

export type ProcedureImportResult = { procedure: Detail; draft: ExtractionDraft | null; extraction_error: string | null };
