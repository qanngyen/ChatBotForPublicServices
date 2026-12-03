// @vitest-environment jsdom
import { act } from 'react';
import type { ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import App from './App';
import { api, sendChat } from './services/api';
import type { User } from './types';

const session = vi.hoisted(() => ({ role: 'staff' as 'staff' | 'citizen', logout: vi.fn() }));
vi.mock('./components/AuthGate', () => ({ default: ({ children }: { children: (user: User, logout: () => Promise<void>) => ReactNode }) => children({ id: 'a', username: 'uat', full_name: 'An', role: session.role }, session.logout) }));
vi.mock('./services/api', () => ({ api: vi.fn(), sendChat: vi.fn(), setCsrfToken: vi.fn() }));
let host: HTMLDivElement;
let root: ReturnType<typeof createRoot>;
beforeEach(() => {
  window.history.replaceState(null, '', '/chat');
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  session.role = 'staff'; session.logout.mockReset();
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  vi.mocked(api).mockImplementation(async path => {
    if (path.startsWith('/procedures?')) return { procedures: [], total: 0 } as never;
    if (path.startsWith('/manage/procedures?')) return { procedures: [], total: 0 } as never;
    if (path.startsWith('/manage/documents?')) return { documents: [], total: 0 } as never;
    if (path.startsWith('/conversations?')) return { conversations: [] } as never;
    if (path === '/documents?limit=100') return { documents: [] } as never;
    throw new Error(path);
  });
  host = document.createElement('div'); document.body.append(host); root = createRoot(host);
});
afterEach(async () => { await act(async () => root.unmount()); host.remove(); vi.restoreAllMocks(); });
async function render() { await act(async () => root.render(<App />)); }
async function click(element: Element | null) { expect(element).not.toBeNull(); await act(async () => (element as HTMLElement).click()); }
function button(text: string) { return Array.from(document.querySelectorAll('button')).find(item => item.textContent === text) || null; }

it('shows fields after a candidate is chosen and submits the selected fields in one confirmation', async () => {
  const original = vi.mocked(api).getMockImplementation()!;
  window.history.replaceState(null, '', '/chat/12');
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path === '/conversations/12') return { messages: [{
      id: 2, role: 'assistant', content: 'Bạn muốn tra cứu thủ tục nào?', sources: [], status: 'completed',
      answer_data: { pending_intent: {
        procedure_id: null, procedure_name: null, fields: ['fee'], details: '', as_of: null, jurisdiction: null,
        candidates: [{ id: 'a', name: 'Thủ tục A', case: 'Đăng ký mới' },
          { id: 'b', name: 'Thủ tục B', case: 'Cấp lại giấy tờ' }],
      } },
    }] } as never;
    return original(path, options);
  });
  vi.mocked(sendChat).mockClear();
  await render();
  expect(host.textContent).toContain('Cấp lại giấy tờ');
  expect(host.querySelector('input[type="checkbox"]')).toBeNull();
  await click(button('Thủ tục BCấp lại giấy tờ'));
  expect(host.querySelector('input[type="checkbox"]:checked')).not.toBeNull();
  await click(host.querySelectorAll('input[type="checkbox"]')[4]);
  expect(sendChat).not.toHaveBeenCalled();
  await click(button('Xác nhận và tra cứu'));
  expect(sendChat).toHaveBeenCalledWith(expect.objectContaining({
    conversation_id: 12, proposal_id: 2, procedure_id: 'b', intent_action: 'confirm',
    fields: ['fee', 'required_documents'],
  }), expect.any(Function), expect.any(AbortSignal));
});

