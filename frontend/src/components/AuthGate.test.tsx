// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import AuthGate from './AuthGate';
import { api, ApiError } from '../services/api';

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
  window.history.replaceState(null, '', '/chat/12');
  host = document.createElement('div'); document.body.append(host); root = createRoot(host);
});
afterEach(async () => { await act(async () => root.unmount()); host.remove(); });
async function render() { await act(async () => root.render(<AuthGate>{() => <div data-testid="workspace">Chat</div>}</AuthGate>)); }

it('restores a valid session directly at the requested chat URL', async () => {
  vi.mocked(api).mockResolvedValue({ user, csrf_token: 'test' });
  await render();
  expect(document.querySelector('.auth-landing')).toBeNull();
  expect(document.querySelector('[data-testid="workspace"]')).not.toBeNull();
  expect(window.location.pathname).toBe('/chat/12');
  expect(api).toHaveBeenCalledTimes(1);
});

it('redirects anonymous deep links to login and returns there after login', async () => {
  vi.mocked(api).mockRejectedValueOnce(new ApiError('Login required', 401));
  await render();
  expect(window.location.pathname).toBe('/login');
  expect(new URLSearchParams(window.location.search).get('next')).toBe('/chat/12');
  vi.mocked(api).mockResolvedValueOnce({ user, csrf_token: 'test' });
  await act(async () => document.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })));
  expect(document.querySelector('[data-testid="workspace"]')).not.toBeNull();
  expect(window.location.pathname).toBe('/chat/12');
});

it('prevents citizens from restoring staff pages', async () => {
  window.history.replaceState(null, '', '/procedures');
  vi.mocked(api).mockResolvedValue({ user, csrf_token: 'test' });
  await render();
  expect(window.location.pathname).toBe('/chat');
});
