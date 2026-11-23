// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import Procedures from './Procedures';
import { api } from '../services/api';
import type { Detail } from '../types/procedures';

vi.mock('../services/api', () => ({ api: vi.fn() }));

const detail: Detail = {
  id: 'procedure-a', code: 'ALPHA', name: 'Thủ tục ALPHA', aliases: [], jurisdiction: null,
  status: 'active', documents: [], steps: [], requirements: [], submission_methods: [],
};
let host: HTMLDivElement;
let root: ReturnType<typeof createRoot>;

function button(text: string) {
  const element = Array.from(document.querySelectorAll('button')).find(item => item.textContent?.trim() === text);
  if (!element) throw new Error('Missing button: ' + text);
  return element;
}
async function click(element: HTMLElement) { await act(async () => { element.click(); }); }
async function render() { await act(async () => { root.render(<Procedures procedures={[detail]} refresh={vi.fn().mockResolvedValue(undefined)} />); }); }

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  // jsdom does not implement native modal focus behavior; production uses the browser.
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  vi.mocked(api).mockReset();
  vi.mocked(api).mockImplementation(async path => {
    if (path === '/procedures/next-code') return { code: 'ALPHA-002' } as never;
    if (path === '/procedure-drafts?limit=100') return { drafts: [] } as never;
    if (path === '/procedures/procedure-a') return { procedure: detail } as never;
    if (path === '/procedures/procedure-a/documents') return { documents: [] } as never;
    throw new Error('Unexpected API request: ' + path);
  });
  host = document.createElement('div'); document.body.append(host); root = createRoot(host);
});
afterEach(async () => {
  await act(async () => { root.unmount(); }); host.remove(); vi.restoreAllMocks();
});

describe('procedure manager navigation and on-demand forms', () => {
  it('defaults to lines and switches to cards without opening detail', async () => {
    await render();
    expect(document.querySelector('.procedure-lines')).not.toBeNull();
    await click(document.querySelector('[aria-label="Dạng thẻ"]') as HTMLElement);
    expect(document.querySelector('.procedure-lines')).toBeNull();
    expect(document.querySelector('[aria-label="Dạng thẻ"]')?.getAttribute('aria-pressed')).toBe('true');
    expect(document.querySelector('.procedure-overview')).toBeNull();
    await click(document.querySelector('[aria-label="Dạng dòng"]') as HTMLElement);
    expect(document.querySelector('.procedure-lines')).not.toBeNull();
  });
  it('starts with folder list, without a CRUD form or embedding dashboard', async () => {
    await render();
    expect(document.querySelector('.procedure-folder')).not.toBeNull();
    expect(document.querySelector('form')).toBeNull();
    expect(document.querySelector('dialog')).toBeNull();
    expect(document.body.textContent).not.toContain('Embedding và tìm kiếm');
  });

  it('opens creation only through the create button and closes it without creating records', async () => {
    await render();
    await click(button('＋ Tạo thủ tục mới'));
    const code = document.querySelector('input[name="code"]') as HTMLInputElement;
    expect(code.value).toBe('ALPHA-002');
    expect(code.readOnly).toBe(false);
    expect(document.querySelector('dialog[open] input[name="file"]')?.hasAttribute('required')).toBe(true);
    expect(document.querySelector('dialog[open] input[name="name"]')).not.toBeNull();
    await click(document.querySelector('[aria-label="Đóng cửa sổ"]') as HTMLElement);
    expect(document.querySelector('dialog')).toBeNull();
    expect(document.querySelector('form')).toBeNull();
    expect(vi.mocked(api).mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false);
  });

  it('shows read-only detail before opening an edit form and returns to the folder list', async () => {
    await render();
    await click(document.querySelector('.procedure-folder') as HTMLElement);
    expect(document.querySelector('.procedure-overview')).not.toBeNull();
    expect(document.querySelector('input[name="name"]')).toBeNull();
    await click(button('Chỉnh sửa'));
    expect((document.querySelector('dialog input[name="name"]') as HTMLInputElement).value).toBe(detail.name);
    await click(document.querySelector('[aria-label="Đóng cửa sổ"]') as HTMLElement);
    expect(document.querySelector('input[name="name"]')).toBeNull();
    await click(button('Danh sách thủ tục'));
    expect(document.querySelector('.procedure-folder')).not.toBeNull();
  });

  it('keeps upload fields hidden until the add-document button is pressed', async () => {
    await render(); await click(document.querySelector('.procedure-folder') as HTMLElement);
    await click(button('Tài liệu (0)'));
    expect(document.querySelector('input[type="file"]')).toBeNull();
    await click(button('＋ Thêm tài liệu'));
    expect(document.querySelector('dialog[open] input[type="file"]')).not.toBeNull();
    await click(button('Hủy'));
    expect(document.querySelector('input[type="file"]')).toBeNull();
  });

  it('opens delete confirmation without making a DELETE request until confirmation', async () => {
    await render(); await click(document.querySelector('.procedure-folder') as HTMLElement);
    await click(button('Xóa thủ tục'));
    expect(document.querySelector('dialog[open]')).not.toBeNull();
    expect(vi.mocked(api).mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false);
    await click(button('Hủy'));
    expect(document.querySelector('.procedure-overview')).not.toBeNull();
  });

  it('saves an edit and returns to read-only detail', async () => {
    await render(); await click(document.querySelector('.procedure-folder') as HTMLElement); await click(button('Chỉnh sửa'));
    const updated = { ...detail, name: 'Tên thủ tục đã sửa' };
    vi.mocked(api).mockImplementation(async (path, init) => {
      if (path === '/procedures/procedure-a' && init?.method === 'PUT') return { procedure: updated } as never;
      if (path === '/procedure-drafts?limit=100') return { drafts: [] } as never;
      if (path === '/procedures/procedure-a/documents') return { documents: [] } as never;
      throw new Error('Unexpected API: ' + path);
    });
    (document.querySelector('dialog input[name="name"]') as HTMLInputElement).value = updated.name;
    await click(button('Lưu chỉnh sửa thủ tục'));
    expect(document.querySelector('dialog')).toBeNull();
    expect(document.querySelector('.procedure-detail-header h1')?.textContent).toBe(updated.name);
    expect(document.querySelector('input[name="name"]')).toBeNull();
  });

  it('keeps edit dialog and input values when saving fails', async () => {
    await render(); await click(document.querySelector('.procedure-folder') as HTMLElement); await click(button('Chỉnh sửa'));
    vi.mocked(api).mockRejectedValue(new Error('Không lưu được dữ liệu'));
    (document.querySelector('dialog input[name="name"]') as HTMLInputElement).value = 'Giữ nội dung đang sửa';
    await click(button('Lưu chỉnh sửa thủ tục'));
    expect(document.querySelector('dialog[open]')).not.toBeNull();
    expect(document.querySelector('dialog [role="alert"]')?.textContent).toContain('Không lưu được dữ liệu');
    expect((document.querySelector('dialog input[name="name"]') as HTMLInputElement).value).toBe('Giữ nội dung đang sửa');
  });

  it('deletes only after confirmation and returns to the list', async () => {
    await render(); await click(document.querySelector('.procedure-folder') as HTMLElement); await click(button('Xóa thủ tục'));
    const confirm = document.querySelector('dialog .destructive') as HTMLButtonElement;
    await click(confirm);
    expect(vi.mocked(api).mock.calls.filter(([, init]) => init?.method === 'DELETE')).toHaveLength(1);
    expect(document.querySelector('dialog')).toBeNull();
    expect(document.querySelector('.procedure-folder-grid')).not.toBeNull();
  });
});
