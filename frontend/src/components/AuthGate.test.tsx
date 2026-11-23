// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import AuthGate from './AuthGate';
import { api } from '../services/api';

vi.mock('../services/api', async () => {
  const actual = await vi.importActual('../services/api');
  return { ...actual, api: vi.fn(), setCsrfToken: vi.fn() };
});
let host: HTMLDivElement;
let root: ReturnType<typeof createRoot>;
const user = { id: 'a', username: 'uat', full_name: 'An', role: 'citizen' };
beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  vi.mocked(api).mockReset();
  host = document.createElement('div'); document.body.append(host); root = createRoot(host);
});
afterEach(async () => { await act(async () => root.unmount()); host.remove(); });
async function render() { await act(async () => root.render(<AuthGate>{() => <div data-testid="workspace">Chat</div>}</AuthGate>)); }

it('shows login landing despite a saved session; enters chat only on continue', async () => {
  vi.mocked(api).mockResolvedValue({ user, csrf_token: 'test' });
  await render();
  expect(document.querySelector('.auth-landing')).not.toBeNull();
  expect(document.querySelector('[data-testid="workspace"]')).toBeNull();
  expect(document.body.textContent).toContain('Chào mừng trở lại');
  expect(document.querySelector('input[type="password"]')).toBeNull();
  await act(async () => document.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })));
  expect(document.querySelector('[data-testid="workspace"]')).not.toBeNull();
  expect(api).toHaveBeenCalledTimes(1);
});

it('switches accounts by clearing the saved session before showing password inputs', async () => {
  vi.mocked(api).mockResolvedValue({ user, csrf_token: 'test' });
  await render();
  const switchButton = Array.from(document.querySelectorAll('button')).find(button => button.textContent === 'Đăng nhập tài khoản khác')!;
  await act(async () => switchButton.click());
  expect(api).toHaveBeenCalledWith('/auth/logout', { method: 'POST' });
  expect(document.querySelector('input[type="password"]')).not.toBeNull();
  expect(document.querySelector('[data-testid="workspace"]')).toBeNull();
});
