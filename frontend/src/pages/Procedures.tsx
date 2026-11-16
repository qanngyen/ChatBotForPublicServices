import { useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '../services/api';
import type { DocumentRecord, ProcedureSummary } from '../types';

type Link = { document_id: string; chunk_ids: string[] | null; role?: string };
type Step = { step_number: number; name: string; description?: string | null; responsible_agency?: string | null; processing_time?: string | null; source_document_id: string; source_chunk_id?: string | null };
type Requirement = { name: string; description?: string | null; quantity?: number | null; document_format?: string | null; notes?: string | null; is_required: boolean; display_order: number; source_document_id: string; source_chunk_id?: string | null };
type Detail = ProcedureSummary & {
  description?: string; processing_agency?: string; receiving_agency?: string;
  processing_time?: string; fee?: string; submission_methods: string[]; result_description?: string;
  details_source_document_id?: string; documents: Link[]; steps: Step[]; requirements: Requirement[];
};

export default function Procedures({ documents, procedures, refresh }: { documents: DocumentRecord[]; procedures: ProcedureSummary[]; refresh: () => Promise<void> }) {
  const [editing, setEditing] = useState<Detail | null>(null);
  const [links, setLinks] = useState<Link[]>([]);
  const [scopeInputs, setScopeInputs] = useState<Record<string, string>>({});
  const [steps, setSteps] = useState<Step[]>([]);
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [formKey, setFormKey] = useState(0);

  function reset() { setEditing(null); setLinks([]); setScopeInputs({}); setSteps([]); setRequirements([]); setFormKey(key => key + 1); }
  async function edit(procedure: ProcedureSummary) {
    setBusy(true); setError(''); setNotice('');
    try {
      const { procedure: detail } = await api<{ procedure: Detail }>(`/procedures/${procedure.id}`);
      setEditing(detail);
      setScopeInputs({});
      setLinks(detail.documents.map(link => ({ document_id: link.document_id, chunk_ids: link.chunk_ids, role: link.role })));
      setSteps(detail.steps.map(({ step_number, name, description, responsible_agency, processing_time, source_document_id, source_chunk_id }) => ({ step_number, name, description, responsible_agency, processing_time, source_document_id, source_chunk_id })));
      setRequirements(detail.requirements.map(({ name, description, quantity, document_format, notes, is_required, display_order, source_document_id, source_chunk_id }) => ({ name, description, quantity, document_format, notes, is_required, display_order, source_document_id, source_chunk_id })));
      setFormKey(key => key + 1);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const value = (key: string) => String(fields.get(key) || '').trim();
    const payload: Record<string, unknown> = {
      code: value('code'), name: value('name'), aliases: value('aliases').split(/[\n,]/).map(item => item.trim()).filter(Boolean),
      status: value('status'), documents: links.map(link => {
        if (!(link.document_id in scopeInputs)) return link;
        const ids = scopeInputs[link.document_id].split(',').map(id => id.trim()).filter(Boolean);
        return { ...link, chunk_ids: ids.length ? ids : null };
      }), steps,
      requirements: requirements.map((item, index) => ({ ...item, display_order: index })),
      submission_methods: value('submission_methods').split(/[\n,]/).map(item => item.trim()).filter(Boolean),
    };
    ['description', 'jurisdiction', 'processing_agency', 'receiving_agency', 'processing_time', 'fee', 'result_description', 'details_source_document_id'].forEach(key => { payload[key] = value(key) || null; });
    setBusy(true); setError(''); setNotice('');
    try {
      await api(`/procedures${editing ? '/' + editing.id : ''}`, { method: editing ? 'PUT' : 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      await refresh(); reset(); setNotice('Đã lưu thủ tục, phạm vi tìm kiếm và nguồn cho từng mục.');
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  function sourceSelector(value: string, change: (value: string) => void) {
    return <label>Tài liệu nguồn cho mục này<select required value={value} onChange={event => change(event.target.value)}><option value="">Chọn nguồn</option>{links.map(link => <option key={link.document_id} value={link.document_id}>{documents.find(document => document.id === link.document_id)?.title || link.document_id}</option>)}</select></label>;
  }

  return <div className="documents-page procedures-page">
    <div className="eyebrow">DANH MỤC THỦ TỤC</div><h1>Xác định đúng thủ tục, rồi tìm nguồn.</h1>
    <p className="muted">Nhập tài liệu nguồn trước, sau đó gắn vào thủ tục và khai báo các bước/hồ sơ theo nguồn. Chat chỉ tìm chunk thuộc thủ tục đã xác định.</p>
    {error && <div className="alert error" role="alert">{error}</div>}{notice && <div className="alert success" role="status">{notice}</div>}
    <div className="procedure-layout">
      <section className="procedure-catalog"><h2>Danh mục ({procedures.length})</h2><button className="wide" onClick={reset} disabled={busy}>＋ Tạo thủ tục mới</button>{procedures.map(procedure => <button className={`procedure-choice ${editing?.id === procedure.id ? 'selected' : ''}`} key={procedure.id} disabled={busy} onClick={() => edit(procedure)}><strong>{procedure.name}</strong><span>{procedure.code} · {procedure.jurisdiction || 'Toàn quốc/chưa khai báo'} · {procedure.status === 'active' ? 'Đang bật' : 'Đã lưu trữ'}</span></button>)}</section>
      <form className="panel procedure-form" onSubmit={save} key={formKey}>
        <fieldset disabled={busy}><h2>{editing ? 'Cập nhật thủ tục' : 'Thủ tục mới'}</h2>
          <div className="form-row"><label>Mã thủ tục<input name="code" required maxLength={100} defaultValue={editing?.code} /></label><label>Trạng thái<select name="status" defaultValue={editing?.status || 'active'}><option value="active">Đang bật</option><option value="archived">Lưu trữ</option></select></label></div>
          <label>Tên thủ tục<input name="name" required maxLength={500} defaultValue={editing?.name} /></label>
          <label>Tên gọi khác để nhận diện<textarea name="aliases" rows={2} defaultValue={editing?.aliases.join('\n')} placeholder="Mỗi dòng một tên người dân thường dùng" /></label>
          <label>Địa bàn áp dụng<input name="jurisdiction" maxLength={200} defaultValue={editing?.jurisdiction || ''} placeholder="Để trống nếu toàn quốc/chưa khai báo" /></label>
          <label>Mô tả<textarea name="description" rows={2} maxLength={5000} defaultValue={editing?.description || ''} /></label>

          <h3 className="form-section-title">1. Tài liệu và phạm vi chunk</h3>
          <p className="small muted">Chọn tài liệu làm căn cứ. Với văn bản dùng chung nhiều thủ tục, nhập đúng ID các chunk áp dụng; xem ID ở Kho tài liệu → Xem nội dung. Để trống phạm vi nghĩa là gắn toàn bộ chunk của tài liệu.</p>
          {documents.length === 0 && <p className="alert">Chưa có tài liệu. Hãy nhập tài liệu nguồn trong Kho tài liệu trước.</p>}
          <div className="source-document-options">{documents.map(document => {
            const link = links.find(item => item.document_id === document.id);
            return <div key={document.id} className="link-option"><label className="checkbox-label"><input type="checkbox" checked={Boolean(link)} onChange={event => setLinks(previous => event.target.checked ? [...previous, { document_id: document.id, chunk_ids: null }] : previous.filter(item => item.document_id !== document.id))} />{document.title}</label>{link && <label className="small">ID chunk, cách nhau bằng dấu phẩy<input value={scopeInputs[document.id] ?? link.chunk_ids?.join(', ') ?? ''} placeholder="Để trống: toàn bộ tài liệu" onChange={event => setScopeInputs(previous => ({ ...previous, [document.id]: event.target.value }))} /></label>}</div>;
          })}</div>

          <div className="list-heading form-section-title"><h3>2. Các bước thực hiện</h3><button type="button" onClick={() => setSteps(previous => [...previous, { step_number: Math.max(0, ...previous.map(item => item.step_number)) + 1, name: '', source_document_id: links[0]?.document_id || '' }])}>＋ Thêm bước</button></div>
          {steps.length === 0 && <p className="small muted">Chưa nhập bước có cấu trúc. Chat chỉ trích đoạn phù hợp nếu tài liệu có mục trình tự.</p>}
          {steps.map((step, index) => <div className="fact-editor" key={index}>
            <div className="form-row"><label>Số bước<input type="number" min={1} required value={step.step_number} onChange={event => setSteps(previous => previous.map((item, position) => position === index ? { ...item, step_number: Number(event.target.value) } : item))} /></label><label>Tên bước<input required maxLength={500} value={step.name} onChange={event => setSteps(previous => previous.map((item, position) => position === index ? { ...item, name: event.target.value } : item))} /></label></div>
            <label>Mô tả<textarea rows={2} maxLength={4000} value={step.description || ''} onChange={event => setSteps(previous => previous.map((item, position) => position === index ? { ...item, description: event.target.value || null } : item))} /></label>
            {sourceSelector(step.source_document_id, value => setSteps(previous => previous.map((item, position) => position === index ? { ...item, source_document_id: value } : item)))}
            <details><summary className="small">Vị trí nguồn và thông tin bổ sung</summary>{(['source_chunk_id', 'responsible_agency', 'processing_time'] as const).map(key => <label key={key}>{({ source_chunk_id: 'ID chunk nguồn (tùy chọn)', responsible_agency: 'Cơ quan thực hiện bước', processing_time: 'Thời gian của bước' })[key]}<input value={step[key] || ''} onChange={event => setSteps(previous => previous.map((item, position) => position === index ? { ...item, [key]: event.target.value || null } : item))} /></label>)}</details>
            <button type="button" className="danger-link small" onClick={() => setSteps(previous => previous.filter((_, position) => position !== index))}>Xóa bước</button>
          </div>)}

          <div className="list-heading form-section-title"><h3>3. Hồ sơ cần chuẩn bị</h3><button type="button" onClick={() => setRequirements(previous => [...previous, { name: '', quantity: null, is_required: true, display_order: previous.length, source_document_id: links[0]?.document_id || '' }])}>＋ Thêm giấy tờ</button></div>
          {requirements.map((item, index) => <div className="fact-editor" key={index}>
            <label>Tên giấy tờ<input required maxLength={500} value={item.name} onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, name: event.target.value } : entry))} /></label>
            <div className="form-row"><label>Số lượng theo nguồn<input type="number" min={1} value={item.quantity ?? ''} placeholder="Chưa khai báo" onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, quantity: event.target.value ? Number(event.target.value) : null } : entry))} /></label><label>Hình thức<input maxLength={200} value={item.document_format || ''} placeholder="Bản chính/bản sao…" onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, document_format: event.target.value || null } : entry))} /></label></div>
            <label className="checkbox-label"><input type="checkbox" checked={item.is_required} onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, is_required: event.target.checked } : entry))} />Bắt buộc theo nguồn đã nhập (bỏ chọn nếu tùy trường hợp)</label>
            {sourceSelector(item.source_document_id, value => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, source_document_id: value } : entry)))}
            <details><summary className="small">Mô tả, ghi chú và chunk nguồn</summary>{(['description', 'notes', 'source_chunk_id'] as const).map(key => <label key={key}>{({ description: 'Mô tả', notes: 'Ghi chú/điều kiện áp dụng', source_chunk_id: 'ID chunk nguồn (tùy chọn)' })[key]}<input value={item[key] || ''} onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, [key]: event.target.value || null } : entry))} /></label>)}</details>
            <button type="button" className="danger-link small" onClick={() => setRequirements(previous => previous.filter((_, position) => position !== index))}>Xóa giấy tờ</button>
          </div>)}

          <h3 className="form-section-title">4. Thông tin giải quyết và nguồn</h3>
          <label>Nguồn cho thông tin giải quyết<select name="details_source_document_id" defaultValue={editing?.details_source_document_id || ''}><option value="">Chưa khai báo</option>{links.map(link => <option key={link.document_id} value={link.document_id}>{documents.find(document => document.id === link.document_id)?.title || link.document_id}</option>)}</select></label>
          {(['processing_agency', 'receiving_agency', 'processing_time', 'fee', 'result_description'] as const).map(key => <label key={key}>{({ processing_agency: 'Cơ quan thực hiện', receiving_agency: 'Nơi tiếp nhận', processing_time: 'Thời hạn giải quyết', fee: 'Lệ phí', result_description: 'Kết quả' })[key]}<input name={key} defaultValue={editing?.[key] || ''} /></label>)}
          <label>Cách nộp, cách nhau bằng dấu phẩy<input name="submission_methods" defaultValue={editing?.submission_methods.join(', ')} /></label>
          <button className="primary wide" type="submit">{busy ? 'Đang lưu…' : 'Lưu thủ tục và nguồn đối chiếu'}</button>
        </fieldset>
      </form>
    </div>
  </div>;
}
