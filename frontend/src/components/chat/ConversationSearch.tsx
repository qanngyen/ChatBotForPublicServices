import { useEffect, useRef, useState } from 'react';
import { api } from '../../services/api';
import type { Conversation } from '../../types';
import ManagementDialog from '../procedures/ManagementDialog';

export default function ConversationSearch({ onClose, onOpen }: { onClose: () => void; onOpen: (id: number) => void }) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<Conversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [more, setMore] = useState(false);
  const generation = useRef(0);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { input.current?.focus(); }, []);
  useEffect(() => {
    const current = ++generation.current;
    setLoading(true); setError(''); setResults([]); setMore(false);
    const timer = setTimeout(() => {
      api<{ conversations: Conversation[] }>(`/conversations?q=${encodeURIComponent(query.trim())}&limit=50&offset=0`)
        .then(data => { if (generation.current === current) { setResults(data.conversations); setMore(data.conversations.length === 50); } })
        .catch(err => { if (generation.current === current) setError(err.message); })
        .finally(() => { if (generation.current === current) setLoading(false); });
    }, 250);
    return () => { clearTimeout(timer); generation.current++; };
  }, [query]);
  async function loadMore() {
    const current = generation.current;
    setLoading(true); setError('');
    try {
      const data = await api<{ conversations: Conversation[] }>(`/conversations?q=${encodeURIComponent(query.trim())}&limit=50&offset=${results.length}`);
      if (current === generation.current) { setResults(previous => [...previous, ...data.conversations]); setMore(data.conversations.length === 50); }
    } catch (err) { if (current === generation.current) setError((err as Error).message); }
    finally { if (current === generation.current) setLoading(false); }
  }
  return <ManagementDialog title="Tìm kiếm cuộc trò chuyện" drumHeader onClose={onClose}>
    <div className="conversation-search">
      <label className="sr-only" htmlFor="conversation-query">Tìm theo tiêu đề hoặc nội dung</label>
      <input ref={input} id="conversation-query" type="search" maxLength={200} value={query} placeholder="Tìm trong các cuộc trò chuyện…" onChange={event => setQuery(event.target.value)} />
      {error && <div className="alert error" role="alert">{error}</div>}
      {loading && <p className="muted small" role="status">Đang tìm…</p>}
      {!loading && !error && !results.length && <p className="muted small">Không tìm thấy cuộc trò chuyện.</p>}
      <div className="conversation-search-results">{results.map(item => <button key={item.id} onClick={() => { onClose(); onOpen(item.id); }}><span>{item.title}</span><time>{new Date(item.created_at).toLocaleDateString('vi-VN')}</time></button>)}</div>
      {more && <button disabled={loading} onClick={loadMore}>Xem thêm</button>}
    </div>
  </ManagementDialog>;
}
