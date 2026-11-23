import { useEffect, useRef, useState } from 'react';

export default function MessageActions({ content }: { content: string }) {
  const [copied, setCopied] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState('');
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const utterance = useRef<SpeechSynthesisUtterance | null>(null);
  const speechAvailable = typeof window.speechSynthesis !== 'undefined' && typeof SpeechSynthesisUtterance !== 'undefined';
  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
    if (utterance.current) {
      utterance.current.onend = null; utterance.current.onerror = null;
      window.speechSynthesis?.cancel();
    }
  }, []);
  async function copy() {
    setError('');
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => setCopied(false), 1800);
    } catch { setError('Không thể sao chép. Bạn có thể chọn văn bản để sao chép.'); }
  }
  function read() {
    if (!speechAvailable) return;
    setError('');
    if (speaking) { window.speechSynthesis.cancel(); setSpeaking(false); utterance.current = null; return; }
    window.speechSynthesis.cancel();
    const speech = new SpeechSynthesisUtterance(content);
    speech.lang = 'vi-VN';
    const voice = window.speechSynthesis.getVoices().find(item => item.lang.toLowerCase().startsWith('vi'));
    if (voice) speech.voice = voice;
    speech.onend = () => { setSpeaking(false); utterance.current = null; };
    speech.onerror = event => {
      setSpeaking(false); utterance.current = null;
      if (!['canceled', 'interrupted'].includes(event.error)) setError('Không thể đọc. Kiểm tra giọng đọc trên trình duyệt.');
    };
    utterance.current = speech; setSpeaking(true); window.speechSynthesis.speak(speech);
  }
  return <div className="message-actions-wrap"><div className="message-actions">
    <button type="button" aria-label={copied ? 'Đã sao chép' : 'Sao chép câu trả lời'} title={copied ? 'Đã sao chép' : 'Sao chép'} onClick={copy}>
      {copied ? <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="m5 12 4 4L19 6"/></svg> : <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><rect x="4" y="7" width="12" height="14" rx="3"/><path d="M9 7V5a3 3 0 0 1 3-3h6a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-2"/></svg>}
    </button>
    <button type="button" disabled={!speechAvailable} aria-label={speaking ? 'Dừng đọc' : 'Đọc câu trả lời'} title={!speechAvailable ? 'Trình duyệt chưa hỗ trợ đọc' : speaking ? 'Dừng đọc' : 'Đọc câu trả lời'} aria-pressed={speaking} onClick={read}>
      <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m11 4-6 5H2v6h3l6 5Z"/>{speaking ? <path d="M17 8v8M21 8v8"/> : <><path d="M15 8a6 6 0 0 1 0 8M18 4a11 11 0 0 1 0 16"/></>}</svg>
    </button>
  </div>{error && <p className="small" role="alert">{error}</p>}</div>;
}
