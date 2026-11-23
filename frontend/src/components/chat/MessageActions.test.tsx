// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import MessageActions from './MessageActions';

it('copies the answer and toggles Vietnamese speech playback', async () => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  const writeText = vi.fn().mockResolvedValue(undefined);
  const speak = vi.fn(); const cancel = vi.fn();
  const originalClipboard = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } });
  vi.stubGlobal('speechSynthesis', { speak, cancel, getVoices: () => [] });
  vi.stubGlobal('SpeechSynthesisUtterance', class { text: string; lang = ''; constructor(text: string) { this.text = text; } });
  const host = document.createElement('div'); document.body.append(host); const root = createRoot(host);
  try {
    await act(async () => root.render(<MessageActions content="Câu trả lời có nguồn" />));
    await act(async () => (document.querySelector('[aria-label="Sao chép câu trả lời"]') as HTMLElement).click());
    expect(writeText).toHaveBeenCalledWith('Câu trả lời có nguồn');
    expect(document.querySelector('[aria-label="Đã sao chép"]')).not.toBeNull();
    await act(async () => (document.querySelector('[aria-label="Đọc câu trả lời"]') as HTMLElement).click());
    expect(speak.mock.calls[0][0].lang).toBe('vi-VN');
    expect(speak.mock.calls[0][0].text).toBe('Câu trả lời có nguồn');
    await act(async () => (document.querySelector('[aria-label="Dừng đọc"]') as HTMLElement).click());
    expect(document.querySelector('[aria-label="Đọc câu trả lời"]')).not.toBeNull();
    expect(cancel).toHaveBeenCalledTimes(2);
  } finally {
    await act(async () => root.unmount()); host.remove(); vi.unstubAllGlobals();
    if (originalClipboard) Object.defineProperty(navigator, 'clipboard', originalClipboard);
    else Reflect.deleteProperty(navigator, 'clipboard');
  }
});
