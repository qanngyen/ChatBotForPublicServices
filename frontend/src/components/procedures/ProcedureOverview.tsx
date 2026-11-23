import type { Detail } from '../../types/procedures';

export default function ProcedureOverview({ procedure }: { procedure: Detail }) {
  return <div className="procedure-overview">
    <section className="panel">
      <h2>Thông tin chung</h2>
      <dl className="procedure-info">
        <div><dt>Mã thủ tục</dt><dd>{procedure.code}</dd></div>
        <div><dt>Địa bàn</dt><dd>{procedure.jurisdiction || 'Toàn quốc / chưa khai báo'}</dd></div>
        <div><dt>Tên gọi khác</dt><dd>{procedure.aliases.join(', ') || 'Chưa khai báo'}</dd></div>
        <div><dt>Mô tả</dt><dd>{procedure.description || 'Chưa có mô tả'}</dd></div>
      </dl>
    </section>
    <section className="panel"><h2>Các bước thực hiện</h2>
      {procedure.steps.length ? <ol className="procedure-read-list">{procedure.steps.map(step => <li key={step.step_number}>
        <strong>Bước {step.step_number}: {step.name}</strong>
        {step.description && <p>{step.description}</p>}
        {step.responsible_agency && <p>Cơ quan: {step.responsible_agency}</p>}
        {step.processing_time && <p>Thời gian: {step.processing_time}</p>}
      </li>)}</ol> : <p className="muted">Chưa có bước thực hiện được lưu.</p>}
    </section>
    <section className="panel"><h2>Hồ sơ cần chuẩn bị</h2>
      {procedure.requirements.length ? <ul className="procedure-read-list">{procedure.requirements.map((item, index) => <li key={index}>
        <strong>{item.name}</strong>
        <p className="muted">{item.quantity ? `Số lượng: ${item.quantity} · ` : ''}{item.document_format ? `${item.document_format} · ` : ''}{item.is_required === null ? 'Chưa xác định tính bắt buộc' : item.is_required ? 'Bắt buộc' : 'Tùy trường hợp'}</p>
        {item.description && <p>{item.description}</p>}{item.notes && <p>Ghi chú: {item.notes}</p>}
      </li>)}</ul> : <p className="muted">Chưa có hồ sơ được lưu.</p>}
    </section>
    <section className="panel"><h2>Thông tin giải quyết</h2>
      <dl className="procedure-info">{([
        ['Cơ quan thực hiện', procedure.processing_agency], ['Nơi tiếp nhận', procedure.receiving_agency],
        ['Thời hạn', procedure.processing_time], ['Lệ phí', procedure.fee],
        ['Cách nộp', procedure.submission_methods.join(', ')], ['Kết quả', procedure.result_description],
      ] as const).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value || 'Chưa khai báo'}</dd></div>)}</dl>
    </section>
  </div>;
}
