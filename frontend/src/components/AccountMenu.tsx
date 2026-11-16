import { useState } from 'react';
import type { FormEvent } from 'react';
import { api, setCsrfToken } from '../services/api';
import type { AuthResponse, User } from '../types';

export default function AccountMenu({ user, logout, disabled }: { user: User; logout: () => Promise<void>; disabled: boolean }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  async function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = event.currentTarget; const fields = new FormData(form);
    if (fields.get('new_password') !== fields.get('confirmation')) { setError('Hai mật khẩu mới chưa khớp.'); return; }
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await api<AuthResponse>('/auth/password', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ current_password: fields.get('current_password'), new_password: fields.get('new_password') }) });
      setCsrfToken(result.csrf_token); setNotice('Đã đổi mật khẩu. Các phiên đăng nhập cũ đã kết thúc.'); form.reset();
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  return <div className="account-menu"><span title={user.full_name}>{user.full_name} · {user.role === 'staff' ? 'Nhân sự hành chính công' : 'Người dân'}</span><button disabled={disabled || busy} onClick={() => { setOpen(true); setError(''); setNotice(''); }}>Đổi mật khẩu</button><button disabled={disabled || busy} onClick={async () => { setBusy(true); try { await logout(); } catch (err) { setError((err as Error).message); setOpen(true); } finally { setBusy(false); } }}>Đăng xuất</button>
    {open && <div className="modal-backdrop"><form className="modal panel password-form" role="dialog" aria-modal="true" aria-label="Đổi mật khẩu" onSubmit={change}><button type="button" className="modal-close" disabled={busy} onClick={() => setOpen(false)}>Đóng ✕</button><h2>Đổi mật khẩu</h2>{error && <div className="alert error" role="alert">{error}</div>}{notice && <div className="alert success" role="status">{notice}</div>}<fieldset disabled={busy}><label>Mật khẩu hiện tại<input name="current_password" type="password" required autoComplete="current-password" maxLength={128} /></label><label>Mật khẩu mới (tối thiểu 10 ký tự)<input name="new_password" type="password" required minLength={10} maxLength={128} autoComplete="new-password" /></label><label>Nhập lại mật khẩu mới<input name="confirmation" type="password" required minLength={10} maxLength={128} autoComplete="new-password" /></label><button className="primary wide" type="submit">{busy ? 'Đang lưu…' : 'Lưu mật khẩu mới'}</button></fieldset></form></div>}
  </div>;
}
