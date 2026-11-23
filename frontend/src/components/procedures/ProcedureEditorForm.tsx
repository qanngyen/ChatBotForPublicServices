import type { FormEvent } from 'react';
import type { DocumentRecord } from '../../types';
import type { useProcedureEditor } from '../../hooks/useProcedureEditor';
import ProcedureContentEditor from './ProcedureContentEditor';
import DocumentMetadataFields from './DocumentMetadataFields';

interface Props {
  editor: ReturnType<typeof useProcedureEditor>;
  documents: DocumentRecord[];
  suggestedCode?: string;
  onSubmit: (event: FormEvent<HTMLFormElement>) => Promise<void>;
}

export default function ProcedureEditorForm({ editor, documents, suggestedCode = '', onSubmit }: Props) {
  const { editing, links, setLinks, scopeInputs, setScopeInputs, steps, setSteps,
    requirements, setRequirements, busy, formKey, review } = editor;
  return (
      <form className={`procedure-form${!editing ? ' procedure-create-form' : ''}`} onSubmit={onSubmit} key={formKey}>
        <fieldset disabled={busy}>
          <div className="form-row"><label>Mã thủ tục<input name="code" required maxLength={100} defaultValue={editing?.code ?? suggestedCode} />{!editing && <span className="small muted">Mã tự động, có thể chỉnh sửa.</span>}</label>{editing && <label>Trạng thái<select name="status" defaultValue={editing.status}><option value="active">Đang bật</option><option value="archived">Chưa công bố / lưu trữ</option></select></label>}</div>
          <label className="form-full">Tên thủ tục<input name="name" required maxLength={500} defaultValue={editing?.name} /></label>
          <label>Tên gọi khác để nhận diện<textarea name="aliases" rows={2} defaultValue={editing?.aliases.join('\n')} placeholder="Mỗi dòng một tên người dân thường dùng" /></label>
          <label>Địa bàn áp dụng<input name="jurisdiction" maxLength={200} defaultValue={editing?.jurisdiction || ''} placeholder="Để trống nếu toàn quốc/chưa khai báo" /></label>
          <label className="form-full">Mô tả<textarea name="description" rows={2} maxLength={5000} defaultValue={editing?.description || ''} /></label>
          {!editing && <><label className="form-full">Tài liệu của thủ tục (bắt buộc)<input name="file" type="file" required accept=".pdf,.docx,.txt,.md" /><span className="small muted">Tối đa 16 MB. PDF có văn bản, DOCX, TXT/MD UTF-8. Thủ tục mới chưa công bố cho đến khi được duyệt.</span></label><DocumentMetadataFields /></>}

          {editing && <ProcedureContentEditor editing={editing} review={review} documents={documents}
            links={links} setLinks={setLinks} scopeInputs={scopeInputs} setScopeInputs={setScopeInputs}
            steps={steps} setSteps={setSteps} requirements={requirements} setRequirements={setRequirements} />}
          {review && <button className="wide" type="submit" name="action" value="draft">Lưu chỉnh sửa bản nháp, chưa duyệt</button>}
          <button className="primary wide" type="submit" name="action" value="approve">{busy ? 'Đang xử lý, xem tiến độ trong terminal…' : review ? '✓ Duyệt và công bố nội dung thủ tục' : editing ? 'Lưu chỉnh sửa thủ tục' : 'Tạo thủ tục, upload và bóc tách trên Colab'}</button>
        </fieldset>
      </form>
  );
}
