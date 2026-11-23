import { useCallback, useEffect, useRef, useState } from 'react';
import type { DocumentRecord, ProcedureSummary } from '../types';
import { api } from '../services/api';
import { useProcedureEditor } from '../hooks/useProcedureEditor';
import DraftReview from '../components/procedures/DraftReview';
import ProcedureContentEditor from '../components/procedures/ProcedureContentEditor';
import ProcedureDocuments from '../components/procedures/ProcedureDocuments';
import DocumentMetadataFields from '../components/procedures/DocumentMetadataFields';
import EmbeddingStatus from '../components/EmbeddingStatus';

interface Props {
  procedures: ProcedureSummary[];
  refresh: () => Promise<void>;
}

export default function Procedures({ procedures, refresh }: Props) {
  const { editing, links, setLinks, scopeInputs, setScopeInputs, steps, setSteps,
    requirements, setRequirements, busy, error, notice, formKey, review, drafts,
    reset, edit, save, loadDraft, rejectDraft, setBusy, imported } = useProcedureEditor({ refresh });
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [filesError, setFilesError] = useState('');
  const currentProcedure = useRef(editing?.id);
  currentProcedure.current = editing?.id;
  const refreshFiles = useCallback(async () => {
    if (!editing) { setDocuments([]); setFilesError(''); return; }
    const result = await api<{ documents: DocumentRecord[] }>(`/procedures/${editing.id}/documents`);
    if (currentProcedure.current !== editing.id) return;
    setDocuments(result.documents); setFilesError('');
  }, [editing?.id]);
  useEffect(() => { refreshFiles().catch(err => setFilesError(err.message)); }, [refreshFiles, formKey]);

  return <div className="documents-page procedures-page">
    <div className="eyebrow">QUẢN LÝ THỦ TỤC</div><h1>Thủ tục và tài liệu trong cùng một nơi.</h1>
    <p className="muted">Tạo thủ tục kèm tài liệu → Colab bóc tách và điền đề xuất → chỉnh sửa, duyệt và công bố.</p>
    <EmbeddingStatus refreshToken={documents} />
    {filesError && <div role="alert" className="alert error">{filesError}</div>}
    {error && <div className="alert error" role="alert">{error}</div>}{notice && <div className="alert success" role="status">{notice}</div>}
    {drafts.length > 0 && <section className="panel review-queue"><h2>Bản nháp chờ duyệt ({drafts.length})</h2>{drafts.map(draft => <button key={draft.id} disabled={busy} onClick={() => loadDraft(draft.id)}>{procedures.find(item => item.id === draft.procedure_id)?.name || draft.procedure_id} · {new Date(draft.created_at).toLocaleString('vi-VN')}</button>)}</section>}
    {review && <DraftReview review={review} busy={busy} reset={reset} rejectDraft={rejectDraft} />}
    {editing && <ProcedureDocuments procedure={editing} documents={documents} busy={busy} setBusy={setBusy} onImported={imported} onDraft={loadDraft} refresh={refreshFiles} />}
    <div className="procedure-layout">
      <section className="procedure-catalog"><h2>Danh mục ({procedures.length})</h2><button className="wide" onClick={reset} disabled={busy}>＋ Tạo thủ tục mới</button>{procedures.map(procedure => <button className={`procedure-choice ${editing?.id === procedure.id ? 'selected' : ''}`} key={procedure.id} disabled={busy} onClick={() => edit(procedure)}><strong>{procedure.name}</strong><span>{procedure.code} · {procedure.jurisdiction || 'Toàn quốc/chưa khai báo'} · {procedure.status === 'active' ? 'Đang bật' : 'Chưa công bố / lưu trữ'}</span></button>)}</section>
      <form className="panel procedure-form" onSubmit={save} key={formKey}>
        <fieldset disabled={busy}><h2>{review ? 'Chỉnh sửa và duyệt nội dung đề xuất' : editing ? 'Cập nhật thủ tục' : 'Tạo thủ tục và upload tài liệu'}</h2>
          <div className="form-row"><label>Mã thủ tục<input name="code" required maxLength={100} defaultValue={editing?.code} /></label>{editing && <label>Trạng thái<select name="status" defaultValue={editing.status}><option value="active">Đang bật</option><option value="archived">Chưa công bố / lưu trữ</option></select></label>}</div>
          <label>Tên thủ tục<input name="name" required maxLength={500} defaultValue={editing?.name} /></label>
          <label>Tên gọi khác để nhận diện<textarea name="aliases" rows={2} defaultValue={editing?.aliases.join('\n')} placeholder="Mỗi dòng một tên người dân thường dùng" /></label>
          <label>Địa bàn áp dụng<input name="jurisdiction" maxLength={200} defaultValue={editing?.jurisdiction || ''} placeholder="Để trống nếu toàn quốc/chưa khai báo" /></label>
          <label>Mô tả<textarea name="description" rows={2} maxLength={5000} defaultValue={editing?.description || ''} /></label>
          {!editing && <><label>Tài liệu của thủ tục (bắt buộc)<input name="file" type="file" required accept=".pdf,.docx,.txt,.md" /><span className="small muted">Tối đa 16 MB. PDF có văn bản, DOCX, TXT/MD UTF-8. Thủ tục mới chưa công bố cho đến khi được duyệt.</span></label><DocumentMetadataFields /></>}

          {editing && <ProcedureContentEditor editing={editing} review={review} documents={documents}
            links={links} setLinks={setLinks} scopeInputs={scopeInputs} setScopeInputs={setScopeInputs}
            steps={steps} setSteps={setSteps} requirements={requirements} setRequirements={setRequirements} />}
          {review && <button className="wide" type="submit" name="action" value="draft">Lưu chỉnh sửa bản nháp, chưa duyệt</button>}
          <button className="primary wide" type="submit" name="action" value="approve">{busy ? 'Đang xử lý, xem tiến độ trong terminal…' : review ? '✓ Duyệt và công bố nội dung thủ tục' : editing ? 'Lưu chỉnh sửa thủ tục' : 'Tạo thủ tục, upload và bóc tách trên Colab'}</button>
        </fieldset>
      </form>
    </div>
  </div>;
}
