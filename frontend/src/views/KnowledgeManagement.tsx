import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import ManagementDialog from '../components/ManagementDialog';
import DocumentOutline from '../components/DocumentOutline';
import type { OutlineEntry } from '../components/DocumentOutline';
import { api, loadCatalog } from '../services/api';
import { navigate } from '../services/navigation';

type DocumentRow = { id: string; title: string; status: string; file_url: string };
type ProcedureRow = {
  id: string; name: string; status?: string; group?: string | null;
};
type Kind = 'documents' | 'procedures';
type DocumentDetail = DocumentRow & {
  chunk_count: number;
  outline?: OutlineEntry[];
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
  procedure: ProcedureRow & Values & { common_situations?: string[] };
  groups?: string[];
  knowledge: { procedure: number; shared: number } | null;
  draft: Draft | null;
};
const json = (data: object, signal?: AbortSignal): RequestInit => ({
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data), signal,
});

function catalogValues(form: FormData) {
  return {
    group: form.get('group'),
    applicable_subjects: form.get('applicable_subjects'),
    common_situations: String(form.get('common_situations') || '').split(/\r?\n/)
      .map(item => item.trim()).filter(Boolean),
  };
}

function CatalogFields({ procedure, groups = [] }: { procedure?: ProcedureDetail['procedure']; groups?: string[] }) {
  return <>
    <label>Nhóm thủ tục
      <input name="group" maxLength={200} defaultValue={procedure?.group || ''} list={groups.length ? 'procedure-groups' : undefined} />
      {!!groups.length && <datalist id="procedure-groups">{groups.map(group => <option key={group} value={group} />)}</datalist>}
    </label>
    <label>Đối tượng áp dụng
      <textarea name="applicable_subjects" maxLength={4000} rows={3} defaultValue={procedure?.applicable_subjects || ''} />
    </label>
    <label>Tình huống sử dụng phổ biến
      <span className="small muted">Mỗi dòng một tình huống, tối đa 12 dòng và 300 ký tự mỗi tình huống.</span>
      <textarea name="common_situations" rows={4} defaultValue={procedure?.common_situations?.join('\n') || ''} />
    </label>
  </>;
}

const warningLabels: Record<string, string> = {
  invalid_format: 'Qwen trả sai định dạng. Đã giữ nội dung để bạn kiểm tra.',
  empty: 'Qwen không trả nội dung cho trường này.',
  unverified: 'Nội dung chưa được liên kết với đoạn nguồn hợp lệ.',
  no_sources: 'Chưa tìm được đoạn nguồn cho trường này.',
  skipped: 'Đã bỏ qua trường này.',
};