it('renders Markdown headings and lists in assistant answers', async () => {
  const original = vi.mocked(api).getMockImplementation()!;
  window.history.replaceState(null, '', '/chat/12');
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path === '/conversations/12') return { messages: [
      { id: 1, role: 'user', content: '**Nội dung người dùng**', sources: [], status: 'completed' },
      { id: 2, role: 'assistant', content: '### **Hồ sơ cần chuẩn bị**\n\n- Đơn đề nghị\n- Giấy tờ liên quan', sources: [], status: 'completed' },
    ] } as never;
    return original(path, options);
  });
  await render();
  expect(document.querySelector('.assistant-markdown h3 strong')?.textContent).toBe('Hồ sơ cần chuẩn bị');
  expect(document.querySelectorAll('.assistant-markdown ul li')).toHaveLength(2);
  expect(document.querySelector('.message.user .message-content')?.textContent).toBe('**Nội dung người dùng**');
});

it('opens sources on demand and highlights the cited passage from an inline number', async () => {
  const original = vi.mocked(api).getMockImplementation()!;
  const source = {
    chunk_id: 'chunk-1', document_id: 'doc-1', title: 'Văn bản nguồn', citation: 1,
    content: 'Đoạn liên quan.', source_url: '/api/documents/doc-1/file#page=3', page_number: 3,
  };
  const other = { ...source, chunk_id: 'chunk-2', citation: 2, page_number: 4, content: 'Đoạn khác.' };
  window.history.replaceState(null, '', '/chat/12');
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path === '/conversations/12') return { messages: [
      { id: 2, role: 'assistant', content: 'Xem căn cứ [số 1] [1, 2] [2]. Số chưa có nguồn [9].',
        sources: [source, other], status: 'completed' },
    ] } as never;
    if (path === '/sources/chunk-1/preview') return {
      before: 'Đoạn trước. ', highlight: source.content, after: ' Đoạn sau.',
    } as never;
    return original(path, options);
  });
  await render();
  expect(document.querySelector('dialog')).toBeNull();
  expect(Array.from(document.querySelectorAll('.inline-citation'), item => item.textContent)).toEqual(['1', '2']);
  await click(document.querySelector('[aria-label="Mở nguồn 1"]'));
  expect(document.querySelector('dialog mark')?.textContent).toBe(source.content);
  expect(document.querySelector('dialog .source-preview-text')?.textContent).toContain('Đoạn trước.');
  expect(document.querySelector('dialog .reference-list')).toBeNull();
  await click(document.querySelector('[aria-label="Đóng cửa sổ"]'));
  await click(button('Tài liệu tham khảo (2)'));
  expect(document.querySelectorAll('dialog .reference-list li')).toHaveLength(2);
  expect(document.querySelector('dialog mark')).toBeNull();
  await click(document.querySelector('dialog .reference-list button'));
  expect(document.querySelector('dialog mark')?.textContent).toBe(source.content);
});

it('opens the procedure catalog for staff', async () => {
  window.history.replaceState(null, '', '/procedures');
  await render();
  expect(document.querySelector('.manage-page h1')?.textContent).toBe('Quản lý thủ tục');
});

it('opens the saved draft immediately when a running field is skipped', async () => {
  const original = vi.mocked(api).getMockImplementation()!;
  const path = '/manage/procedures/p-1';
  const values = { fee: '100.000 đồng' };
  let pendingSignal: AbortSignal | null | undefined;
  vi.mocked(api).mockImplementation(async (url, options) => {
    if (url === path) return {
      procedure: { id: 'p-1', name: 'Thủ tục mẫu' }, knowledge: { procedure: 3, shared: 1 },
      draft: { id: 'd-1', completed: 6, total: 7, values },
    } as never;
    if (url === path + '/draft') {
      const body = JSON.parse(String(options?.body));
      expect(body.completed).toBe(6);
      if (body.skip) return {
        draft: { id: 'd-1', completed: 7, total: 7, values, field_warnings: { process_description: 'skipped' } },
      } as never;
      pendingSignal = options?.signal;
      return new Promise((_, reject) => pendingSignal?.addEventListener('abort', () => reject(new Error('aborted'))));
    }
    return original(url, options);
  });
  window.history.replaceState(null, '', '/procedures/p-1');
  await render();
  await click(button('Tiếp tục tạo thông tin'));
  await click(button('Bỏ qua trường đang xử lý'));
  expect(pendingSignal?.aborted).toBe(true);
  expect(document.querySelector('dialog')?.textContent).toContain('100.000 đồng');
  expect(document.querySelector('dialog')?.textContent).toContain('Đã bỏ qua trường này.');
});

