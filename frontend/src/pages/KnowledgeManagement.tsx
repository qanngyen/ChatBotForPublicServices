import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import ManagementDialog from '../components/procedures/ManagementDialog';
import { api } from '../services/api';
import { navigate } from '../services/navigation';

type DocumentRow = { id: string; title: string; status: string; file_url: string };
type ProcedureRow = { id: string; name: string; description?: string | null; status?: string };
type Kind = 'documents' | 'procedures';
type DocumentDetail = DocumentRow & {
  chunk_count: number;
  procedures: ProcedureRow[];
  references: { id: string; citations: string[]; document: DocumentRow | null }[];
};
const fields = [
  ['applicable_subjects', 'Đối tượng được đăng ký'],
  ['prerequisites', 'Điều kiện thực hiện'],
  ['fee', 'Lệ phí'],
  ['processing_time', 'Các mốc thời gian'],
  ['required_documents', 'Hồ sơ cần chuẩn bị'],
  ['receiving_agency', 'Cơ quan nhận hồ sơ'],
  ['process_description', 'Tổng hợp quy trình'],
] as const;
type Values = Partial<Record<typeof fields[number][0], string | null>>;
type Draft = { id: string; completed: number; total: number; values: Values; field_warnings?: Record<string, string> };
type ProcedureDetail = {
  procedure: ProcedureRow & Values;
  knowledge: { procedure: number; shared: number } | null;
  draft: Draft | null;
};
const json = (data: object, signal?: AbortSignal): RequestInit => ({
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data), signal,
});

const warningLabels: Record<string, string> = {
  invalid_format: 'Qwen trả sai định dạng. Đã giữ nội dung để bạn kiểm tra.',
  empty: 'Qwen không trả nội dung cho trường này.',
  unverified: 'Nội dung chưa được liên kết với đoạn nguồn hợp lệ.',
  no_sources: 'Chưa tìm được đoạn nguồn cho trường này.',
  skipped: 'Đã bỏ qua trường này.',
};

function ValuesList({ values, warnings }: { values: Values; warnings?: Draft['field_warnings'] }) {
  return <dl className="manage-values">{fields.map(([key, label]) => <div key={key}>
    <dt>{label}</dt><dd>{values[key] || 'Chưa có thông tin'}</dd>
    {warnings?.[key] && <dd className="small muted">{warningLabels[warnings[key]]}</dd>}
  </div>)}</dl>;
}

