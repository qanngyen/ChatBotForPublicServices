import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { api, setCsrfToken } from '../services/api';
import type { AuthResponse, User } from '../types';
import { navigate } from '../services/navigation';
import ManagementDialog from './procedures/ManagementDialog';

export default function AccountMenu({ user, logout, disabled, onChat }: { user: User; logout: () => Promise<void>; disabled: boolean; onChat: () => void }) {
  const [open, setOpen] = useState(false);
  const [changingPassword, setChangingPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const menu = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (event: PointerEvent | KeyboardEvent) => {
      if (event instanceof KeyboardEvent ? event.key === 'Escape' : !menu.current?.contains(event.target as Node)) {
        menu.current?.querySelector('details')?.removeAttribute('open');
      }
    };
    document.addEventListener('pointerdown', close);
    document.addEventListener('keydown', close);
    return () => { document.removeEventListener('pointerdown', close); document.removeEventListener('keydown', close); };
  }, []);
  async function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = event.currentTarget; const fields = new FormData(form);
    if (fields.get('new_password') !== fields.get('confirmation')) { setError('Hai mật khẩu mới chưa khớp.'); return; }
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await api<AuthResponse>('/auth/password', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ current_password: fields.get('current_password'), new_password: fields.get('new_password') }) });
      setCsrfToken(result.csrf_token); setNotice('Đã đổi mật khẩu. Các phiên đăng nhập cũ đã kết thúc.'); form.reset(); setChangingPassword(false);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  return <div className="account-menu" ref={menu}><details className="tools-menu"><summary aria-label="Công cụ" title="Công cụ"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="m9 3-1 3-3 1 1 3-2 2 2 2-1 3 3 1 1 3h6l1-3 3-1-1-3 2-2-2-2 1-3-3-1-1-3Z"/><circle cx="12" cy="12" r="3"/></svg></summary><div className="tools-popover"><span>{user.full_name}</span><button disabled={disabled || busy} onClick={event => { event.currentTarget.closest('details')?.removeAttribute('open'); onChat(); }}>Chat</button>{user.role === 'staff' && <button disabled={disabled || busy} onClick={event => {
      event.currentTarget.closest('details')?.removeAttribute('open');
      navigate('/documents');
    }}>Quản lý cơ sở tri thức</button>}<button disabled={disabled || busy} onClick={event => { event.currentTarget.closest('details')?.removeAttribute('open'); setOpen(true); setChangingPassword(false); setError(''); setNotice(''); }}>Quản lý tài khoản</button><button disabled={disabled || busy} onClick={async () => { setBusy(true); try { await logout(); } catch (err) { setError((err as Error).message); setOpen(true); } finally { setBusy(false); } }}>Đăng xuất</button></div></details>
    {open && <ManagementDialog title="Quản lý tài khoản" busy={busy} onClose={() => setOpen(false)}>
      <dl className="account-info"><div><dt>Họ và tên</dt><dd>{user.full_name}</dd></div><div><dt>Tên đăng nhập</dt><dd>{user.username}</dd></div><div><dt>Vai trò</dt><dd>{user.role === 'staff' ? 'Nhân sự hành chính công' : 'Người dân'}</dd></div></dl>
      {error && <div className="alert error" role="alert">{error}</div>}
      {notice && <div className="alert success" role="status">{notice}</div>}
      {!changingPassword ? <button onClick={() => { setChangingPassword(true); setError(''); setNotice(''); }}>Đổi mật khẩu</button> : <form className="password-form account-password-form" onSubmit={change}><h3>Đổi mật khẩu</h3><fieldset disabled={busy}><label>Mật khẩu hiện tại<input name="current_password" type="password" required autoComplete="current-password" maxLength={128} /></label><label>Mật khẩu mới (tối thiểu 10 ký tự)<input name="new_password" type="password" required minLength={10} maxLength={128} autoComplete="new-password" /></label><label>Nhập lại mật khẩu mới<input name="confirmation" type="password" required minLength={10} maxLength={128} autoComplete="new-password" /></label><div className="management-dialog-actions"><button type="button" onClick={() => { setChangingPassword(false); setError(''); }}>Hủy</button><button className="primary" type="submit">{busy ? 'Đang lưu…' : 'Lưu mật khẩu mới'}</button></div></fieldset></form>}
    </ManagementDialog>}
  </div>;
}
