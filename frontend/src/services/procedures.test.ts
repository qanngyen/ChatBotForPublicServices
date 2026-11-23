import { describe, expect, it } from 'vitest';
import { procedurePayload } from './procedures';

function form() {
  const fields = new FormData();
  fields.set('code', ' TEST ');
  fields.set('name', 'Thủ tục');
  fields.set('status', 'active');
  fields.set('aliases', 'Tên 1, Tên 2\nTên 3');
  return fields;
}

describe('procedure form serialization', () => {
  it('keeps existing scope when the user did not edit it', () => {
    const links = [{ document_id: 'doc', chunk_ids: ['chunk-1', 'chunk-2'] }];
    const payload = procedurePayload(form(), links, {}, [], []);
    expect(payload.documents).toEqual(links);
    expect(payload.aliases).toEqual(['Tên 1', 'Tên 2', 'Tên 3']);
    expect(payload.code).toBe('TEST');
    expect(payload.details_source_document_id).toBeNull();
  });

  it('distinguishes an untouched scope from a deliberately cleared scope', () => {
    const links = [{ document_id: 'doc', chunk_ids: ['old'] }];
    expect(procedurePayload(form(), links, { doc: '' }, [], []).documents)
      .toEqual([{ document_id: 'doc', chunk_ids: null }]);
    expect(procedurePayload(form(), links, { doc: ' new-1, new-2 ' }, [], []).documents)
      .toEqual([{ document_id: 'doc', chunk_ids: ['new-1', 'new-2'] }]);
  });

  it('preserves unknown requirement status while assigning current display order', () => {
    const requirement = { name: 'Giấy tờ', is_required: null, display_order: 9, source_document_id: 'doc' };
    const payload = procedurePayload(form(), [], {}, [], [requirement]);
    expect(payload.requirements).toEqual([{ ...requirement, display_order: 0 }]);
    expect(requirement.display_order).toBe(9);
  });
});
