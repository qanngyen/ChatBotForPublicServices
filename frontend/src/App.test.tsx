// @vitest-environment jsdom
import { act } from 'react';
import type { ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import App from './App';
import { api } from './services/api';
import type { User } from './types';

const session = vi.hoisted(() => ({ role: 'staff' as 'staff' | 'citizen', logout: vi.fn() }));
vi.mock('./components/AuthGate', () => ({ default: ({ children }: { children: (user: User, logout: () => Promise<void>) => ReactNode }) => children({ id: 'a', username: 'uat', full_name: 'An', role: session.role }, session.logout) }));
vi.mock('./services/api', () => ({ api: vi.fn(), sendChat: vi.fn(), setCsrfToken: vi.fn() }));
let host: HTMLDivElement;
let root: ReturnType<typeof createRoot>;
beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  session.role = 'staff'; session.logout.mockReset();
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  vi.mocked(api).mockImplementation(async path => {
    if (path.startsWith('/procedures?')) return { procedures: [], total: 0 } as never;
    if (path.startsWith('/conversations?')) return { conversations: [] } as never;
    if (path.startsWith('/procedure-drafts?')) return { drafts: [] } as never;
    throw new Error(path);
  });
  host = document.createElement('div'); document.body.append(host); root = createRoot(host);
});
afterEach(async () => { await act(async () => root.unmount()); host.remove(); vi.restoreAllMocks(); });
async function render() { await act(async () => root.render(<App />)); }
async function click(element: Element | null) { expect(element).not.toBeNull(); await act(async () => (element as HTMLElement).click()); }
function button(text: string) { return Array.from(document.querySelectorAll('button')).find(item => item.textContent === text) || null; }

it.each([false, true])('deletes a history entry and only clears messages when it is active (%s)', async active => {
  const original = vi.mocked(api).getMockImplementation()!;
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path.startsWith('/conversations?')) return { conversations: [{ id: 12, title: 'Hồ sơ cũ', created_at: '' }] } as never;
    if (path === '/conversations/12') return (options?.method === 'DELETE' ? {} : { messages: [{ id: 1, role: 'user', content: 'Nội dung cũ', sources: [], status: 'completed' }] }) as never;
    return original(path, options);
  });
  await render();
  if (active) {
    await click(document.querySelector('.history-open'));
      expect(document.querySelector('.message-content')?.textContent).toBe('Nội dung cũ');
  }
  await click(document.querySelector('.history-delete'));
  expect(document.querySelector('dialog[open]')).not.toBeNull();
  expect(vi.mocked(api).mock.calls.some(([, options]) => options?.method === 'DELETE')).toBe(false);
  await click(button('Hủy'));
  expect(document.querySelector('.history-row')).not.toBeNull();
  await click(document.querySelector('.history-delete'));
  await click(button('Xóa cuộc trò chuyện'));
  expect(vi.mocked(api)).toHaveBeenCalledWith('/conversations/12', { method: 'DELETE' });
  expect(document.querySelector('.history-row')).toBeNull();
  expect(document.querySelector('dialog')).toBeNull();
  expect(document.querySelector('.message-content')).toBeNull();
});

it('retains history and shows an error when deletion fails', async () => {
  const original = vi.mocked(api).getMockImplementation()!;
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path.startsWith('/conversations?')) return { conversations: [{ id: 12, title: 'Hồ sơ cũ', created_at: '' }] } as never;
    if (options?.method === 'DELETE') throw new Error('Không thể xóa');
    return original(path, options);
  });
  await render();
  await click(document.querySelector('.history-delete'));
  await click(button('Xóa cuộc trò chuyện'));
  expect(document.querySelector('dialog [role="alert"]')?.textContent).toBe('Không thể xóa');
  expect(document.querySelector('.history-row')).not.toBeNull();
});

it('opens with greeting and composer, with history visible and filters, sources and tools closed', async () => {
  await render();
  expect(document.querySelector('h1')?.textContent).toContain('An');
  expect(document.querySelector('textarea')).not.toBeNull();
  expect(document.querySelector('aside.sidebar')?.hasAttribute('hidden')).toBe(false);
  expect(document.querySelector('.chat-options')).toBeNull();
  expect(document.querySelector('.sources-panel')).toBeNull();
  expect(document.querySelector('.portal-navigation')).toBeNull();
  expect(document.querySelector('.tools-menu')?.hasAttribute('open')).toBe(false);
  expect(document.querySelector('aside.sidebar')?.hasAttribute('hidden')).toBe(false);
  await click(document.querySelector('[aria-label="Thanh bên"]'));
  expect(document.querySelector('aside.sidebar')?.hasAttribute('hidden')).toBe(true);
  expect(document.querySelector('.chatbot-name')).toBeNull();
  await click(document.querySelector('[aria-label="Thanh bên"]'));
  expect(document.querySelector('aside.sidebar')?.hasAttribute('hidden')).toBe(false);
  expect(document.querySelector('.chatbot-name')).not.toBeNull();
  expect(document.querySelector('.speech-placeholder')?.hasAttribute('disabled')).toBe(true);
  expect(document.querySelector('.chat-options')).toBeNull();
});

it('opens procedure management through tools and returns to chat', async () => {
  await render();
  await click(document.querySelector('[aria-label="Công cụ"]'));
  await click(button('Quản lý thủ tục'));
  expect(document.querySelector('.procedure-browser')).not.toBeNull();
  expect(document.querySelector('aside.sidebar')).toBeNull();
  expect(document.querySelector('[aria-label="Thanh bên"]')).toBeNull();
  expect(document.querySelector('.tools-menu')?.hasAttribute('open')).toBe(false);
  await click(document.querySelector('[aria-label="Công cụ"]'));
  await click(button('Chat'));
  expect(document.querySelector('textarea')).not.toBeNull();
  expect(document.querySelector('aside.sidebar')).not.toBeNull();
});

it('keeps management out of citizen tools and supports password dialog and logout', async () => {
  session.role = 'citizen'; await render();
  expect(button('Quản lý thủ tục')).toBeNull();
  await click(document.querySelector('[aria-label="Công cụ"]'));
  await click(button('Quản lý tài khoản'));
  expect(document.querySelector('.account-info')?.textContent).toContain('An');
  expect(document.querySelector('.account-info')?.textContent).toContain('uat');
  expect(document.querySelector('.account-info')?.textContent).toContain('Người dân');
  expect(document.querySelector('input[name="current_password"]')).toBeNull();
  await click(button('Đổi mật khẩu'));
  expect(document.querySelector('dialog[open] input[name="current_password"]')).not.toBeNull();
  await click(document.querySelector('[aria-label="Đóng cửa sổ"]'));
  await click(document.querySelector('[aria-label="Công cụ"]'));
  await click(button('Đăng xuất'));
  expect(session.logout).toHaveBeenCalledOnce();
});
