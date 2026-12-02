import { useState } from 'react';
import type { ChatIntent, ProcedureSummary } from '../../types';

const fields = [
  ['applicable_subjects', 'Đối tượng áp dụng'],
  ['prerequisites', 'Điều kiện thực hiện'],
  ['fee', 'Lệ phí'],
  ['processing_time', 'Thời gian xử lý'],
  ['required_documents', 'Hồ sơ cần chuẩn bị'],
  ['receiving_agency', 'Cơ quan tiếp nhận và cách nộp'],
  ['process_description', 'Quy trình thực hiện'],
];

export default function IntentConfirmation({ intent, procedures, busy, confirm }: {
  intent: ChatIntent;
  procedures: ProcedureSummary[];
  busy: boolean;
  confirm: (procedureId: string, fields: string[], details: string) => void;
}) {
  const [procedureId, setProcedureId] = useState(intent.procedure_id || '');
  const [selected, setSelected] = useState(intent.fields);
  const [details, setDetails] = useState(intent.details);
  const available = (intent.candidates ?? procedures).find(procedure => procedure.id === procedureId);

  if (intent.candidates && !available) {
    if (!intent.candidates.length) return null;
    return <fieldset className="chat-intent chat-procedure-candidates" disabled={busy}>
      <legend>Thủ tục đề xuất</legend>
      {intent.candidates.map(candidate => <button type="button" key={candidate.id}
        onClick={() => setProcedureId(candidate.id)}>
        <strong>{candidate.name}</strong><br />{candidate.case}
      </button>)}
    </fieldset>;
  }

  return <fieldset className="chat-intent" disabled={busy}>
    <legend>Xác nhận nội dung tra cứu</legend>
    {intent.candidates ? <div>
      <strong>{available?.name}</strong>{' '}
      <button type="button" onClick={() => setProcedureId('')}>Đổi thủ tục</button>
    </div> : <label>Tên thủ tục
      <select value={procedureId} onChange={event => setProcedureId(event.target.value)}>
        <option value="">Chọn đúng tên trong danh mục</option>
        {intent.procedure_id && !procedures.some(procedure => procedure.id === intent.procedure_id)
          && <option value={intent.procedure_id} disabled>{intent.procedure_name}</option>}
        {procedures.map(procedure => <option key={procedure.id} value={procedure.id}>
          {procedure.name} ({procedure.code})
        </option>)}
      </select>
    </label>}
    <div role="group" aria-label="Trường cần tra cứu" className="chat-intent-fields">
      {fields.map(([key, label]) => <label key={key}>
        <input type="checkbox" checked={selected.includes(key)} onChange={event => setSelected(previous =>
          event.target.checked ? [...previous, key] : previous.filter(field => field !== key))} /> {label}
      </label>)}
    </div>
    <label>Bối cảnh hoặc chi tiết cần giữ (không bắt buộc)
      <textarea value={details} maxLength={4000} rows={2} onChange={event => setDetails(event.target.value)} />
    </label>
    {intent.jurisdiction && <p>Địa bàn tra cứu: {intent.jurisdiction}</p>}
    {intent.as_of && <p>Ngày tra cứu: {intent.as_of}</p>}
    <button type="button" className="primary" disabled={!available || !selected.length}
      onClick={() => confirm(procedureId, selected, details)}>Xác nhận và tra cứu</button>
  </fieldset>;
}
