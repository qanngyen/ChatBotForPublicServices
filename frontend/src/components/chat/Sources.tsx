import type { Source } from '../../types';

export default function Sources({ sources }: { sources: Source[] }) {
  return <aside className="sources-panel">
    <div className="eyebrow">CĂN CỨ TRA CỨU</div>
    <h2>Nguồn tài liệu <span className="count">{sources.length}</span></h2>
    <p className="muted small">Đối chiếu nội dung và phạm vi áp dụng trước khi thực hiện thủ tục.</p>
    {sources.length === 0 ? <div className="source-empty"><span>▤</span><p>Nguồn trích dẫn sẽ xuất hiện tại đây sau khi bạn đặt câu hỏi.</p></div> : sources.map((source, index) =>
      <details className="source-card" key={source.chunk_id} open={index === 0}>
        <summary><span className="source-number">{source.citation}</span><strong>{source.title}</strong></summary>
        <div className="source-meta">{source.jurisdiction || 'Toàn quốc / chưa khai báo'}{source.page_number ? ` · Trang ${source.page_number}` : ''}</div>
        {source.section && <div className="small">{source.section}</div>}
        {(source.effective_from || source.effective_until) && <p className="small muted">Hiệu lực: {source.effective_from || 'chưa khai báo'} → {source.effective_until || 'chưa khai báo'}</p>}
        <p className="excerpt">{source.content}</p>
        {(source.google_file_url || source.source_url) && <a href={source.google_file_url || source.source_url!} target="_blank" rel="noreferrer">Mở tài liệu nguồn ↗</a>}
      </details>)}
  </aside>;
}
