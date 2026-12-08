import AnswerMarkdown, { FieldAnswer } from '../components/chat/AnswerMarkdown';
import MessageActions from '../components/chat/MessageActions';
import ProcedureSummaryDialog from '../components/chat/ProcedureSummaryDialog';
import ConversationSearch from '../components/chat/ConversationSearch';
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import ConversationHistory from '../components/chat/ConversationHistory';
import Sources from '../components/chat/Sources';
import IntentConfirmation from '../components/chat/IntentConfirmation';
import AccountMenu from '../components/AccountMenu';
import KnowledgeManagement from './KnowledgeManagement';
import DocumentChunks from './DocumentChunks';
import ManagementDialog from '../components/ManagementDialog';
import { api, loadCatalog, sendChat } from '../services/api';
import { navigate, useLocation } from '../services/navigation';
import type { ChatProgress, Conversation, Message, Source, ProcedureSummary, User } from '../types';

type SourceView = { sources: Source[]; initialSource: Source | null };
type Confirmation = { proposal_id: number; fields: string[]; details: string };

const progressLabels: Record<ChatProgress['stage'], string> = {
  searching: 'Đang tìm kiếm tài liệu',
  thinking: 'Đang suy nghĩ',
  answering: 'Đang đưa ra câu trả lời',
};

