import { useEffect, useState } from 'react';
import { api } from '../services/api';
import DocumentOutline from '../components/DocumentOutline';
import type { OutlineEntry } from '../components/DocumentOutline';

type Chunk = {
  id: string;
  position: number;
  content: string;
  page: number | null;
  section: string | null;
  start: number | null;
  end: number | null;
  headings: string[];
};

type ChunkPage = {
  document: { title: string; file_url: string };
  chunks: Chunk[];
  total: number;
  outline: OutlineEntry[];
};

const pageSize = 25;

function findEntry(entries: OutlineEntry[], id: number): OutlineEntry | undefined {
  for (const entry of entries) {
    if (entry.id === id) return entry;
    const child = findEntry(entry.children, id);
    if (child) return child;
  }
}

export default function DocumentChunks({ id }: { id: string }) {
  const params = new URLSearchParams(window.location.search);
  const chunk = Number(params.get('chunk'));
  const initialRegion = params.get('region');
  const initialChunk = Number.isSafeInteger(chunk) && chunk > 0 ? chunk : 1;
  const initialPage = Math.floor((initialChunk - 1) / pageSize);
  const [page, setPage] = useState(initialPage);
  const [region, setRegion] = useState(initialRegion === null ? null : Number(initialRegion));
  const [data, setData] = useState<ChunkPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const request = new AbortController();
    const { signal } = request;
    const query = new URLSearchParams({ offset: String(page * pageSize), limit: String(pageSize) });
    if (region !== null) query.set('region', String(region));
    api<ChunkPage>(`/manage/documents/${id}/chunks?${query}`, { signal })
      .then(result => { if (!signal.aborted) setData(result); })
      .catch(err => { if (!signal.aborted) setError((err as Error).message); })
      .finally(() => { if (!signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [id, page, region]);

  useEffect(() => {
    if (!loading && region === null && initialChunk > 1 && page === initialPage) {
      document.getElementById(`chunk-${initialChunk}`)?.scrollIntoView({ block: 'start' });
    }
  }, [data, initialChunk, initialPage, loading, page, region]);

  function openPage(next: number) {
    setError('');
    setLoading(true);
    setPage(next);
    window.scrollTo(0, 0);
  }

  function openRegion(next: number | null) {
    if (region === next) return;
    setRegion(next);
    openPage(0);
  }

  const total = data?.total ?? 0;
  const outline = data?.outline ?? [];
  const selected = region === null ? null : findEntry(outline, region);
  return <main className="manage-page document-chunks">
    <a href={`/documents/${id}`}>← Chi tiết tài liệu</a>
    <header>
      <h1>{data?.document.title || 'Xem tài liệu theo đoạn'}</h1>
      {data && <a href={data.document.file_url} target="_blank" rel="noreferrer">Mở tệp gốc</a>}
    </header>
    <div className={outline.length ? 'document-chunk-layout' : undefined}>
    {!!outline.length && <nav className="panel document-chunk-outline" aria-label="Mục lục tài liệu">
      <h2>Mục lục</h2>
      <button onClick={() => openRegion(null)} aria-current={region === null ? 'true' : undefined}>Toàn bộ tài liệu</button>
      <DocumentOutline entries={outline} documentId={id} selected={selected} onSelect={entry => openRegion(entry.id)} />
    </nav>}
    <section className="document-chunk-content" aria-label="Các đoạn trong đề mục">
    {selected && <h2>{selected.title}</h2>}
    {total > 0 && <div className="manage-actions document-chunk-controls" aria-label="Điều hướng đoạn">
      <button disabled={loading || page === 0} onClick={() => openPage(page - 1)}>Trước</button>
      <label>{selected ? 'Đoạn trong mục' : 'Phạm vi đoạn'} <select value={page} disabled={loading} onChange={event => openPage(Number(event.target.value))}>
        {Array.from({ length: Math.ceil(total / pageSize) }, (_, index) =>
          <option key={index} value={index}>{index * pageSize + 1}–{Math.min((index + 1) * pageSize, total)} / {total}</option>)}
      </select></label>
      <button disabled={loading || (page + 1) * pageSize >= total} onClick={() => openPage(page + 1)}>Tiếp</button>
    </div>}
    {loading && <p role="status">Đang tải các đoạn…</p>}
    {error && <p className="alert error" role="alert">{error}</p>}
    {!loading && !error && data && (total ? data.chunks.map(chunk => <article id={`chunk-${chunk.position + 1}`}
      className="panel document-chunk" key={chunk.id}>
      {!!chunk.headings?.length && <div className="small muted">{chunk.headings.join(' › ')}</div>}
      <h3>Đoạn {chunk.position + 1}{chunk.section && ` · ${chunk.section}`}</h3>
      <div className="document-chunk-location">
        {chunk.page != null && <a href={`${data.document.file_url}#page=${chunk.page}`} target="_blank" rel="noreferrer">
          Trang gốc {chunk.page}
        </a>}
        {chunk.start != null && chunk.end != null && <span>Ký tự {chunk.start + 1}–{chunk.end} trong văn bản trích xuất</span>}
      </div>
      <p className="preserve-lines">{chunk.content}</p>
    </article>) : <p>Chưa có đoạn để hiển thị.</p>)}
    </section>
    </div>
  </main>;
}
