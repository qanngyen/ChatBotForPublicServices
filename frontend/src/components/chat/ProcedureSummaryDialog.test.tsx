// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { api } from '../../services/api';
import ProcedureSummaryDialog from './ProcedureSummaryDialog';

vi.mock('../../services/api', () => ({ api: vi.fn() }));
it('renders actions, time milestones and costs in separate sections with source links', async () => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  const procedure = { id: 'p', name: 'ALPHA', code: 'A', aliases: [], jurisdiction: null, status: 'active' };
  vi.mocked(api).mockResolvedValue({ summary: {
    procedure, as_of: '2026-11-23', explanation: { text: 'Giải thích', citation: 1 },
    conditions: [], fee: { text: '100 đồng', citation: 1 },
    processing_time: { text: 'Bắt đầu: Nhận đủ hồ sơ\nGiải quyết: 5 ngày', citation: 1 },
    steps: [{ number: 1, name: 'Nộp hồ sơ', description: 'Tại cơ quan', processing_time: '5 ngày', citation: 1 }],
    sources: [{ chunk_id: 'c', document_id: 'd', title: 'Nguồn', citation: 1, source_url: '/api/documents/d/file' }],
  } });
  const host = document.createElement('div'); document.body.append(host); const root = createRoot(host);
  try {
    await act(async () => root.render(<ProcedureSummaryDialog procedures={[procedure]} initialId="p" onClose={vi.fn()} />));
    expect(document.querySelectorAll('.procedure-summary-content section h3').length).toBe(6);
    expect(document.querySelector('table tbody')?.textContent).toContain('Nộp hồ sơ');
    expect(document.querySelector('table a')?.getAttribute('href')).toBe('/api/documents/d/file');
    expect(document.querySelector('table')?.textContent).not.toContain('5 ngày');
    const timing = [...document.querySelectorAll('section')].find(section => section.querySelector('h3')?.textContent?.includes('Thời gian thực hiện'));
    expect(timing?.textContent).toContain('Giải quyết: 5 ngày');
    expect(document.body.textContent).toContain('100 đồng');
    expect(document.body.textContent).toContain('Chưa có dữ liệu nguồn cho mục này.');
    expect(api).toHaveBeenCalledWith('/procedures/p/summary');
  } finally { await act(async () => root.unmount()); host.remove(); }
});
