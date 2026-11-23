import { useState } from 'react';
import type { Conversation } from '../../types';

interface Props {
  conversations: Conversation[];
  activeId: number | null;
  userId: string;
  busy: boolean;
  onOpen: (id: number) => void;
  onDelete: (conversation: Conversation) => void;
}

export default function ConversationHistory({ conversations, activeId, userId, busy, onOpen, onDelete }: Props) {
  const storageKey = `chat-pins:${userId}`;
  const [pins, setPins] = useState<number[]>(() => {
    try {
      const stored: unknown = JSON.parse(localStorage.getItem(storageKey) || '[]');
      return Array.isArray(stored) ? stored.filter((id): id is number => Number.isSafeInteger(id)) : [];
    } catch { return []; }
  });
  function togglePin(id: number) {
    const next = pins.includes(id) ? pins.filter(item => item !== id) : [...pins, id];
    setPins(next);
    try { localStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* Pins still work for this session. */ }
  }
  const sorted = [...conversations.filter(item => pins.includes(item.id)), ...conversations.filter(item => !pins.includes(item.id))];
  return <div className="history-list">
    {!sorted.length && <p className="small muted">Chưa có hội thoại.</p>}
    {sorted.map(conversation => <div className={`history-row ${activeId === conversation.id ? 'current' : ''}`} key={conversation.id}>
      <button className="history-open" disabled={busy} aria-current={activeId === conversation.id ? 'true' : undefined} title={conversation.title} onClick={() => { onOpen(conversation.id); }}><span>{conversation.title}</span></button>
      <div className="history-actions">
        <button className={`history-pin ${pins.includes(conversation.id) ? 'pinned' : ''}`} disabled={busy} aria-label={`${pins.includes(conversation.id) ? 'Bỏ ghim' : 'Ghim'} ${conversation.title}`} aria-pressed={pins.includes(conversation.id)} title={pins.includes(conversation.id) ? 'Bỏ ghim' : 'Ghim'} onClick={() => togglePin(conversation.id)}><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="m16 3 5 5-3 1-4 5v3l-3-3-7 7 7-7-3-3h3l5-4z"/></svg></button>
        <button className="history-delete" disabled={busy} aria-label={`Xóa cuộc trò chuyện ${conversation.title}`} title="Xóa cuộc trò chuyện" onClick={() => onDelete(conversation)}><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg></button>
      </div>
    </div>)}
  </div>;
}
