import { useEffect, useState } from 'react';
import { api } from '../../services/api';
import type { Source } from '../../types';
import ManagementDialog from '../procedures/ManagementDialog';

type Preview = { before: string; highlight: string; after: string };

function SourcePreview({ source }: { source: Source }) {
  const [preview, setPreview] = useState<Preview>({ before: '', highlight: source.content, after: '' });
  useEffect(() => {
    const controller = new AbortController();
    api<Preview>(`/sources/${encodeURIComponent(source.chunk_id)}/preview`, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setPreview(data); })
      .catch(() => undefined);
    return () => controller.abort();
  }, [source.chunk_id]);

  const url = source.source_url || source.google_file_url;
  return <section>
    <h3>{source.title}</h3>
    {(source.page_number || source.section) && <p className="muted small">
      {[source.page_number ? `Trang ${source.page_number}` : null, source.section].filter(Boolean).join(' · ')}
    </p>}
    <div className="source-preview-text">{preview.before}<mark>{preview.highlight}</mark>{preview.after}</div>
    {url && <a href={url} target="_blank" rel="noreferrer">Mở tài liệu gốc ↗</a>}
  </section>;
}

export default function Sources({ sources, initialSource, onClose }: {
  sources: Source[]; initialSource: Source | null; onClose: () => void;
}) {
  const [selected, setSelected] = useState(initialSource);
  return <ManagementDialog title={selected ? `Tài liệu tham khảo [${selected.citation}]` : 'Tài liệu tham khảo'}
    wide onClose={onClose}>
    {selected ? <>
      <button type="button" onClick={() => setSelected(null)}>← Danh sách nguồn</button>
      <SourcePreview key={selected.chunk_id} source={selected} />
    </> : <ol className="reference-list">
      {sources.map(source => <li key={source.chunk_id}>
        <button type="button" onClick={() => setSelected(source)}>
          <span className="source-number">{source.citation}</span>
          <span><strong>{source.title}</strong>
            {(source.page_number || source.section) && <small>
              {[source.page_number ? `Trang ${source.page_number}` : null, source.section].filter(Boolean).join(' · ')}
            </small>}
          </span>
        </button>
      </li>)}
    </ol>}
  </ManagementDialog>;
}
