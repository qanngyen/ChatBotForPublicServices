import { useCallback, useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import Sources from './components/chat/Sources';
import Documents from './pages/Documents';
import Procedures from './pages/Procedures';
import AuthGate from './components/AuthGate';
import AccountMenu from './components/AccountMenu';
import { api, sendChat } from './services/api';
import type { Conversation, DocumentRecord, Health, Message, Source, ProcedureSummary, User } from './types';

const suggestions = ['Thành phần hồ sơ đăng ký khai sinh', 'Thời hạn giải quyết thủ tục', 'Cơ quan tiếp nhận hồ sơ'];

export default function App() {
  return <AuthGate>{(user, logout) => <Workspace key={user.id} user={user} logout={logout} />}</AuthGate>;
}

function Workspace({ user, logout }: { user: User; logout: () => Promise<void> }) {
  const isStaff = user.role === 'staff';
  const [page, setPage] = useState<'chat' | 'documents' | 'procedures'>('chat');
  const [procedures, setProcedures] = useState<ProcedureSummary[]>([]);
  const [selectedProcedureId, setSelectedProcedureId] = useState('');
  const [health, setHealth] = useState<Health | null>(null);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [places, setPlaces] = useState<string[]>([]);
  const [documentTotal, setDocumentTotal] = useState(0);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [draft, setDraft] = useState('');
  const [jurisdiction, setJurisdiction] = useState('');
  const [asOf, setAsOf] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const abort = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);

  const refreshDocuments = useCallback(async () => {
    if (!isStaff) {
      const facets = await api<{ jurisdictions: string[] }>('/documents/facets');
      setPlaces(facets.jurisdictions); return;
    }
    const [result, facets] = await Promise.all([
      api<{ documents: DocumentRecord[]; total: number }>('/documents?limit=100'),
      api<{ jurisdictions: string[] }>('/documents/facets'),
    ]);
    setDocuments(result.documents); setDocumentTotal(result.total);
    setPlaces(facets.jurisdictions);
  }, [isStaff]);
  async function loadMoreDocuments() {
    const result = await api<{ documents: DocumentRecord[] }>('/documents?limit=100&offset=' + documents.length);
    setDocuments(previous => [...previous, ...result.documents]);
  }
  const refreshConversations = useCallback(async () => {
    const result = await api<{ conversations: Conversation[] }>('/conversations?limit=100');
    setConversations(result.conversations);
  }, []);
  const refreshProcedures = useCallback(async () => {
    const loaded: ProcedureSummary[] = [];
    let total = 0;
    do {
      const result = await api<{ procedures: ProcedureSummary[]; total: number }>('/procedures?limit=100&offset=' + loaded.length);
      loaded.push(...result.procedures); total = result.total;
      if (!result.procedures.length) break;
    } while (loaded.length < total);
    setProcedures(loaded);
  }, []);
  useEffect(() => {
    Promise.all([api<Health>('/health').then(setHealth), refreshDocuments(), refreshConversations(), refreshProcedures()]).catch(err => setError(err.message));
    return () => abort.current?.abort();
  }, [refreshDocuments, refreshConversations, refreshProcedures]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [messages]);

  function newConversation() { setPage('chat'); setConversationId(null); setMessages([]); setSources([]); setSelectedProcedureId(''); setError(''); }
  async function openConversation(id: number) {
    if (busy) return;
    setBusy(true); setError('');
    try {
      const result = await api<{ messages: Message[] }>(`/conversations/${id}`);
      setConversationId(id); setMessages(result.messages); setPage('chat');
      setSelectedProcedureId('');
      setSources([...result.messages].reverse().find(message => message.role === 'assistant')?.sources || []);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  async function deleteConversation() {
    if (!conversationId || busy || !window.confirm('Xóa hội thoại này?')) return;
    try { await api(`/conversations/${conversationId}`, { method: 'DELETE' }); newConversation(); await refreshConversations(); }
    catch (err) { setError((err as Error).message); }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const question = draft.trim();
    if (!question || busy) return;
    setBusy(true); setError(''); setDraft(''); setSources([]);
    const tempId = -Date.now();
    setMessages(previous => [...previous, { id: tempId, role: 'user', content: question, sources: [], status: 'completed' }, { id: tempId - 1, role: 'assistant', content: '', sources: [], status: 'pending' }]);
    const controller = new AbortController(); abort.current = controller;
    let assistantId = tempId - 1;
    try {
      await sendChat({ message: question, conversation_id: conversationId, procedure_id: selectedProcedureId || null, jurisdiction: jurisdiction || null, as_of: asOf || null }, data => {
        if (data.conversation_id) setConversationId(data.conversation_id);
        if (data.sources) setSources(data.sources);
        const currentAssistantId = assistantId;
        setMessages(previous => previous.map(message => {
          if (message.id !== currentAssistantId) return message;
          const updated = { ...message };
          if (data.message_id) updated.id = data.message_id;
          if (data.delta) updated.content += data.delta;
          if (data.sources) updated.sources = data.sources;
          if (data.answer_data) updated.answer_data = data.answer_data;
          if (data.saved) updated.status = 'completed';
          return updated;
        }));
        if (data.message_id) assistantId = data.message_id;
      }, controller.signal);
    } catch (err) {
      setError((err as Error).name === 'AbortError' ? 'Đã dừng nhận câu trả lời.' : (err as Error).message);
      setMessages(previous => previous.map(message => message.id === assistantId ? { ...message, status: 'interrupted' } : message));
    } finally {
      abort.current = null; setBusy(false);
      refreshConversations().catch(err => setError(err.message));
    }
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <a className="brand" href="#" onClick={event => { event.preventDefault(); if (!busy) newConversation(); }}><span className="brand-mark">C</span><span>Công dân<span className="brand-subtitle">TRỢ LÝ DỊCH VỤ CÔNG</span></span></a>
      <button className="new-chat" onClick={newConversation} disabled={busy}><span>＋</span> Cuộc trò chuyện mới <span>↗</span></button>
      <div className="sidebar-label">KHÔNG GIAN LÀM VIỆC</div>
      <button className={`nav-item ${page === 'chat' ? 'active' : ''}`} disabled={busy} onClick={() => setPage('chat')}><span>◌</span> Tra cứu thủ tục</button>
      {isStaff && <><button className={`nav-item ${page === 'documents' ? 'active' : ''}`} disabled={busy} onClick={() => setPage('documents')}><span>▤</span> Kho tài liệu <span className="nav-count">{documentTotal}</span></button>
      <button className={`nav-item ${page === 'procedures' ? 'active' : ''}`} disabled={busy} onClick={() => setPage('procedures')}><span>☷</span> Danh mục thủ tục <span className="nav-count">{procedures.length}</span></button></>}
      <div className="sidebar-label history-label">HỘI THOẠI GẦN ĐÂY</div>
      <div className="history-list">{conversations.length === 0 && <p className="small muted">Chưa có hội thoại.</p>}{conversations.map(conversation => <button key={conversation.id} disabled={busy} className={conversationId === conversation.id ? 'current' : ''} onClick={() => openConversation(conversation.id)} title={conversation.title}>◌ <span>{conversation.title}</span></button>)}</div>
      <div className="sidebar-footer"><span className={`connection-dot ${health ? 'connected' : ''}`} /><div>{health ? 'Backend đã kết nối' : 'Chưa kết nối backend'}<span>Không gian nghiên cứu local</span></div></div>
    </aside>
    <main className="workspace">
      <AccountMenu user={user} logout={logout} disabled={busy} />
      <header className="topbar"><div><span className="breadcrumb">Không gian làm việc</span><span className="divider">/</span><strong>{page === 'chat' ? 'Tra cứu thủ tục' : page === 'procedures' ? 'Danh mục thủ tục' : 'Kho tài liệu'}</strong></div><span className="mode-badge"><span />{health?.answer_mode === 'llm' ? 'Generative model' : health?.embedding_provider === 'colab_http' ? 'RAG - BERT / Colab' : 'RAG - BM25'}</span></header>
      {error && <div role="alert" className="alert error global-error">{error}<button onClick={() => setError('')} aria-label="Đóng thông báo">✕</button></div>}
      {page === 'documents' && isStaff ? <Documents documents={documents} total={documentTotal} refresh={refreshDocuments} loadMore={loadMoreDocuments} /> : page === 'procedures' && isStaff ? <Procedures documents={documents} procedures={procedures} refresh={async () => { await Promise.all([refreshProcedures(), refreshDocuments()]); }} /> : <div className="chat-layout">
        <section className="chat-main">
          <div className="procedure-filter"><label>Thủ tục<select value={selectedProcedureId} disabled={busy} onChange={event => setSelectedProcedureId(event.target.value)}><option value="">Tự nhận diện từ câu hỏi</option>{procedures.filter(procedure => procedure.status === 'active').map(procedure => <option key={procedure.id} value={procedure.id}>{procedure.name} ({procedure.code})</option>)}</select></label></div>
          <div className="mobile-history"><label>Hội thoại<select value={conversationId || ''} disabled={busy} onChange={event => event.target.value ? openConversation(Number(event.target.value)) : newConversation()}><option value="">Cuộc trò chuyện mới</option>{conversations.map(conversation => <option key={conversation.id} value={conversation.id}>{conversation.title}</option>)}</select></label></div>
          <div className="filterbar"><label>Địa bàn<select value={jurisdiction} disabled={busy} onChange={event => setJurisdiction(event.target.value)}><option value="">Chưa chọn / toàn quốc</option>{places.map(place => <option key={place}>{place}</option>)}</select></label><label>Thời điểm<input type="date" value={asOf} disabled={busy} onChange={event => setAsOf(event.target.value)} aria-label="Thời điểm áp dụng; để trống dùng hôm nay" /></label>{conversationId && <button className="delete-chat" onClick={deleteConversation} disabled={busy}>Xóa hội thoại</button>}</div>
          <div className="messages" aria-live="polite" aria-busy={busy}>
            {messages.length === 0 ? <div className="welcome"><div className="welcome-icon">✳</div><div className="eyebrow">THÔNG TIN RÕ RÀNG. CÓ NGUỒN ĐỐI CHIẾU.</div><h1>Bạn cần tìm hiểu<br />thủ tục nào hôm nay?</h1><p>Tra cứu hồ sơ, trình tự và cơ quan thực hiện<br className="desktop-break" /> từ tài liệu dịch vụ công bạn đã cung cấp.</p><div className="suggestions">{suggestions.map((text, index) => <button key={text} onClick={() => setDraft(text)}><span className="suggestion-icon">{['▤', '◷', '⌂'][index]}</span><span>{text}</span><span>↗</span></button>)}</div>{isStaff && (documentTotal === 0 ? <button className="empty-action" onClick={() => setPage('documents')}>Bắt đầu bằng việc thêm tài liệu nguồn →</button> : procedures.length === 0 && <button className="empty-action" onClick={() => setPage('procedures')}>Tạo thủ tục và gắn tài liệu nguồn →</button>)}</div> : <div className="message-list">{messages.map(message => <article className={`message ${message.role}`} key={message.id}><div className="message-avatar">{message.role === 'user' ? 'B' : '✳'}</div><div className="message-body"><div className="message-author">{message.role === 'user' ? 'Bạn' : 'Trợ lý Công dân'}{message.answer_data?.procedure && <span className="procedure-tag"> · {message.answer_data.procedure.name}</span>}</div><div className="message-content">{message.content || (message.status === 'pending' ? 'Đang xác định thủ tục và tìm tài liệu…' : 'Câu trả lời chưa hoàn tất.')}</div>{message.status === 'interrupted' && <div className="small muted">Câu trả lời bị gián đoạn.</div>}{message.answer_data?.candidates?.map(candidate => <button key={candidate.id} className="citation-button" disabled={busy} onClick={() => { setSelectedProcedureId(candidate.id); setDraft('Hướng dẫn thủ tục ' + candidate.name); }}>{candidate.name} ({candidate.code}) →</button>)}{message.sources.length > 0 && <><button className="citation-button" onClick={() => setSources(message.sources)}>▤ {message.sources.length} nguồn tài liệu ↗</button><div className="answer-source-links">{message.sources.map(source => <a key={source.chunk_id} href={source.google_file_url || source.source_url || undefined} target="_blank" rel="noreferrer">[{source.citation}] {source.title} · Nguồn ↗</a>)}</div></>}</div></article>)}</div>}
            <div ref={end} />
          </div>
          <div className="composer-area"><form className="composer" onSubmit={submit}><label className="sr-only" htmlFor="question">Câu hỏi về dịch vụ công</label><textarea id="question" placeholder="Đặt câu hỏi về thủ tục bạn cần tra cứu…" value={draft} maxLength={8000} disabled={busy} rows={2} onChange={event => setDraft(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} /><div className="composer-bottom"><span>▤ Trả lời dựa trên kho tài liệu</span>{busy ? <button type="button" className="send-button" onClick={() => abort.current?.abort()} disabled={!abort.current} aria-label="Dừng câu trả lời">■</button> : <button className="send-button" disabled={!draft.trim()} aria-label="Gửi câu hỏi" type="submit">↑</button>}</div></form><p className="composer-note">Kiểm tra nguồn và phạm vi áp dụng. Nội dung trích xuất không thay thế xác nhận của cơ quan tiếp nhận.</p></div>
        </section>
        <Sources sources={sources} />
      </div>}
    </main>
  </div>;
}