function ValuesList({ values, warnings, hideSubjects = false }: {
  values: Values; warnings?: Draft['field_warnings']; hideSubjects?: boolean;
}) {
  return <dl className="manage-values">{fields.filter(([key]) => !hideSubjects || key !== 'applicable_subjects')
    .map(([key, label]) => <div key={key}>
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
  const [editingCatalog, setEditingCatalog] = useState(false);
  const [groupFilter, setGroupFilter] = useState('');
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
        } else if (isDocuments) {
          setDocuments(await loadCatalog<DocumentRow>(base, 'documents', signal));
        } else {
          setProcedures(await loadCatalog<ProcedureRow>(base, 'procedures', signal));
        }
      } catch (err) { if (!signal.aborted) setError((err as Error).message); }
      finally { if (!signal.aborted) setLoading(false); }
    }
    void load();
    return () => request.abort();
  }, [base, detailPath, id, isDocuments]);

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
          base, json({ name: form.get('name'), ...catalogValues(form) }, signal),
        );
        navigate(`${route}/${procedure.id}`);
      }
    });
  }

  function saveCatalog(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = catalogValues(new FormData(event.currentTarget));
    void run('Đang lưu danh mục…', async signal => {
      const { procedure } = await api<{ procedure: ProcedureDetail['procedure'] }>(
        detailPath, { ...json(fields, signal), method: 'PUT' },
      );
      setProcedureDetail(previous => previous && { ...previous, procedure });
      setEditingCatalog(false);
      setNotice('Đã lưu thông tin danh mục.');
      void onPublish().catch(() => undefined);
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

  const groups = [...new Set(procedures.flatMap(row => row.group ? [row.group] : []))]
    .sort((left, right) => left.localeCompare(right, 'vi'));
  const rows = isDocuments ? documents : procedures.filter(row => !groupFilter || row.group === groupFilter);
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
    {busy && !adding && !reviewing && !deleting && !editingCatalog && <p role="status">{busy} Xem tiến độ trong terminal.</p>}
    {notice && <p role="status" className="alert success">{notice}</p>}
    {error && !adding && !reviewing && !deleting && !editingCatalog && <p className="alert error" role="alert">{error}</p>}
    {!id && !loading && <div className="manage-list">
      {!isDocuments && !!groups.length && <label className="manage-actions">Nhóm thủ tục
        <select aria-label="Lọc theo nhóm thủ tục" value={groupFilter} onChange={event => setGroupFilter(event.target.value)}>
          <option value="">Tất cả nhóm</option>
          {groups.map(group => <option key={group} value={group}>{group}</option>)}
        </select>
      </label>}
      {rows.map(row => 'title' in row
        ? <button key={row.id} className="panel" onClick={() => navigate(`${route}/${row.id}`)}>
          <strong>{row.title}</strong>
          {row.status === 'indexing' && <span>Chưa vector hóa xong</span>}
        </button>
        : <div key={row.id} className="manage-procedure-row">
          <button className="panel" disabled={!!busy} onClick={() => navigate(`${route}/${row.id}`)}>
            <strong>{row.name}</strong>
            <span className="small muted">{row.group || 'Chưa phân nhóm'}</span>
          </button>
          {publication(row)}
        </div>)}
      {!rows.length && <p className="muted">Chưa có {label}.</p>}
    </div>}
    {documentDetail && <>
      <section className="panel"><h2>Thông tin tài liệu</h2>
        <p>{documentDetail.chunk_count} đoạn</p>
        {documentDetail.status === 'indexing' && <p>Vector hóa chưa hoàn tất. Tải lại cùng tệp và tên để tiếp tục.</p>}
        <a href={`/documents/${documentDetail.id}?view=chunks`}
          target="_blank" rel="noreferrer">Mở tài liệu gốc</a>
      </section>
      <section className="panel">
        <h2>Mục lục</h2>
        {documentDetail.outline?.length
          ? <DocumentOutline entries={documentDetail.outline} documentId={documentDetail.id} />
          : <p className="muted">Chưa có đề mục trong cấu trúc đã trích xuất.</p>}
      </section>
    </>}
    {procedureDetail && <>
      <section className="panel">
        <h2>Thông tin danh mục</h2>
        <dl className="manage-values">
          <div><dt>Nhóm thủ tục</dt><dd>{procedureDetail.procedure.group || 'Chưa phân nhóm'}</dd></div>
          <div><dt>Đối tượng áp dụng</dt><dd>{procedureDetail.procedure.applicable_subjects || 'Chưa có thông tin'}</dd></div>
          <div><dt>Tình huống sử dụng phổ biến</dt><dd>
            {procedureDetail.procedure.common_situations?.length
              ? <ul>{procedureDetail.procedure.common_situations.map(item => <li key={item}>{item}</li>)}</ul>
              : 'Chưa có tình huống'}
          </dd></div>
        </dl>
        <button disabled={!!busy} onClick={() => { setError(''); setEditingCatalog(true); }}>Chỉnh sửa thông tin danh mục</button>
      </section>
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
      <section className="panel"><h2>Thông tin đã lưu</h2><ValuesList values={procedureDetail.procedure} hideSubjects /></section>
    </>}
    {adding && <ManagementDialog title={`Thêm ${label}`} busy={!!busy} onClose={() => { setAdding(false); setError(''); }}>
      <form className="manage-form" onSubmit={add}><fieldset disabled={!!busy}>
        {error && <p className="alert error" role="alert">{error}</p>}
        <label>Tên {label}<input name={isDocuments ? 'title' : 'name'} maxLength={isDocuments ? 300 : 500} required /></label>
        {isDocuments ? <label>Tệp tài liệu<input type="file" name="file" accept=".pdf,.docx,.txt,.md" required /></label>
          : <CatalogFields groups={groups} />}
        <button className="primary" type="submit">{busy || (isDocuments ? 'Lưu và vector hóa' : 'Tạo thủ tục')}</button>
      </fieldset></form>
    </ManagementDialog>}
    {editingCatalog && procedureDetail && <ManagementDialog title="Chỉnh sửa thông tin danh mục" busy={!!busy}
      onClose={() => { setEditingCatalog(false); setError(''); }}>
      <form className="manage-form" onSubmit={saveCatalog}><fieldset disabled={!!busy}>
        {error && <p className="alert error" role="alert">{error}</p>}
        <CatalogFields procedure={procedureDetail.procedure} groups={procedureDetail.groups} />
        <button className="primary" type="submit">{busy || 'Lưu thông tin danh mục'}</button>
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
