import { useCallback, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import type { DocumentRecord, ProcedureSummary } from '../types';
import type { Detail, ProcedureImportResult } from '../types/procedures';
import { api } from '../services/api';
import { useProcedureEditor } from '../hooks/useProcedureEditor';
import DraftReview from '../components/procedures/DraftReview';
import ProcedureDocuments from '../components/procedures/ProcedureDocuments';
import ProcedureOverview from '../components/procedures/ProcedureOverview';
import ProcedureEditorForm from '../components/procedures/ProcedureEditorForm';
import ManagementDialog from '../components/procedures/ManagementDialog';

interface Props { procedures: ProcedureSummary[]; refresh: () => Promise<void> }
type Dialog = 'create' | 'edit' | 'review' | 'delete' | null;
type Tab = 'overview' | 'documents' | 'drafts';

function FolderIcon() {
  return <svg viewBox="0 0 64 52" fill="none" aria-hidden="true">
    <path d="M5 11a5 5 0 0 1 5-5h14l7 7h23a5 5 0 0 1 5 5v25a5 5 0 0 1-5 5H10a5 5 0 0 1-5-5V11Z" fill="currentColor" opacity=".2" />
    <path d="M5 19h54v24a5 5 0 0 1-5 5H10a5 5 0 0 1-5-5V19Z" fill="currentColor" opacity=".4" />
    <path d="M5 19V11a5 5 0 0 1 5-5h14l7 7h23a5 5 0 0 1 5 5v25a5 5 0 0 1-5 5H10a5 5 0 0 1-5-5V19Z" stroke="currentColor" strokeWidth="2" />
  </svg>;
}

export default function Procedures({ procedures, refresh }: Props) {
  const editor = useProcedureEditor({ refresh });
  const [selected, setSelected] = useState<Detail | null>(null);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [tab, setTab] = useState<Tab>('overview');
  const [search, setSearch] = useState('');
  const [view, setView] = useState<'line' | 'card'>('line');
  const [status, setStatus] = useState('all');
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [error, setError] = useState('');
  const [suggestedCode, setSuggestedCode] = useState('');
  const selectedId = useRef(selected?.id);
  selectedId.current = selected?.id;
  const refreshFiles = useCallback(async () => {
    if (!selectedId.current) { setDocuments([]); return; }
    const id = selectedId.current;
    const result = await api<{ documents: DocumentRecord[] }>(`/procedures/${id}/documents`);
    if (selectedId.current === id) setDocuments(result.documents);
  }, []);
  useEffect(() => {
    setDocuments([]);
    refreshFiles().catch(err => setError(err.message));
  }, [selected?.id, refreshFiles]);

  async function openProcedure(procedure: ProcedureSummary) {
    setError('');
    const detail = await editor.edit(procedure);
    if (detail) { setSelected(detail); setTab('overview'); }
  }
  function backToList() {
    if (editor.busy) return;
    setSelected(null); setDocuments([]); setError(''); editor.reset();
  }
  async function create() {
    editor.reset(); setError(''); editor.setBusy(true);
    try {
      const result = await api<{ code: string }>('/procedures/next-code');
      setSuggestedCode(result.code); setDialog('create');
    } catch (err) { setError((err as Error).message); }
    finally { editor.setBusy(false); }
  }
  async function edit() {
    if (!selected) return;
    if (await editor.edit(selected)) setDialog('edit');
  }
  async function openDraft(id: string) {
    if (await editor.loadDraft(id)) setDialog('review');
  }
  async function imported(result: ProcedureImportResult) {
    await editor.imported(result);
    setSelected(result.procedure);
    if (result.draft) setDialog('review');
    await refreshFiles();
  }
  async function closeEditor() {
    if (editor.busy) return;
    setDialog(null);
    editor.reset();
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    const saveOnly = ((event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value === 'draft';
    const mode = dialog;
    const result = await editor.save(event);
    if (!result || saveOnly) return;
    setSelected(result.procedure);
    if (mode === 'create' && result.draft) setDialog('review');
    else setDialog(null);
    // The new ID is available before the next render.
    selectedId.current = result.procedure.id;
    await refreshFiles();
  }
  async function rejectDraft() {
    if (await editor.rejectDraft()) setDialog(null);
  }
  async function remove() {
    if (!selected) return;
    editor.setBusy(true); setError('');
    try {
      await api(`/procedures/${selected.id}`, { method: 'DELETE' });
      await Promise.all([refresh(), editor.refreshDrafts()]);
      setDialog(null); setSelected(null); setDocuments([]); editor.reset();
    } catch (err) { setError((err as Error).message); }
    finally { editor.setBusy(false); }
  }

  const pending = editor.drafts.filter(draft => draft.procedure_id === selected?.id);
  const query = search.trim().toLocaleLowerCase('vi');
  const visible = procedures.filter(procedure =>
    (status === 'all' || procedure.status === status) &&
    `${procedure.code} ${procedure.name} ${procedure.aliases.join(' ')}`.toLocaleLowerCase('vi').includes(query));

  return <div className="procedure-browser">
    {!dialog && <>{error || editor.error ? <div className="alert error" role="alert">{error || editor.error}</div> : null}{editor.notice && <div className="alert success" role="status">{editor.notice}</div>}</>}
    {!selected ? <>
      <header className="procedure-browser-header">
        <div><div className="eyebrow">KHÔNG GIAN QUẢN LÝ</div><h1>Thủ tục</h1><p className="muted">Mở một thư mục để xem thông tin, tài liệu và bản nháp của thủ tục.</p></div>
        <button className="primary" onClick={create} disabled={editor.busy}>＋ Tạo thủ tục mới</button>
      </header>
      <div className="procedure-browser-tools">
        <label className="procedure-search">Tìm thủ tục<input type="search" value={search} onChange={event => setSearch(event.target.value)} placeholder="Nhập tên hoặc mã thủ tục" /></label>
        <label>Trạng thái<select value={status} onChange={event => setStatus(event.target.value)}><option value="all">Tất cả</option><option value="active">Đã công bố</option><option value="archived">Chưa công bố / lưu trữ</option></select></label>
        <span className="muted">{visible.length} thủ tục</span>
        <div className="procedure-view-toggle" role="group" aria-label="Kiểu hiển thị">
          <button aria-label="Dạng dòng" title="Dạng dòng" aria-pressed={view === 'line'} onClick={() => setView('line')}><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16" /></svg></button>
          <button aria-label="Dạng thẻ" title="Dạng thẻ" aria-pressed={view === 'card'} onClick={() => setView('card')}><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg></button>
        </div>
      </div>
      <div className={`procedure-folder-grid ${view === 'line' ? 'procedure-lines' : ''}`} aria-label="Danh sách thủ tục">
        {visible.map(procedure => {
          const drafts = editor.drafts.filter(draft => draft.procedure_id === procedure.id).length;
          return <button className="procedure-folder" key={procedure.id} disabled={editor.busy} onClick={() => openProcedure(procedure)} aria-label={`Mở thủ tục ${procedure.name}`}>
            <div className="procedure-folder-top"><span className="procedure-folder-icon"><FolderIcon /></span><span className={`procedure-state ${procedure.status}`}>{procedure.status === 'active' ? 'Đã công bố' : 'Chưa công bố / lưu trữ'}</span></div>
            <span className="procedure-folder-code">{procedure.code}</span>
            <strong>{procedure.name}</strong>
            <span className="procedure-folder-meta">{procedure.jurisdiction || 'Toàn quốc / chưa khai báo'}</span>
            <span className="procedure-folder-footer">{drafts ? <span className="draft-count">{drafts} bản nháp chờ duyệt</span> : <span>Xem chi tiết</span>}</span>
          </button>;
        })}
      </div>
      {!visible.length && <div className="procedure-empty panel"><FolderIcon /><h2>{procedures.length ? 'Không tìm thấy thủ tục' : 'Chưa có thủ tục'}</h2><p className="muted">{procedures.length ? 'Thử đổi từ khóa hoặc trạng thái lọc.' : 'Bấm Tạo thủ tục mới để nhập thông tin và tài liệu đầu tiên.'}</p></div>}
    </> : <>
      <button className="procedure-back" onClick={backToList} disabled={editor.busy}>Danh sách thủ tục</button>
      <header className="procedure-browser-header procedure-detail-header">
        <div><div className="eyebrow">{selected.code}</div><h1>{selected.name}</h1><span className={`procedure-state ${selected.status}`}>{selected.status === 'active' ? 'Đã công bố' : 'Chưa công bố / lưu trữ'}</span></div>
        <div className="procedure-header-actions"><button onClick={edit} disabled={editor.busy}>Chỉnh sửa</button><button className="danger-link" onClick={() => { setError(''); setDialog('delete'); }} disabled={editor.busy}>Xóa thủ tục</button></div>
      </header>
      <nav className="procedure-detail-tabs" aria-label="Nội dung thủ tục">{([
        ['overview', 'Thông tin thủ tục'], ['documents', `Tài liệu (${documents.length})`], ['drafts', `Bản nháp (${pending.length})`],
      ] as const).map(([value, label]) => <button key={value} aria-pressed={tab === value} className={tab === value ? 'selected' : ''} onClick={() => setTab(value)} disabled={editor.busy}>{label}</button>)}</nav>
      {tab === 'overview' && <ProcedureOverview procedure={selected} />}
      {tab === 'documents' && <ProcedureDocuments procedure={selected} documents={documents} busy={editor.busy} setBusy={editor.setBusy} onImported={imported} onDraft={openDraft} refresh={refreshFiles} />}
      {tab === 'drafts' && <section className="panel procedure-draft-list"><h2>Bản nháp của thủ tục</h2>{pending.length ? pending.map(draft => <article key={draft.id}><div><strong>{documents.find(document => document.id === draft.document_id)?.title || 'Bản nháp nội dung thủ tục'}</strong><p className="muted">{new Date(draft.created_at).toLocaleString('vi-VN')}</p></div><button onClick={() => openDraft(draft.id)} disabled={editor.busy}>Xem và duyệt</button></article>) : <p className="muted">Không có bản nháp chờ duyệt.</p>}</section>}
    </>}

    {dialog === 'delete' && selected && <ManagementDialog title="Xóa thủ tục" busy={editor.busy} onClose={() => setDialog(null)}>
      <p>Bạn muốn xóa thủ tục <strong>{selected.name}</strong>?</p><p className="muted">Các bước, hồ sơ và bản nháp của thủ tục sẽ bị xóa. Tệp nguồn và lịch sử hội thoại được giữ lại.</p>
      {error && <div role="alert" className="alert error">{error}</div>}
      <div className="management-dialog-actions"><button onClick={() => setDialog(null)} disabled={editor.busy}>Hủy</button><button className="destructive" onClick={remove} disabled={editor.busy}>{editor.busy ? 'Đang xóa…' : 'Xóa thủ tục'}</button></div>
    </ManagementDialog>}
    {dialog && dialog !== 'delete' && <ManagementDialog wide={dialog === 'create'} drumHeader={dialog === 'create'} title={dialog === 'create' ? 'Tạo thủ tục mới' : dialog === 'review' ? 'Duyệt bản nháp' : 'Chỉnh sửa thủ tục'} busy={editor.busy} onClose={closeEditor}>
      {editor.error && <div className="alert error" role="alert">{editor.error}</div>}{editor.notice && <div className="alert success" role="status">{editor.notice}</div>}
      {dialog === 'review' && editor.review && <DraftReview review={editor.review} busy={editor.busy} reset={closeEditor} rejectDraft={rejectDraft} />}
      <ProcedureEditorForm editor={editor} documents={documents} suggestedCode={suggestedCode} onSubmit={save} />
    </ManagementDialog>}
  </div>;
}
