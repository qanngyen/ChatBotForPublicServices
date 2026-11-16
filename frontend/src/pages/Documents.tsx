import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import type { DocumentRecord } from '../types';
import { api } from '../services/api';
import EmbeddingStatus from '../components/EmbeddingStatus';

export default function Documents({ documents, total, refresh, loadMore }: { documents: DocumentRecord[]; total: number; refresh: () => Promise<void>; loadMore: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [method, setMethod] = useState<'file' | 'text'>('file');
  const [storage, setStorage] = useState<{local: boolean; managed: boolean; authorized: boolean; folder_url: string | null} | null>(null);
  useEffect(() => { api<{local: boolean; managed: boolean; authorized: boolean; folder_url: string | null}>('/documents/storage').then(setStorage).catch(err => setError(err.message)); }, []);
  const [preview, setPreview] = useState<{ title: string; chunks: { id: string; content: string; page_number: number | null }[] } | null>(null);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const metadata: Record<string, string | null> = {};
    ['title', 'source_url', 'jurisdiction', 'category', 'issuer', 'procedure_code', 'version', 'effective_from', 'effective_until'].forEach(key => { metadata[key] = String(fields.get(key) || '').trim() || null; });
    setBusy(true); setError(''); setNotice('');
    try {
      let init: RequestInit;
      if (method === 'text') {
        init = { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...metadata, content: fields.get('content') }) };
      } else {
        const body = new FormData();
        body.set('file', fields.get('file')!); body.set('metadata', JSON.stringify(metadata));
        init = { method: 'POST', body };
      }
      const result = await api<{ created: boolean; document: DocumentRecord }>('/documents', init);
      await refresh();
      setNotice(result.created ? `Đã nhập “${result.document.title}” (${result.document.chunk_count} đoạn).` : 'Tài liệu và metadata này đã tồn tại, không tạo bản trùng.');
      form.reset();
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  async function action(document: DocumentRecord, kind: 'status' | 'delete' | 'preview' | 'reindex') {
    if (kind === 'delete' && !window.confirm(`Xóa tài liệu “${document.title}” và các đoạn đã lập chỉ mục?`)) return;
    setBusy(true); setError(''); setNotice('');
    try {
      if (kind === 'preview') {
        const result = await api<{ chunks: { id: string; content: string; page_number: number | null }[] }>(`/documents/${document.id}/chunks?limit=100`);
        setPreview({ title: document.title, chunks: result.chunks });
      } else if (kind === 'status') {
        await api(`/documents/${document.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status: document.status === 'active' ? 'archived' : 'active' }) });
        await refresh();
      } else if (kind === 'reindex') {
        await api(`/documents/${document.id}/reindex`, { method: 'POST' });
        await refresh();
        setNotice('Đã lập lại chỉ mục theo cấu hình embedding hiện tại.');
      } else {
        await api(`/documents/${document.id}`, { method: 'DELETE' });
        await refresh();
      }
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  return <div className="documents-page">
    <div className="eyebrow">KHO TRI THỨC</div><h1>Tài liệu làm căn cứ.</h1>
    <p className="muted">Nhập tài liệu và khai báo phạm vi áp dụng. Hệ thống chỉ tra cứu tài liệu đang bật và phù hợp ngày hiệu lực đã khai báo.</p>
    {error && <div role="alert" className="alert error">{error}</div>}
    {notice && <div role="status" className="alert success">{notice}</div>}
    <EmbeddingStatus refreshToken={documents} />
    <div className="documents-grid">
      <form onSubmit={upload} className="upload-form panel">
        <h2>Thêm tài liệu</h2>
        <div className="segmented"><button type="button" className={method === 'file' ? 'selected' : ''} onClick={() => setMethod('file')}>Tải tệp lên</button><button type="button" className={method === 'text' ? 'selected' : ''} onClick={() => setMethod('text')}>Dán văn bản</button></div>
        <fieldset disabled={busy}>
          <label>Tên tài liệu <input name="title" required maxLength={300} placeholder="Tên thủ tục hoặc văn bản" /></label>
          {method === 'file' ? <label className="file-input">Tệp nguồn · tối đa 16 MB<input type="file" name="file" accept=".txt,.md,.pdf,.docx" required /><span className="small muted">TXT/MD UTF-8, PDF có văn bản, DOCX. PDF scan cần OCR trước.</span></label> : <label>Nội dung<textarea name="content" required rows={7} maxLength={2000000} placeholder="Dán nguyên văn tài liệu nguồn…" /></label>}
          {!storage ? <p className="small muted">Đang kiểm tra nơi lưu tài liệu…</p> : storage.local ? <p className="small muted">Tài liệu được lưu trên máy chủ và dùng làm nguồn trích dẫn.</p> : storage.managed ? <p className="small">Tệp sẽ được lưu vào <a href={storage.folder_url!} target="_blank" rel="noreferrer">thư mục Google Drive ↗</a>. Link trích dẫn được tạo tự động cho từng tệp.{!storage.authorized && <span role="alert"> Chưa kết nối tài khoản Google; cần kết nối trước khi tải lên.</span>}</p> : <p role="alert" className="small">Chưa cấu hình nơi lưu tài liệu.</p>}
          <label>Link công bố gốc (nếu có)<input name="source_url" type="url" placeholder="https://…" maxLength={2000} /></label>
          <div className="form-row"><label>Địa bàn<input name="jurisdiction" maxLength={200} placeholder="Để trống nếu toàn quốc" /></label><label>Lĩnh vực<input name="category" maxLength={200} placeholder="Ví dụ: Hộ tịch" /></label></div>
          <details><summary className="metadata-toggle">Thông tin hiệu lực và cơ quan</summary>
            <label>Cơ quan ban hành / thực hiện<input name="issuer" maxLength={300} /></label>
            <div className="form-row"><label>Mã thủ tục<input name="procedure_code" maxLength={100} /></label><label>Phiên bản<input name="version" maxLength={100} /></label></div>
            <div className="form-row"><label>Hiệu lực từ<input name="effective_from" type="date" /></label><label>Hiệu lực đến<input name="effective_until" type="date" /></label></div>
          </details>
          <button className="primary wide" type="submit" disabled={busy}>{busy ? 'Đang xử lý…' : '↑ Nhập và lập chỉ mục'}</button>
        </fieldset>
      </form>
      <section className="document-list"><div className="list-heading"><h2>Đã nhập <span className="count">{total}</span></h2><button onClick={() => { refresh().catch(err => setError(err.message)); }} disabled={busy}>Làm mới</button></div>
        {documents.length === 0 && <div className="panel empty-docs">Kho tài liệu đang trống.<br /><span className="muted">Thêm tài liệu đầu tiên để bắt đầu tra cứu.</span></div>}
        {documents.map(document => <article className="document-card panel" key={document.id}>
          <div className="document-heading"><span className="doc-symbol">▤</span><div><h3>{document.title}</h3><p className="muted small">{document.jurisdiction || 'Toàn quốc / chưa khai báo'} · {document.chunk_count} đoạn</p></div><span className={`status ${document.status}`}>{document.status === 'active' ? 'Đang bật' : 'Đã lưu trữ'}</span></div>
          <div className="small muted">Hiệu lực: {document.effective_from || 'chưa khai báo'} → {document.effective_until || 'chưa khai báo'}</div>
          {(document.file_url || document.google_file_url) && <a className="small" href={document.file_url || document.google_file_url!} target="_blank" rel="noreferrer">Mở tài liệu nguồn ↗</a>}
          <div className="document-actions"><button disabled={busy} onClick={() => action(document, 'preview')}>Xem nội dung</button><button disabled={busy} onClick={() => action(document, 'status')}>{document.status === 'active' ? 'Lưu trữ' : 'Bật tra cứu'}</button><button disabled={busy} onClick={() => action(document, 'reindex')}>Lập lại chỉ mục</button><button className="danger-link" disabled={busy} onClick={() => action(document, 'delete')}>Xóa</button></div>
        </article>)}
        {documents.length < total && <button disabled={busy} onClick={async () => { setBusy(true); try { await loadMore(); } catch (err) { setError((err as Error).message); } finally { setBusy(false); } }}>Xem thêm · {documents.length}/{total}</button>}
      </section>
    </div>
    {preview && <div className="modal-backdrop" onClick={() => setPreview(null)}><section className="modal panel" role="dialog" aria-modal="true" aria-label={preview.title} onClick={event => event.stopPropagation()}><button className="modal-close" onClick={() => setPreview(null)} autoFocus>Đóng ✕</button><h2>{preview.title}</h2><p className="muted small">Tối đa 100 đoạn đầu. Sao chép ID để giới hạn phạm vi chunk hoặc dẫn nguồn chính xác trong thủ tục.</p>{preview.chunks.map((chunk, index) => <div className="preview-chunk" key={chunk.id}><strong>Đoạn {index + 1}{chunk.page_number ? ` · Trang ${chunk.page_number}` : ''}</strong><div className="small">ID: <code>{chunk.id}</code></div><p>{chunk.content}</p></div>)}</section></div>}
  </div>;
}