it('builds knowledge then fills the seven draft fields sequentially before approval', async () => {
  const original = vi.mocked(api).getMockImplementation()!;
  const path = '/manage/procedures/p-1';
  const procedure = { id: 'p-1', name: 'Thủ tục mẫu', description: 'Mô tả mẫu' };
  const values = { fee: '100.000 đồng', process_description: 'Bước 1. Nộp hồ sơ' };
  let built = false;
  const requested: number[] = [];
  vi.mocked(api).mockImplementation(async (url, options) => {
    if (url === path) return { procedure, knowledge: built ? { procedure: 3, shared: 1 } : null, draft: null } as never;
    if (url === path + '/knowledge') { built = true; return {} as never; }
    if (url === path + '/draft') {
      const { completed } = JSON.parse(String(options?.body));
      requested.push(completed);
      return { draft: { id: 'd-1', completed: completed + 1, total: 7, values } } as never;
    }
    if (url === path + '/draft/d-1/approve') return { procedure: { ...procedure, ...values } } as never;
    return original(url, options);
  });
  window.history.replaceState(null, '', '/procedures/p-1');
  await render();
  expect((button('Tạo thông tin thủ tục') as HTMLButtonElement).disabled).toBe(true);
  await click(button('Tạo cơ sở tri thức'));
  expect(requested).toEqual([]);
  await click(button('Tạo thông tin thủ tục'));
  expect(requested).toEqual([0, 1, 2, 3, 4, 5, 6]);
  expect(document.querySelector('dialog')?.textContent).toContain('100.000 đồng');
  await click(button('Duyệt và lưu'));
  expect(document.querySelector('dialog')).toBeNull();
  expect(document.querySelector('.manage-values')?.textContent).toContain('Bước 1. Nộp hồ sơ');
});

it('loads an existing conversation from its URL after a reload and follows browser navigation', async () => {
  window.history.replaceState(null, '', '/chat/12');
  const original = vi.mocked(api).getMockImplementation()!;
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path === '/conversations/12') return { messages: [{ id: 1, role: 'user', content: 'Restored question', sources: [], status: 'completed' }] } as never;
    return original(path, options);
  });
  await render();
  expect(document.querySelector('.message-content')?.textContent).toBe('Restored question');
  await act(async () => {
    window.history.pushState(null, '', '/chat');
    window.dispatchEvent(new PopStateEvent('popstate'));
  });
  expect(document.querySelector('.message-content')).toBeNull();
  expect(document.querySelector('.welcome')).not.toBeNull();
});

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
  expect(document.querySelector('.chat-options')).toBeNull();
});

it('opens both management screens through one staff menu entry', async () => {
  await render();
  await click(document.querySelector('[aria-label="Công cụ"]'));
  expect(button('Quản lý tài liệu')).toBeNull();
  expect(button('Quản lý thủ tục')).toBeNull();
  expect(button('Mô hình AI')).toBeNull();
  await click(button('Quản lý cơ sở tri thức'));
  expect(document.querySelector('.manage-page h1')?.textContent).toBe('Quản lý tài liệu');
  await click(button('Quản lý thủ tục'));
  expect(document.querySelector('.manage-page h1')?.textContent).toBe('Quản lý thủ tục');
});

it('keeps management out of citizen tools and supports password dialog and logout', async () => {
  session.role = 'citizen'; await render();
  expect(button('Quản lý cơ sở tri thức')).toBeNull();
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
