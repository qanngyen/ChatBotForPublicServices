import type { Dispatch, SetStateAction } from 'react';
import type { DocumentRecord } from '../../types';
import type { Detail, Link, Step, Requirement, ExtractionDraft } from '../../types/procedures';

type Setter<T> = Dispatch<SetStateAction<T>>;
interface Props {
  editing: Detail | null; review: ExtractionDraft | null; documents: DocumentRecord[];
  links: Link[]; setLinks: Setter<Link[]>;
  scopeInputs: Record<string, string>; setScopeInputs: Setter<Record<string, string>>;
  steps: Step[]; setSteps: Setter<Step[]>;
  requirements: Requirement[]; setRequirements: Setter<Requirement[]>;
}

export default function ProcedureContentEditor({ editing, review, documents, links, setLinks,
  scopeInputs, setScopeInputs, steps, setSteps, requirements, setRequirements }: Props) {
  function sourceSelector(value: string, change: (value: string) => void) {
    return <label>Tài liệu nguồn cho mục này<select required value={value} onChange={event => change(event.target.value)}><option value="">Chọn nguồn</option>{links.map(link => <option key={link.document_id} value={link.document_id}>{documents.find(document => document.id === link.document_id)?.title || link.document_id}</option>)}</select></label>;
  }
  function sourceExcerpt(chunkId?: string | null) {
    const source = review?.evidence.chunks.find(chunk => chunk.chunk_id === chunkId);
    return source ? <details className="review-excerpt"><summary>Đối chiếu đoạn nguồn · {source.section || 'Nội dung'}{source.page_number ? ` · Trang ${source.page_number}` : ''}</summary><p>{source.content}</p></details> : null;
  }

  return (
          <details open={Boolean(editing)}><summary className="metadata-toggle">Nội dung và nguồn đối chiếu — có thể bổ sung sau khi upload</summary>
          <h3 className="form-section-title">1. Tài liệu và phạm vi chunk</h3>
          <p className="small muted">Chọn tài liệu làm căn cứ. Với văn bản chứa nhiều thủ tục, nhập ID các đoạn áp dụng; xem ID qua nút Xem nội dung trong phần Tài liệu của thủ tục phía trên. Để trống phạm vi nghĩa là gắn toàn bộ tài liệu.</p>
          {documents.length === 0 && <p className="alert">Chưa có tài liệu. Hãy upload trong phần Tài liệu của thủ tục trên cùng màn hình này.</p>}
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
            {sourceExcerpt(step.source_chunk_id)}
            <details><summary className="small">Vị trí nguồn và thông tin bổ sung</summary>{(['source_chunk_id', 'responsible_agency', 'processing_time'] as const).map(key => <label key={key}>{({ source_chunk_id: 'ID chunk nguồn (tùy chọn)', responsible_agency: 'Cơ quan thực hiện bước', processing_time: 'Thời gian của bước' })[key]}<input value={step[key] || ''} onChange={event => setSteps(previous => previous.map((item, position) => position === index ? { ...item, [key]: event.target.value || null } : item))} /></label>)}</details>
            <button type="button" className="danger-link small" onClick={() => setSteps(previous => previous.filter((_, position) => position !== index))}>Xóa bước</button>
          </div>)}

          <div className="list-heading form-section-title"><h3>3. Hồ sơ cần chuẩn bị</h3><button type="button" onClick={() => setRequirements(previous => [...previous, { name: '', quantity: null, is_required: true, display_order: previous.length, source_document_id: links[0]?.document_id || '' }])}>＋ Thêm giấy tờ</button></div>
          {requirements.map((item, index) => <div className="fact-editor" key={index}>
            <label>Tên giấy tờ<input required maxLength={500} value={item.name} onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, name: event.target.value } : entry))} /></label>
            <div className="form-row"><label>Số lượng theo nguồn<input type="number" min={1} value={item.quantity ?? ''} placeholder="Chưa khai báo" onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, quantity: event.target.value ? Number(event.target.value) : null } : entry))} /></label><label>Hình thức<input maxLength={200} value={item.document_format || ''} placeholder="Bản chính/bản sao…" onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, document_format: event.target.value || null } : entry))} /></label></div>
            <label>Tính bắt buộc theo nguồn<select required={!review} value={item.is_required === null ? '' : item.is_required ? 'required' : 'conditional'} onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, is_required: event.target.value === '' ? null : event.target.value === 'required' } : entry))}><option value="">Chưa xác định — cần duyệt</option><option value="required">Bắt buộc</option><option value="conditional">Tùy trường hợp</option></select></label>
            {sourceSelector(item.source_document_id, value => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, source_document_id: value } : entry)))}
            {sourceExcerpt(item.source_chunk_id)}
            <details><summary className="small">Mô tả, ghi chú và chunk nguồn</summary>{(['description', 'notes', 'source_chunk_id'] as const).map(key => <label key={key}>{({ description: 'Mô tả', notes: 'Ghi chú/điều kiện áp dụng', source_chunk_id: 'ID chunk nguồn (tùy chọn)' })[key]}<input value={item[key] || ''} onChange={event => setRequirements(previous => previous.map((entry, position) => position === index ? { ...entry, [key]: event.target.value || null } : entry))} /></label>)}</details>
            <button type="button" className="danger-link small" onClick={() => setRequirements(previous => previous.filter((_, position) => position !== index))}>Xóa giấy tờ</button>
          </div>)}

          <h3 className="form-section-title">4. Thông tin giải quyết và nguồn</h3>
          <label>Nguồn cho thông tin giải quyết<select name="details_source_document_id" defaultValue={editing?.details_source_document_id || ''}><option value="">Chưa khai báo</option>{links.map(link => <option key={link.document_id} value={link.document_id}>{documents.find(document => document.id === link.document_id)?.title || link.document_id}</option>)}</select></label>
          {(['processing_agency', 'receiving_agency', 'processing_time', 'fee', 'result_description'] as const).map(key => <label key={key}>{({ processing_agency: 'Cơ quan thực hiện', receiving_agency: 'Nơi tiếp nhận', processing_time: 'Thời hạn giải quyết', fee: 'Lệ phí', result_description: 'Kết quả' })[key]}<input name={key} defaultValue={editing?.[key] || ''} /></label>)}
          <label>Cách nộp, cách nhau bằng dấu phẩy<input name="submission_methods" defaultValue={editing?.submission_methods.join(', ')} /></label>
          </details>
  );
}
