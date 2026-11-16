import type { ChatEvent } from '../types';

let csrfToken: string | null = null;
export function setCsrfToken(value: string | null) { csrfToken = value; }
export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}
function authHeaders(init?: RequestInit) {
  const headers = new Headers(init?.headers);
  if (csrfToken && !['GET', 'HEAD', 'OPTIONS'].includes((init?.method || 'GET').toUpperCase())) headers.set('X-CSRF-Token', csrfToken);
  return headers;
}
function expired(status: number, path: string) {
  if (status === 401 && !['/auth/login', '/auth/register', '/auth/me'].includes(path)) window.dispatchEvent(new Event('auth-expired'));
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch('/api' + path, { ...init, credentials: 'same-origin', headers: authHeaders(init) });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const validation = body.details?.map((entry: { loc: string[]; msg: string }) => `${entry.loc.join('.')}: ${entry.msg}`).join('; ');
    expired(response.status, path);
    throw new ApiError(body.message || validation || body.error || `HTTP ${response.status}`, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

// Parse incrementally: network packets can split UTF-8 characters and SSE frames.
export async function consumeSSE(stream: ReadableStream<Uint8Array>, onEvent: (event: ChatEvent) => void) {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let pending = '';
  try {
    while (true) {
      const { done, value } = await reader.read();
      pending += done ? decoder.decode() : decoder.decode(value, { stream: true });
      let end: number;
      while ((end = pending.indexOf('\n\n')) !== -1) {
        const frame = pending.slice(0, end);
        pending = pending.slice(end + 2);
        const data = frame.split('\n').filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart()).join('\n');
        if (data === '[DONE]') return;
        if (!data) continue;
        const event = JSON.parse(data) as ChatEvent;
        if (event.error) throw new Error(event.error);
        onEvent(event);
      }
      if (done) throw new Error('Kết nối kết thúc trước khi câu trả lời hoàn tất.');
    }
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

export async function sendChat(payload: object, onEvent: (event: ChatEvent) => void, signal: AbortSignal) {
  const response = await fetch('/api/chat', {
    method: 'POST', headers: authHeaders({ method: 'POST', headers: { 'Content-Type': 'application/json' } }),
    body: JSON.stringify(payload), signal, credentials: 'same-origin',
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    expired(response.status, '/chat');
    throw new ApiError(body.message || body.error || `HTTP ${response.status}`, response.status);
  }
  if (!response.body) throw new Error('Trình duyệt không hỗ trợ streaming.');
  await consumeSSE(response.body, onEvent);
}
