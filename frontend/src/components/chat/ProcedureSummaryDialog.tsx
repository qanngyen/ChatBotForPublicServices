import { useEffect, useState } from 'react';
import { api } from '../../services/api';
import type { ProcedureSummary, Source } from '../../types';
import ManagementDialog from '../procedures/ManagementDialog';

type Fact = { text: string; citation: number | null; citations?: number[] };
interface Summary {
  procedure: ProcedureSummary; as_of: string;
  explanation: Fact | null; conditions: Fact[]; fee: Fact | null; processing_time?: Fact | null;
  steps: { number: number; name: string; description: string | null; citation: number | null }[];
  sources: Source[];
}
export default function ProcedureSummaryDialog({ procedures, initialId, onClose }: { procedures: ProcedureSummary[]; initialId: string; onClose: () => void }) {
  const [id, setId] = useState(initialId);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    setSummary(null); setError('');
    if (!id) { setLoading(false); return; }
    setLoading(true);
    api<{ summary: Summary }>(`/procedures/${encodeURIComponent(id)}/summary`)
      .then(result => { if (active) setSummary(result.summary); })
      .catch(err => { if (active) setError(err.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id]);
  function citation(number: number | null) {
    if (number === null) return null;
    const source = summary?.sources.find(item => item.citation === number);
    const url = source?.google_file_url || source?.source_url;
    return url ? <a href={url} target="_blank" rel="noreferrer" className="summary-citation">[{number}]</a> : null;
  }
  function fact(value: Fact | null | undefined) {
    if (!value) return <p className="muted">Chưa có dữ liệu nguồn cho mục này.</p>;
    return <p className="summary-text" style={{ whiteSpace: 'pre-wrap' }}>{value.text} {
      (value.citations ?? [value.citation]).map(number => <span key={number}>{citation(number)} </span>)
    }</p>;
  }
  return <ManagementDialog title="Tổng hợp thông tin" wide drumHeader onClose={onClose}>
    <label>Thủ tục<select value={id} onChange={event => setId(event.target.value)}><option value="">Chọn thủ tục</option>{procedures.filter(item => item.status === 'active').map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>
    {loading && <p role="status">Đang tổng hợp thông tin…</p>}
    {error && <div className="alert error" role="alert">{error}</div>}
    {summary && <div className="procedure-summary-content"><p className="muted small">Đối chiếu nguồn tại ngày {new Date(summary.as_of + 'T00:00:00').toLocaleDateString('vi-VN')}.</p>
      <section><h3>1. Giải thích về thủ tục</h3>{fact(summary.explanation)}</section>
      <section><h3>2. Điều kiện thực hiện</h3>{summary.conditions.length ? summary.conditions.map((item, index) => <div key={index}>{fact(item)}</div>) : fact(null)}</section>
      <section><h3>3. Quy trình thực hiện</h3>{summary.steps.length ? <div className="summary-table-wrap"><table className="summary-table"><thead><tr><th>Bước</th><th>Việc cần làm</th><th>Nguồn</th></tr></thead><tbody>{summary.steps.map(step => <tr key={step.number}><td>{step.number}</td><td><strong>{step.name}</strong>{step.description && <p>{step.description}</p>}</td><td>{citation(step.citation)}</td></tr>)}</tbody></table></div> : fact(null)}</section>
      <section><h3>4. Thời gian thực hiện</h3>{fact(summary.processing_time)}</section>
      <section><h3>5. Chi phí thực hiện</h3>{fact(summary.fee)}</section>
      {summary.sources.length > 0 && <section><h3>Nguồn tài liệu</h3>{summary.sources.map(source => <p key={source.chunk_id} className="small">{citation(source.citation)} {source.title}{source.page_number ? ` · Trang ${source.page_number}` : ''}</p>)}</section>}
    </div>}
  </ManagementDialog>;
}
