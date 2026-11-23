import type { ExtractionDraft } from '../../types/procedures';

interface Props {
  review: ExtractionDraft;
  busy: boolean;
  reset: () => void;
  rejectDraft: () => void;
}

export default function DraftReview({ review, busy, reset, rejectDraft }: Props) {
  return (
    <section className="panel extraction-review">
      <h2>3. Xem và chỉnh sửa bản nháp</h2>
      {review.warnings.map((warning, index) => <p className="small" key={index}>{warning}</p>)}
      <p className="small muted">
        Các mục đã có được giữ trong form; đề xuất mới được bổ sung và chưa công bố.
        Kiểm tra tính bắt buộc của từng giấy tờ trước khi duyệt.
      </p>
      <h3>Đoạn nguồn được ViLegalBERT đề xuất theo từng mục</h3>
      {review.evidence.groups.map(group => (
        <details key={group.field}>
          <summary>{group.label} · {group.candidates.length} đoạn</summary>
          {group.candidates.map(candidate => {
            const source = review.evidence.chunks.find(chunk => chunk.chunk_id === candidate.chunk_id);
            if (!source) return null;
            return (
              <div className="preview-chunk" key={candidate.chunk_id}>
                <strong>{source.section || 'Đoạn nguồn'}{source.page_number ? ` · Trang ${source.page_number}` : ''}</strong>
                <p>{source.content}</p>
                <span className="small muted">
                  ID: {source.chunk_id}
                  {candidate.score !== null ? ` · Cosine: ${candidate.score.toFixed(3)} (không phải xác suất đúng)` : ''}
                </span>
              </div>
            );
          })}
        </details>
      ))}
      <button type="button" disabled={busy} onClick={reset}>Đóng, giữ bản nháp đã lưu để duyệt sau</button>
      <button type="button" disabled={busy} className="danger-link" onClick={rejectDraft}>Từ chối bản nháp</button>
    </section>
  );
}
