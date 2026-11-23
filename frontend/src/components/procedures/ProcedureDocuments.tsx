import { useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '../../services/api';
import { createExtractionDraft, documentMetadata } from '../../services/procedures';
import DocumentMetadataFields from './DocumentMetadataFields';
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
  const [preview, setPreview] = useState<{ title: string; chunks: { id: string; content: string; page_number: number | null }[] } | null>(null);
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = new FormData(event.currentTarget);
    const form = event.currentTarget;
    body.set('metadata', JSON.stringify(documentMetadata(body, (body.get('file') as File).name, procedure.jurisdiction)));
    setBusy(true); setError(''); setStage('Đang lưu tài liệu và gửi Colab bóc tách nội dung…');
    try {
      const result = await api<ProcedureImportResult>(`/procedures/${procedure.id}/documents`, { method: 'POST', body });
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
    <h2>Tài liệu của thủ tục: {procedure.name}</h2>
    <p className="small muted">Tệp bổ sung được gửi lên Colab để tạo đề xuất. Chỉ nội dung được duyệt mới được đưa vào phạm vi trả lời.</p>
    {error && <div className="alert error" role="alert">{error}</div>}
    {stage && <div role="status" className="alert">{stage}</div>}
    <form onSubmit={upload}><fieldset disabled={busy}>
      <label>Bổ sung tài liệu<input name="file" type="file" accept=".pdf,.docx,.txt,.md" required /></label>
      <DocumentMetadataFields />
      <button type="submit" className="primary">Upload và bóc tách trên Colab</button>
    </fieldset></form>
    <div className="procedure-files">{documents.map(document => <article className="document-card" key={document.id}>
      <strong>{document.title}</strong><p className="small muted">{document.chunk_count} đoạn · {document.status === 'active' ? 'Đang bật' : 'Lưu trữ'}</p>
      {document.file_url && <a href={document.file_url} target="_blank" rel="noreferrer">Mở tài liệu nguồn ↗</a>}
      <div className="document-actions">
        <button disabled={busy || document.status !== 'active'} onClick={() => action(document, 'extract')}>Bóc tách lại trên Colab</button>
        <button disabled={busy} onClick={() => action(document, 'preview')}>Xem nội dung</button>
        <button disabled={busy} onClick={() => action(document, 'reindex')}>Tạo lại vector</button>
        <button disabled={busy} onClick={() => action(document, 'status')}>{document.status === 'active' ? 'Lưu trữ' : 'Bật lại'}</button>
      </div>
    </article>)}</div>
    {preview && <div className="modal-backdrop" onClick={() => setPreview(null)}><section className="modal panel" role="dialog" aria-modal="true" aria-label={preview.title} onClick={event => event.stopPropagation()}>
      <button className="modal-close" onClick={() => setPreview(null)}>Đóng</button><h2>{preview.title}</h2>
      <p className="small muted">Tối đa 100 đoạn đầu.</p>{preview.chunks.map(chunk => <div className="preview-chunk" key={chunk.id}><strong>{chunk.page_number ? `Trang ${chunk.page_number}` : 'Đoạn nguồn'}</strong><p className="small">ID: {chunk.id}</p><p>{chunk.content}</p></div>)}
    </section></div>}
  </section>;
}
