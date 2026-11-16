import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, consumeSSE, setCsrfToken, sendChat } from './api';
import type { ChatEvent } from '../types';

function byteStream(text: string) {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream<Uint8Array>({ start(controller) {
    // One byte per packet exercises multibyte Vietnamese and split SSE frames.
    for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
    controller.close();
  } });
}

describe('streaming chat', () => {
  it('decodes split UTF-8 and metadata', async () => {
    const events: ChatEvent[] = [];
    await consumeSSE(byteStream('data: {"conversation_id":1}\n\ndata: {"delta":"Hồ sơ"}\n\ndata: [DONE]\n\n'), event => events.push(event));
    expect(events).toEqual([{ conversation_id: 1 }, { delta: 'Hồ sơ' }]);
  });
  it('reports application errors', async () => {
    await expect(consumeSSE(byteStream('data: {"error":"Không thể trả lời"}\n\n'), () => {})).rejects.toThrow('Không thể trả lời');
  });
  it('does not treat a truncated reply as success', async () => {
    await expect(consumeSSE(byteStream('data: {"delta":"partial"}\n\n'), () => {})).rejects.toThrow('Kết nối kết thúc');
  });
});

describe('authenticated requests', () => {
  afterEach(() => { setCsrfToken(null); vi.unstubAllGlobals(); });
  it('sends the CSRF token and same-origin cookie credentials for mutations', async () => {
    const mocked = vi.fn().mockResolvedValue(new Response('{}', { headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', mocked);
    setCsrfToken('test-csrf');
    await api('/documents', { method: 'POST', body: new FormData() });
    const options = mocked.mock.calls[0][1] as RequestInit;
    expect(options.credentials).toBe('same-origin');
    expect(new Headers(options.headers).get('X-CSRF-Token')).toBe('test-csrf');
    expect(new Headers(options.headers).has('Content-Type')).toBe(false);
  });
  it('also protects streaming chat requests', async () => {
    const mocked = vi.fn().mockResolvedValue(new Response(byteStream('data: [DONE]\n\n')));
    vi.stubGlobal('fetch', mocked);
    setCsrfToken('chat-csrf');
    await sendChat({ message: 'test' }, () => {}, new AbortController().signal);
    expect(new Headers(mocked.mock.calls[0][1].headers).get('X-CSRF-Token')).toBe('chat-csrf');
  });
  it('returns expired sessions to the authentication screen', async () => {
    const dispatchEvent = vi.fn();
    vi.stubGlobal('window', { dispatchEvent });
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{"message":"Please log in"}', { status: 401 })));
    await expect(api('/conversations')).rejects.toMatchObject({ status: 401 });
    expect(dispatchEvent.mock.calls[0][0].type).toBe('auth-expired');
  });
});