export default function KnowledgeManagement({ kind, id, onPublish }: {
  kind: Kind; id?: string; onPublish: () => Promise<void>;
}) {
  const isDocuments = kind === 'documents';
  const label = isDocuments ? 'tài liệu' : 'thủ tục';
  const route = `/${kind}`;
  const base = `/manage${route}`;
  const detailPath = id ? `${base}/${id}` : base;
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  const [procedures, setProcedures] = useState<ProcedureRow[]>([]);
  const [documentDetail, setDocumentDetail] = useState<DocumentDetail | null>(null);
  const [procedureDetail, setProcedureDetail] = useState<ProcedureDetail | null>(null);
  const [adding, setAdding] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const controller = useRef<AbortController>(null);
  const generation = useRef<{ index: number; controller: AbortController } | null>(null);

  useEffect(() => {
    const request = new AbortController();
    controller.current = request;
    const { signal } = request;
    async function load() {
      try {
        if (id && isDocuments) {
          const result = await api<{ document: DocumentDetail }>(detailPath, { signal });
          setDocumentDetail(result.document);
        } else if (id) {
          setProcedureDetail(await api<ProcedureDetail>(detailPath, { signal }));
        } else {
          const loaded: { documents: DocumentRow[]; procedures: ProcedureRow[] } = { documents: [], procedures: [] };
          let total = 0;
          do {
            const items = loaded[kind];
            const result = await api<{ documents?: DocumentRow[]; procedures?: ProcedureRow[]; total: number }>(
              `${base}?limit=100&offset=${items.length}`, { signal },
            );
            const batch = result[kind] || [];
            if (!batch.length) break;
            if (kind === 'documents') loaded.documents.push(...(result.documents || []));
            else loaded.procedures.push(...(result.procedures || []));
            total = result.total;
          } while (loaded[kind].length < total);
          setDocuments(loaded.documents); setProcedures(loaded.procedures);
        }
      } catch (err) { if (!signal.aborted) setError((err as Error).message); }
      finally { if (!signal.aborted) setLoading(false); }
    }
    void load();
    return () => request.abort();
  }, [base, detailPath, id, isDocuments, kind]);

  async function run(message: string, task: (signal?: AbortSignal) => Promise<void>) {
    if (busy) return;
    const signal = controller.current?.signal;
    setBusy(message); setError(''); setNotice('');
    try { await task(signal); }
    catch (err) { if (!signal?.aborted) setError((err as Error).message); }
    finally { if (!signal?.aborted) setBusy(''); }
  }

  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void run(isDocuments ? 'Đang xây cấu trúc, chia đoạn và vector hóa…' : 'Đang tạo thủ tục…', async signal => {
      if (isDocuments) {
        const { document } = await api<{ document: DocumentRow }>(base, { method: 'POST', body: form, signal });
        navigate(`${route}/${document.id}`);
      } else {
        const { procedure } = await api<{ procedure: ProcedureRow }>(
          base, json({ name: form.get('name'), description: form.get('description') }, signal),
        );
        navigate(`${route}/${procedure.id}`);
      }
    });
  }

  function buildKnowledge() {
    void run('Đang tìm vùng và tạo bộ tri thức…', async signal => {
      await api(`${detailPath}/knowledge`, json({}, signal));
      setProcedureDetail(await api<ProcedureDetail>(detailPath, { signal }));
      setNotice('Đã tạo bộ tri thức cho thủ tục.');
    });
  }

  async function generateDraft() {
    if (!procedureDetail || busy || generation.current || !controller.current) return;
    const task = { index: procedureDetail.draft?.completed || 0, controller: new AbortController() };
    const signal = AbortSignal.any([controller.current.signal, task.controller.signal]);
    generation.current = task;
    setError(''); setNotice('');
    try {
      let draft = procedureDetail.draft;
      for (let index = task.index; index < (draft?.total || fields.length);) {
        task.index = index;
        setBusy(`Đang xử lý ${index + 1}/${fields.length} · ${fields[index][1]}`);
        const result: { draft: Draft } = await api(`${detailPath}/draft`, json({ completed: index }, signal));
        if (signal.aborted) return;
        draft = result.draft;
        if (draft.completed <= index) throw new Error('Tiến độ bản nháp chưa cập nhật. Hãy thử lại.');
        index = draft.completed;
        setProcedureDetail(previous => previous && { ...previous, draft });
      }
      setReviewing(true);
    } catch (err) {
      if (!signal.aborted) setError((err as Error).message);
    } finally {
      if (generation.current === task) {
        generation.current = null;
        if (!signal.aborted) setBusy('');
      }
    }
  }

  async function skipField() {
    const task = generation.current;
    if (!task) return;
    generation.current = null;
    task.controller.abort();
    const signal = controller.current?.signal;
    setBusy('Đang mở bản nháp…'); setError('');
    try {
      const { draft } = await api<{ draft: Draft }>(`${detailPath}/draft`, json({
        completed: task.index, skip: true,
      }, signal));
      setProcedureDetail(previous => previous && { ...previous, draft });
      setReviewing(true);
    } catch (err) { if (!signal?.aborted) setError((err as Error).message); }
    finally { if (!signal?.aborted) setBusy(''); }
  }

  function decide(decision: 'approve' | 'reject') {
    const draft = procedureDetail?.draft;
    if (!draft) return;
    void run(decision === 'approve' ? 'Đang lưu…' : 'Đang bỏ bản nháp…', async signal => {
      const { procedure } = await api<{ procedure: ProcedureDetail['procedure'] }>(
        `${detailPath}/draft/${draft.id}/${decision}`,
        json(decision === 'approve' && draft.completed < draft.total ? { allow_partial: true } : {}, signal),
      );
      setProcedureDetail(previous => previous && { ...previous, procedure, draft: null });
      setReviewing(false);
      setNotice(decision === 'approve' ? 'Đã duyệt và lưu thông tin thủ tục.' : 'Đã bỏ bản nháp.');
      if (decision === 'approve') void onPublish().catch(() => undefined);
    });
  }

  function publish(procedureId: string) {
    void run('Đang công bố thủ tục…', async signal => {
      const { procedure } = await api<{ procedure: ProcedureDetail['procedure'] }>(
        `${base}/${procedureId}/publish`, json({}, signal),
      );
      setProcedures(previous => previous.map(row => row.id === procedure.id ? procedure : row));
      setProcedureDetail(previous => previous && { ...previous, procedure });
      setNotice(`Đã công bố thủ tục “${procedure.name}”.`);
      void onPublish().catch(() => undefined);
    });
  }

  function publication(row: ProcedureRow) {
    return row.status === 'active' ? <span>Đã công bố</span>
      : <button className="primary" disabled={!!busy} onClick={() => publish(row.id)}
        aria-label={`Công bố ${row.name}`}>Công bố</button>;
  }

  function regenerateProcess() {
    void run('Đang tổng hợp quy trình…', async signal => {
      const { draft } = await api<{ draft: Draft }>(`${detailPath}/draft`, json({ retry_process: true }, signal));
      setProcedureDetail(previous => previous && { ...previous, draft });
    });
  }

  function deleteProcedure() {
    void run('Đang xóa thủ tục…', async signal => {
      await api(detailPath, { method: 'DELETE', signal });
      navigate('/procedures', true);
      void onPublish().catch(() => undefined);
    });
  }

  const rows = isDocuments ? documents : procedures;
  const draft = procedureDetail?.draft;
  return <main className="manage-page">
    <nav aria-label="Quản lý cơ sở tri thức">
      <button onClick={() => navigate('/chat')} disabled={!!busy}>← Chat</button>
      <button onClick={() => navigate('/documents')} disabled={!!busy} aria-current={isDocuments ? 'page' : undefined}>Quản lý tài liệu</button>
      <button onClick={() => navigate('/procedures')} disabled={!!busy} aria-current={!isDocuments ? 'page' : undefined}>Quản lý thủ tục</button>
    </nav>
    <header>
      <div>{id && <button disabled={!!busy} onClick={() => navigate(route)}>← Danh sách {label}</button>}
        <h1>{id ? documentDetail?.title || procedureDetail?.procedure.name || `Chi tiết ${label}` : `Quản lý ${label}`}</h1></div>
      {!id && <button className="primary" disabled={loading || !!busy} onClick={() => { setAdding(true); setError(''); }}>Thêm {label}</button>}
      {procedureDetail && <div className="manage-actions">
        {publication(procedureDetail.procedure)}
        <button className="danger-link" disabled={!!busy} onClick={() => { setDeleting(true); setError(''); }}>Xóa thủ tục</button>
      </div>}
    </header>
    {loading && <p role="status">Đang tải…</p>}
    {busy && !adding && !reviewing && !deleting && <p role="status">{busy} Xem tiến độ trong terminal.</p>}
    {notice && <p role="status" className="alert success">{notice}</p>}
    {error && !adding && !reviewing && !deleting && <p className="alert error" role="alert">{error}</p>}
    {!id && !loading && <div className="manage-list">
      {rows.map(row => 'title' in row
        ? <button key={row.id} className="panel" onClick={() => navigate(`${route}/${row.id}`)}>
          <strong>{row.title}</strong>
          {row.status === 'indexing' && <span>Chưa vector hóa xong</span>}
        </button>
        : <div key={row.id} className="manage-procedure-row">
          <button className="panel" disabled={!!busy} onClick={() => navigate(`${route}/${row.id}`)}>
            <strong>{row.name}</strong>
            {row.description && <span>{row.description}</span>}
          </button>
          {publication(row)}
        </div>)}
      {!rows.length && <p className="muted">Chưa có {label}.</p>}
    </div>}
    {documentDetail && <>
      <section className="panel"><h2>Thông tin tài liệu</h2>
        <p>{documentDetail.chunk_count} đoạn</p>
        {documentDetail.status === 'indexing' && <p>Vector hóa chưa hoàn tất. Tải lại cùng tệp và tên để tiếp tục.</p>}
        <a href={documentDetail.file_url} target="_blank" rel="noreferrer">Mở tài liệu gốc</a>
      </section>
      <section className="panel"><h2>Thủ tục liên kết</h2>
        {documentDetail.procedures.length ? <ul>{documentDetail.procedures.map(item => <li key={item.id}>
          <button onClick={() => navigate(`/procedures/${item.id}`)}>{item.name}</button>
        </li>)}</ul> : <p>Chưa có thủ tục liên kết.</p>}
      </section>
      <section className="panel"><h2>Tài liệu được tham chiếu</h2>
        {documentDetail.references.length ? <ul>{documentDetail.references.map(item => <li key={item.id}>
          {item.document ? <button onClick={() => navigate(`/documents/${item.document!.id}`)}>{item.document.title}</button> : 'Chưa tìm thấy tài liệu'} · {item.citations.join(', ')}
        </li>)}</ul> : <p>Chưa ghi nhận tài liệu được tham chiếu.</p>}
      </section>
    </>}
    {procedureDetail && <>
      <section className="panel"><h2>Mô tả</h2><p className="preserve-lines">{procedureDetail.procedure.description || 'Chưa có mô tả.'}</p></section>
      <section className="panel"><h2>Cơ sở tri thức</h2>
        <p>{procedureDetail.knowledge
          ? `${procedureDetail.knowledge.procedure} đoạn riêng · ${procedureDetail.knowledge.shared} đoạn dùng chung`
          : 'Chưa có cơ sở tri thức cho thủ tục.'}</p>
        <div className="manage-actions">
          <button disabled={!!busy} onClick={buildKnowledge}>{procedureDetail.knowledge ? 'Xây lại cơ sở tri thức' : 'Tạo cơ sở tri thức'}</button>
          <button className="primary" disabled={!procedureDetail.knowledge || !!busy} onClick={generateDraft}>
            {draft?.completed === draft?.total && draft ? 'Mở bản nháp' : draft ? 'Tiếp tục tạo thông tin' : 'Tạo thông tin thủ tục'}
          </button>
          {busy && generation.current && <button onClick={skipField}>Bỏ qua trường đang xử lý</button>}
        </div>
        {draft && <p>Tiến độ bản nháp {draft.completed}/{draft.total} trường.</p>}
      </section>
      <section className="panel"><h2>Thông tin đã lưu</h2><ValuesList values={procedureDetail.procedure} /></section>
    </>}
    {adding && <ManagementDialog title={`Thêm ${label}`} busy={!!busy} onClose={() => { setAdding(false); setError(''); }}>
      <form className="manage-form" onSubmit={add}><fieldset disabled={!!busy}>
        {error && <p className="alert error" role="alert">{error}</p>}
        <label>Tên {label}<input name={isDocuments ? 'title' : 'name'} maxLength={isDocuments ? 300 : 500} required /></label>
        {isDocuments ? <label>Tệp tài liệu<input type="file" name="file" accept=".pdf,.docx,.txt,.md" required /></label>
          : <label>Mô tả<textarea name="description" required maxLength={5000} rows={4} /></label>}
        <button className="primary" type="submit">{busy || (isDocuments ? 'Lưu và vector hóa' : 'Tạo thủ tục')}</button>
      </fieldset></form>
    </ManagementDialog>}
    {deleting && procedureDetail && <ManagementDialog title="Xóa thủ tục" busy={!!busy} onClose={() => setDeleting(false)}>
      <p>Bạn muốn xóa <strong>{procedureDetail.procedure.name}</strong> cùng bộ tri thức và bản nháp của thủ tục này?</p>
      {error && <p className="alert error" role="alert">{error}</p>}
      <div className="management-dialog-actions">
        <button disabled={!!busy} onClick={() => setDeleting(false)}>Hủy</button>
        <button className="destructive" disabled={!!busy} onClick={deleteProcedure}>{busy || 'Xác nhận xóa'}</button>
      </div>
    </ManagementDialog>}
    {reviewing && draft && <ManagementDialog title="Duyệt bản nháp thủ tục" busy={!!busy} wide onClose={() => setReviewing(false)}>
      {error && <p className="alert error" role="alert">{error}</p>}
      {busy && <p role="status">{busy}</p>}
      {draft.completed < draft.total && <p>Đã xử lý {draft.completed}/{draft.total} trường. Bạn có thể duyệt phần đã bóc tách hoặc đóng để tiếp tục sau.</p>}
      <ValuesList values={draft.values} warnings={draft.field_warnings} />
      <div className="manage-actions">
        {draft.completed === draft.total && (!draft.values.process_description || draft.field_warnings?.process_description) &&
          <button disabled={!!busy} onClick={regenerateProcess}>Tổng hợp lại quy trình</button>}
        <button disabled={!!busy} onClick={() => decide('reject')}>Không duyệt</button>
        <button className="primary" disabled={!!busy || !Object.keys(draft.values).length} onClick={() => decide('approve')}>Duyệt và lưu</button>
      </div>
    </ManagementDialog>}
  </main>;
}
