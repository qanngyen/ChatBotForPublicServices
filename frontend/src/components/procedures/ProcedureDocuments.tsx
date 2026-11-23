import { useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '../../services/api';
import { createExtractionDraft, documentMetadata } from '../../services/procedures';
import DocumentMetadataFields from './DocumentMetadataFields';
import ManagementDialog from './ManagementDialog';
import type { DocumentRecord } from '../../types';
import type { Detail, ProcedureImportResult } from '../../types/procedures';

interface Props {
  procedure: Detail; documents: DocumentRecord[]; busy: boolean;
  setBusy: (value: boolean) => void;
  onImported: (result: ProcedureImportResult) => Promise<void>;
  onDraft: (id: string) => Promise<void>;
  refresh: () => Promise<void>;
}

export default function ProcedureDocuments({ procedure, documents, busy, setBusy, onImported, onDraft, refresh }: Props) {
  const [error, setError] = useState('');
  const [stage, setStage] = useState('');
  const [uploadOpen, setUploadOpen] = useState(false);
  const [preview, setPreview] = useState<{ title: string; chunks: { id: string; content: string; page_number: number | null }[] } | null>(null);
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = new FormData(event.currentTarget);
    const form = event.currentTarget;
    body.set('metadata', JSON.stringify(documentMetadata(body, (body.get('file') as File).name, procedure.jurisdiction)));
    setBusy(true); setError(''); setStage('Đang lưu tài liệu và gửi Colab bóc tách nội dung…');
    try {
      const result = await api<ProcedureImportResult>(`/procedures/${procedure.id}/documents`, { method: 'POST', body });
      setUploadOpen(false);
      await onImported(result); await refresh(); form.reset();
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); setStage(''); }
  }
  async function action(document: DocumentRecord, kind: 'extract' | 'status' | 'reindex' | 'preview') {
    setBusy(true); setError(''); setStage(kind === 'extract' ? 'Colab đang bóc tách nội dung…' : 'Đang xử lý…');
    try {
      if (kind === 'extract') { const { draft } = await createExtractionDraft(procedure.id, document.id); await onDraft(draft.id); }
      else if (kind === 'preview') {
        const result = await api<{ chunks: { id: string; content: string; page_number: number | null }[] }>(`/documents/${document.id}/chunks?limit=100`);
        setPreview({ title: document.title, chunks: result.chunks });
      } else if (kind === 'status') {
        await api(`/documents/${document.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status: document.status === 'active' ? 'archived' : 'active' }) });
        await refresh();
      } else { await api(`/documents/${document.id}/reindex`, { method: 'POST' }); await refresh(); }
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); setStage(''); }
  }
  return <section className="panel procedure-documents">
    <div className="procedure-section-heading"><h2>Tài liệu nguồn</h2><button className="primary" onClick={() => { setError(''); setUploadOpen(true); }} disabled={busy}>＋ Thêm tài liệu</button></div>
    {!uploadOpen && error && <div className="alert error" role="alert">{error}</div>}
    {!uploadOpen && stage && <div role="status" className="alert">{stage}</div>}
    {!documents.length && <p className="muted">Chưa có tài liệu trong thủ tục này. Bấm Thêm tài liệu để upload.</p>}
    <div className="procedure-files">{documents.map(document => <article className="document-card" key={document.id}>
      <strong>{document.title}</strong><p className="small muted">{document.chunk_count} đoạn · {document.status === 'active' ? 'Đang bật' : 'Lưu trữ'}</p>
      {document.file_url && <a href={document.file_url} target="_blank" rel="noreferrer">Mở tài liệu nguồn</a>}
      <div className="document-actions">
        <button disabled={busy || document.status !== 'active'} onClick={() => action(document, 'extract')}>Bóc tách lại trên Colab</button>
        <button disabled={busy} onClick={() => action(document, 'preview')}>Xem nội dung</button>
        <button disabled={busy} onClick={() => action(document, 'reindex')}>Tạo lại vector</button>
        <button disabled={busy} onClick={() => action(document, 'status')}>{document.status === 'active' ? 'Lưu trữ' : 'Bật lại'}</button>
      </div>
    </article>)}</div>
    {uploadOpen && <ManagementDialog title="Thêm tài liệu vào thủ tục" busy={busy} onClose={() => setUploadOpen(false)}>
      <p className="muted">{procedure.name}</p>
      {error && <div className="alert error" role="alert">{error}</div>}
      {stage && <div role="status" className="alert">{stage}</div>}
      <form onSubmit={upload} className="procedure-form"><fieldset disabled={busy}>
        <label>Tài liệu nguồn<input name="file" type="file" accept=".pdf,.docx,.txt,.md" required /></label>
        <DocumentMetadataFields />
        <div className="management-dialog-actions"><button type="button" onClick={() => setUploadOpen(false)}>Hủy</button><button type="submit" className="primary">{busy ? 'Đang xử lý…' : 'Upload và tạo bản nháp'}</button></div>
      </fieldset></form>
    </ManagementDialog>}
    {preview && <ManagementDialog title={preview.title} onClose={() => setPreview(null)}>
      <p className="small muted">Tối đa 100 đoạn đầu.</p>{preview.chunks.map(chunk => <div className="preview-chunk" key={chunk.id}><strong>{chunk.page_number ? `Trang ${chunk.page_number}` : 'Đoạn nguồn'}</strong><p className="small">ID: {chunk.id}</p><p>{chunk.content}</p></div>)}
    </ManagementDialog>}
  </section>;
}
