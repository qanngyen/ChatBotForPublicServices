import { useSyncExternalStore } from 'react';

const event = 'app-navigation';
const snapshot = () => window.location.pathname + window.location.search;
function subscribe(listener: () => void) {
  window.addEventListener('popstate', listener);
  window.addEventListener(event, listener);
  return () => { window.removeEventListener('popstate', listener); window.removeEventListener(event, listener); };
}
export function useLocation() { return useSyncExternalStore(subscribe, snapshot); }
export function navigate(path: string, replace = false) {
  if (path === snapshot()) return;
  window.history[replace ? 'replaceState' : 'pushState'](null, '', path);
  window.dispatchEvent(new Event(event));
}
export function protectedPath(path: string) {
  return /^\/(?:chat(?:\/[1-9]\d*)?|(?:procedures|documents)(?:\/[A-Za-z0-9-]+)?)$/.test(path);
}
export function loginPath() {
  return protectedPath(window.location.pathname) ? '/login?next=' + encodeURIComponent(snapshot()) : '/login';
}
export function destination() {
  const next = new URLSearchParams(window.location.search).get('next') || '';
  return protectedPath(next.split('?')[0]) ? next : '/chat';
}
