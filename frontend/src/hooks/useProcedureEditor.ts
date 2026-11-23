import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '../services/api';
import { procedurePayload, documentMetadata } from '../services/procedures';
import type { ProcedureSummary } from '../types';
import type { Detail, Link, Step, Requirement, ExtractionDraft, DraftSummary, ProcedureImportResult } from '../types/procedures';

interface Options {
  refresh: () => Promise<void>;
}

export function useProcedureEditor({ refresh }: Options) {
  const [editing, setEditing] = useState<Detail | null>(null);
  const [links, setLinks] = useState<Link[]>([]);
  const [scopeInputs, setScopeInputs] = useState<Record<string, string>>({});
  const [steps, setSteps] = useState<Step[]>([]);
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [formKey, setFormKey] = useState(0);
  const [review, setReview] = useState<ExtractionDraft | null>(null);
  const [drafts, setDrafts] = useState<DraftSummary[]>([]);

  async function refreshDrafts() {
    const result = await api<{ drafts: DraftSummary[] }>('/procedure-drafts?limit=100');
    setDrafts(result.drafts);
  }
  function applyDetail(detail: Detail) {
    setEditing(detail); setScopeInputs({});
    setLinks(detail.documents.map(link => ({ document_id: link.document_id, chunk_ids: link.chunk_ids, role: link.role })));
    setSteps(detail.steps.map(({ step_number, name, description, responsible_agency, processing_time, source_document_id, source_chunk_id }) => ({ step_number, name, description, responsible_agency, processing_time, source_document_id, source_chunk_id })));
    setRequirements(detail.requirements.map(({ name, description, quantity, document_format, notes, is_required, display_order, source_document_id, source_chunk_id }) => ({ name, description, quantity, document_format, notes, is_required, display_order, source_document_id, source_chunk_id })));
    setFormKey(key => key + 1);
  }
  async function imported(result: ProcedureImportResult) {
    await Promise.all([refresh(), refreshDrafts()]);
    if (result.draft) {
      setReview(result.draft); applyDetail({ ...result.draft.proposal, id: result.draft.procedure_id });
    } else {
      setReview(null); applyDetail(result.procedure);
      setError(result.extraction_error || 'Tài liệu đã lưu nhưng chưa bóc tách được; hãy thử lại từ tài liệu của thủ tục.');
    }
  }
  async function loadDraft(id: string) {
    setBusy(true); setError(''); setNotice('');
    try {
      const { draft } = await api<{ draft: ExtractionDraft }>(`/procedure-drafts/${id}`);
      if (draft.status !== 'pending') throw new Error('Bản nháp này đã được xử lý.');
      setReview(draft); applyDetail({ ...draft.proposal, id: draft.procedure_id });
      return draft;
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  useEffect(() => { refreshDrafts().catch(err => setError(err.message)); }, []);

  function reset() { setReview(null); setEditing(null); setLinks([]); setScopeInputs({}); setSteps([]); setRequirements([]); setError(''); setNotice(''); setFormKey(key => key + 1); }
  async function edit(procedure: ProcedureSummary) {
    setBusy(true); setError(''); setNotice('');
    try {
      const { procedure: detail } = await api<{ procedure: Detail }>(`/procedures/${procedure.id}`);
      setReview(null);
      applyDetail(detail);
      return detail;
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const saveOnly = Boolean(review && submitter?.value === 'draft');
    if (review && !saveOnly && requirements.some(item => item.is_required === null)) {
      setError('Cần duyệt tính bắt buộc của từng giấy tờ trước khi áp dụng. Bạn vẫn có thể lưu bản nháp để sửa sau.'); return;
    }
    const fields = new FormData(event.currentTarget);
    const payload = procedurePayload(fields, links, scopeInputs, steps, requirements);
    setBusy(true); setError(''); setNotice('');
    try {
      if (!editing) {
        const file = fields.get('file');
        if (!(file instanceof File) || !file.size) throw new Error('Cần upload tài liệu của thủ tục.');
        const body = new FormData();
        body.set('file', file);
        body.set('procedure', JSON.stringify(Object.fromEntries(['code', 'name', 'aliases', 'description', 'jurisdiction'].map(key => [key, payload[key]]))));
        body.set('metadata', JSON.stringify(documentMetadata(fields, file.name, payload.jurisdiction)));
        const result = await api<ProcedureImportResult>('/procedures/import', { method: 'POST', body });
        await imported(result);
        return result;
      }
      if (saveOnly && review) {
        const { draft } = await api<{ draft: ExtractionDraft }>(`/procedure-drafts/${review.id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
        setReview(draft); await refreshDrafts(); setNotice('Đã lưu chỉnh sửa bản nháp, chưa áp dụng vào chatbot.'); return;
      }
      const result = await api<{ procedure: Detail }>(review ? `/procedure-drafts/${review.id}/approve` : `/procedures${editing ? '/' + editing.id : ''}`, { method: review ? 'POST' : editing ? 'PUT' : 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      await Promise.all([refresh(), refreshDrafts()]); reset(); setNotice(review ? 'Đã duyệt bản nháp. Nội dung và nguồn đã được áp dụng cho thủ tục.' : 'Đã lưu thủ tục.');
      return { procedure: result.procedure, draft: null, extraction_error: null };
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  async function rejectDraft() {
    if (!review || !window.confirm('Từ chối bản nháp này? Nội dung thủ tục hiện tại sẽ được giữ nguyên.')) return false;
    setBusy(true); setError('');
    try { await api(`/procedure-drafts/${review.id}/reject`, { method: 'POST' }); await refreshDrafts(); reset(); setNotice('Đã từ chối bản nháp; nội dung thủ tục không thay đổi.'); return true; }
    catch (err) { setError((err as Error).message); return false; } finally { setBusy(false); }
  }
  return { editing, links, setLinks, scopeInputs, setScopeInputs, steps, setSteps, setBusy, imported,
    requirements, setRequirements, busy, error, notice, formKey, review, drafts,
    reset, edit, save, loadDraft, rejectDraft, refreshDrafts };
}