export default function Workspace({ user, logout }: { user: User; logout: () => Promise<void> }) {
  const location = useLocation();
  const management = user.role === 'staff' ? /^\/(documents|procedures)(?:\/([\w-]+))?$/.exec(location.split('?')[0]) : null;
  const openChat = () => navigate(conversationId ? `/chat/${conversationId}` : '/chat');
  const [procedures, setProcedures] = useState<ProcedureSummary[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [sourceView, setSourceView] = useState<SourceView | null>(null);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [deleting, setDeleting] = useState<Conversation | null>(null);
  const abort = useRef<AbortController | null>(null);
  const loadedConversation = useRef<number | null>(null);
  const messageViewport = useRef<HTMLDivElement>(null);
  const questionInput = useRef<HTMLTextAreaElement>(null);
  const resizeQuestion = useCallback(() => {
    const input = questionInput.current;
    if (!input) return;
    input.style.height = 'auto';
    const limit = Math.min(200, window.innerHeight * 0.25);
    input.style.height = `${Math.min(input.scrollHeight, limit)}px`;
    input.style.overflowY = input.scrollHeight > limit ? 'auto' : 'hidden';
  }, []);
  useLayoutEffect(resizeQuestion, [draft, messages.length, resizeQuestion]);
  useEffect(() => {
    const input = questionInput.current;
    if (!input || typeof ResizeObserver === 'undefined') return;
    let width = input.clientWidth;
    const observer = new ResizeObserver(() => {
      if (input.clientWidth !== width) { width = input.clientWidth; resizeQuestion(); }
    });
    observer.observe(input);
    window.addEventListener('resize', resizeQuestion);
    return () => { observer.disconnect(); window.removeEventListener('resize', resizeQuestion); };
  }, [resizeQuestion]);

  const refreshConversations = useCallback(async () => {
    const result = await api<{ conversations: Conversation[] }>('/conversations?limit=100');
    setConversations(result.conversations);
  }, []);
  const refreshProcedures = useCallback(async () => {
    setProcedures(await loadCatalog<ProcedureSummary>('/procedures', 'procedures'));
  }, []);
  useEffect(() => {
    Promise.all([refreshConversations(), refreshProcedures()]).catch(err => setError(err.message));
    return () => abort.current?.abort();
  }, [refreshConversations, refreshProcedures]);
  useEffect(() => {
    const viewport = messageViewport.current;
    if (viewport) viewport.scrollTop = viewport.scrollHeight;
  }, [messages]);

  useEffect(() => {
    if (!location.startsWith('/chat')) return;
    const match = /^\/chat\/([1-9]\d*)$/.exec(location);
    const id = match ? Number(match[1]) : null;
    if (id === null && loadedConversation.current === null) {
      setConversationId(null);
      setBusy(false);
      return;
    }
    if (id === loadedConversation.current) return;
    abort.current?.abort();
    setConversationId(id); setMessages([]); setSourceView(null); setError('');
    if (!id) { loadedConversation.current = null; setBusy(false); return; }
    let active = true;
    setBusy(true);
    api<{ messages: Message[] }>(`/conversations/${id}`).then(result => {
      if (!active) return;
      loadedConversation.current = id;
      setMessages(result.messages);
    }).catch(err => { if (active) { setError(err.message); loadedConversation.current = null; navigate('/chat', true); } })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [location]);
  function newConversation() {
    loadedConversation.current = null;
    navigate('/chat');
    setConversationId(null);
    setMessages([]);
    setSourceView(null);
    setError('');
  }
  async function openConversation(id: number) { if (!busy) navigate(`/chat/${id}`); }
  async function deleteConversation() {
    if (!deleting || busy) return;
    setBusy(true); setError('');
    try {
      await api(`/conversations/${deleting.id}`, { method: 'DELETE' });
      setConversations(previous => previous.filter(item => item.id !== deleting.id));
      if (conversationId === deleting.id) {
        loadedConversation.current = null; navigate('/chat', true);
        setConversationId(null); setMessages([]); setSourceView(null); setDraft('');
      }
      setDeleting(null);
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    await sendQuestion(draft.trim());
  }
  async function sendQuestion(question: string, procedureId: string | null = null, confirmation?: Confirmation) {
    if (!question || busy) return;
    setBusy(true); setError(''); setDraft('');
    const tempId = -Date.now();
    setMessages(previous => [
      ...previous,
      { id: tempId, role: 'user', content: question, sources: [], status: 'completed' },
      { id: tempId - 1, client_id: tempId - 1, role: 'assistant', content: '', sources: [], status: 'pending' },
    ]);
    const controller = new AbortController(); abort.current = controller;
    let assistantId = tempId - 1;
    try {
      const payload = {
        message: question, conversation_id: conversationId, procedure_id: procedureId,
        ...(confirmation && { intent_action: 'confirm', ...confirmation }),
      };
      await sendChat(payload, data => {
        if (data.conversation_id) {
          loadedConversation.current = data.conversation_id;
          navigate(`/chat/${data.conversation_id}`, true);
          setConversationId(data.conversation_id);
          if (!conversationId) {
            const id = data.conversation_id;
            setConversations(previous => previous.some(item => item.id === id) ? previous : [{ id, title: question.replace(/\s+/g, ' '), created_at: new Date().toISOString() }, ...previous]);
          }
        }
        const currentAssistantId = assistantId;
        setMessages(previous => previous.map(message => {
          if (message.id !== currentAssistantId) return message;
          const updated = { ...message };
          if (data.message_id) updated.id = data.message_id;
          if (data.delta) updated.content += data.delta;
          if (data.sources) updated.sources = data.sources;
          if (data.answer_data) updated.answer_data = data.answer_data;
          if (data.progress) updated.progress = data.progress;
          if (data.saved) {
            updated.status = 'completed';
            delete updated.progress;
          }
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

  const recentMessages = [...messages].reverse();
  const lastAssistant = recentMessages.find(message => message.role === 'assistant' && message.id > 0);
  const lastProcedure = recentMessages.find(message => message.answer_data?.procedure)?.answer_data?.procedure;

  if (management?.[1] === 'documents' && management[2] && new URLSearchParams(location.split('?')[1]).get('view') === 'chunks') {
    return <DocumentChunks key={management[2]} id={management[2]} />;
  }
  if (management) return <KnowledgeManagement key={management[0]} kind={management[1] as 'documents' | 'procedures'}
    id={management[2]} onPublish={refreshProcedures} />;

  return <div className="app-shell">
    {deleting && <ManagementDialog title="Xóa cuộc trò chuyện" busy={busy} onClose={() => { setDeleting(null); setError(''); }}>
      <p>Bạn muốn xóa <strong>{deleting.title}</strong>?</p><p className="muted">Toàn bộ tin nhắn trong cuộc trò chuyện này sẽ bị xóa.</p>
      {error && <div role="alert" className="alert error">{error}</div>}
      <div className="management-dialog-actions"><button disabled={busy} onClick={() => setDeleting(null)}>Hủy</button><button className="destructive" disabled={busy} onClick={deleteConversation}>{busy ? 'Đang xóa…' : 'Xóa cuộc trò chuyện'}</button></div>
    </ManagementDialog>}
    {summaryOpen && <ProcedureSummaryDialog procedures={procedures}
      initialId={lastProcedure?.id ?? ''} onClose={() => setSummaryOpen(false)} />}
    {searchOpen && <ConversationSearch onClose={() => setSearchOpen(false)} onOpen={openConversation} />}
    <header className="minimal-header">
      <div className={`sidebar-brand-controls ${sidebarOpen ? '' : 'sidebar-collapsed'}`}>
        <button className="icon-button" aria-label="Thanh bên" aria-expanded={sidebarOpen} onClick={() => setSidebarOpen(value => !value)}><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/></svg></button>
        {sidebarOpen && <span className="chatbot-name"><span>Tra cứu</span><span>dịch vụ hành chính công</span></span>}
      </div>

    </header>
    <AccountMenu onChat={openChat} user={user} logout={logout} disabled={busy} />
    <div className={`portal-body ${sidebarOpen ? 'sidebar-open' : ''}`}>
    <aside className="sidebar" aria-label="Lịch sử hội thoại" hidden={!sidebarOpen}>
      <div className="sidebar-action-group">
      <button className="new-chat" onClick={newConversation} disabled={busy}><span>＋</span> Tạo mới</button>

      <button className="history-search-button" disabled={busy} onClick={() => setSearchOpen(true)}><svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><circle cx="10.5" cy="10.5" r="7.5"/><path d="m16 16 5 5"/></svg><span>Tìm kiếm</span></button>
      </div>
      <section className="sidebar-activity" aria-label="Hoạt động gần đây">
      <div className="sidebar-label history-label">Hoạt động gần đây</div>
      <ConversationHistory conversations={conversations} activeId={conversationId} userId={user.id} busy={busy} onOpen={openConversation} onDelete={conversation => { setError(''); setDeleting(conversation); }} />
      </section>
    </aside>
    <main className="workspace">
      {error && !deleting && <div role="alert" className="alert error global-error">{error}<button onClick={() => setError('')} aria-label="Đóng thông báo">✕</button></div>}
      <div className={`chat-layout ${messages.length === 0 ? 'chat-empty' : ''}`}>
        <section className="chat-main">
          <div className="messages" ref={messageViewport} aria-live="polite">
            {messages.length === 0 ? <div className="welcome"><h1 className="greeting-heading"><img className="greeting-drum" src="/trong-dong.png" alt="" /><span>Xin chào, {user.full_name}</span></h1></div> : <div className="message-list">
              {messages.map(message => <ChatMessage
                key={message.client_id ?? message.id}
                message={message}
                showConfirmation={message.id === lastAssistant?.id}
                procedures={procedures}
                busy={busy}
                showSources={setSourceView}
                confirm={(id, fields, details) => void sendQuestion('Xác nhận nội dung tra cứu.', id,
                  { proposal_id: message.id, fields, details })}
              />)}
            </div>}
          </div>
          <div className="composer-area"><form className="composer" onSubmit={submit}><label className="sr-only" htmlFor="question">Câu hỏi về dịch vụ công</label><textarea ref={questionInput} id="question" placeholder="Hôm nay tôi có thể giúp gì cho bạn?" value={draft} maxLength={4000} disabled={busy} rows={1} onChange={event => setDraft(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} /><div className="composer-bottom"><div className="composer-actions"><button type="button" className="summary-trigger" aria-label="Tổng hợp thông tin" title="Tổng hợp thông tin" disabled={busy} onClick={() => setSummaryOpen(true)}><svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 12h8M8 16h8M8 19h5"/></svg></button></div>{busy ? <button type="button" className="send-button" onClick={() => abort.current?.abort()} disabled={!abort.current} aria-label="Dừng câu trả lời">■</button> : <button className="send-button" disabled={!draft.trim()} aria-label="Gửi câu hỏi" type="submit">↑</button>}</div></form></div>
        </section>
        {sourceView && <Sources sources={sourceView.sources} initialSource={sourceView.initialSource}
          onClose={() => setSourceView(null)} />}
      </div>
    </main>
    </div>
  </div>;
}

function ChatMessage({ message, showConfirmation, procedures, busy, showSources, confirm }: {
  message: Message;
  showConfirmation: boolean;
  procedures: ProcedureSummary[];
  busy: boolean;
  showSources: (view: SourceView) => void;
  confirm: (id: string, fields: string[], details: string) => void;
}) {
  const { role, content, status, sources, progress } = message;
  const intent = message.answer_data?.pending_intent;
  const Answer = intent ? AnswerMarkdown : FieldAnswer;
  const assistantAnswer = role === 'assistant' && content;

  return <article className={`message ${role}`}>
    <div className="message-body">
      <div className={assistantAnswer ? 'message-content assistant-markdown' : 'message-content'}>
        {assistantAnswer
          ? <Answer content={content} sources={sources} open={initialSource => showSources({ sources, initialSource })} />
          : content}
      </div>
      {status === 'pending' && <div className="chat-progress">
        <span className="chat-progress-indicator" aria-hidden="true" />
        <div>
          <div>{progress ? progressLabels[progress.stage] : 'Đang xử lý yêu cầu'}…</div>
          {progress && <div className="chat-progress-field">
            {progress.index}/{progress.total} · {progress.field}
          </div>}
        </div>
      </div>}
      {status === 'interrupted' && <div className="small muted">Câu trả lời bị gián đoạn.</div>}
      {showConfirmation && intent && <IntentConfirmation
        intent={intent} procedures={procedures} busy={busy} confirm={confirm} />}
      {sources.length > 0 && <button type="button" className="citation-button"
        onClick={() => showSources({ sources, initialSource: null })}>
        Tài liệu tham khảo ({sources.length})
      </button>}
      {assistantAnswer && status === 'completed' && <MessageActions content={content} />}
    </div>
  </article>;
}
