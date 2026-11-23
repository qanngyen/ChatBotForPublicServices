import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api';

interface Status {
  provider: string; configured: boolean; model?: string; profile_id?: string;
  dimensions?: number; total_chunks: number; chunks_matching_profile?: number;
  chunks_to_reindex?: number; message?: string;
}

export default function EmbeddingStatus({ refreshToken }: { refreshToken: unknown }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const refresh = useCallback(async () => {
    try { setStatus(await api<Status>('/embeddings/status')); setError(''); }
    catch (err) { setError((err as Error).message); }
  }, []);
  useEffect(() => { void refresh(); }, [refresh, refreshToken]);
  async function check() {
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await api<{ dimensions: number }>('/embeddings/check', { method: 'POST' });
      await refresh(); setNotice(`Kết nối Colab và profile hợp lệ · ${result.dimensions} chiều.`);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  return <section className="panel embedding-status" aria-label="Trạng thái embedding">
    <div className="list-heading"><h2>Embedding và tìm kiếm</h2><div className="embedding-actions"><button disabled={busy} onClick={() => { void refresh(); }}>Làm mới</button>{status?.provider === 'colab_http' && <button disabled={busy || !status.configured} onClick={check}>{busy ? 'Đang kiểm tra…' : 'Kiểm tra embedding Colab'}</button>}</div></div>
    {status && <p className="small muted">{status.provider === 'disabled' ? 'Đang dùng tìm kiếm từ khóa BM25; chưa bật embedding.' : `${status.provider === 'colab_http' ? 'ViLegalBERT trên Colab' : status.model || status.provider} · ${status.configured ? 'Đã cấu hình' : 'Cần bổ sung cấu hình'}`}</p>}
    {status?.configured && <p className="small">{status.chunks_matching_profile}/{status.total_chunks} chunk khớp profile hiện tại · {status.chunks_to_reindex} chunk cần lập lại chỉ mục.</p>}
    {status?.profile_id && <details><summary className="small">Model và profile</summary><p className="small muted">{status.model} · {status.dimensions} chiều</p><code className="profile-id">{status.profile_id}</code></details>}
    {status?.message && <p className="small danger-link">{status.message}</p>}
    {error && <div className="alert error" role="alert">{error}</div>}{notice && <div className="alert success" role="status">{notice}</div>}
  </section>;
}
