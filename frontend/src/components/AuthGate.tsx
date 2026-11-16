import { useEffect, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { api, ApiError, setCsrfToken } from '../services/api';
import type { AuthResponse, User } from '../types';

export default function AuthGate({ children }: { children: (user: User, logout: () => Promise<void>) => ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [register, setRegister] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    api<AuthResponse>('/auth/me').then(result => { if (active) { setCsrfToken(result.csrf_token); setUser(result.user); } }).catch(err => { if (active && (!(err instanceof ApiError) || err.status !== 401)) setError('Không kết nối được backend. Hãy kiểm tra server và tải lại trang.'); }).finally(() => { if (active) setLoading(false); });
    const expired = () => { setCsrfToken(null); setUser(null); setError('Phiên đăng nhập đã kết thúc. Vui lòng đăng nhập lại.'); };
    window.addEventListener('auth-expired', expired);
    return () => { active = false; window.removeEventListener('auth-expired', expired); };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const payload: Record<string, string> = { username: String(fields.get('username')), password: String(fields.get('password')) };
    if (register) {
      payload.full_name = String(fields.get('full_name'));
      if (payload.password !== fields.get('confirmation')) { setError('Hai mật khẩu chưa khớp.'); return; }
    }
    setBusy(true); setError('');
    try {
      const result = await api<AuthResponse>(register ? '/auth/register' : '/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      setCsrfToken(result.csrf_token); setUser(result.user);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  async function logout() {
    try { await api('/auth/logout', { method: 'POST' }); }
    catch (err) { if (!(err instanceof ApiError) || err.status !== 401) throw err; }
    setCsrfToken(null); setUser(null); setError(''); setRegister(false);
  }

  if (loading) return <div className="auth-loading" role="status">Đang kiểm tra phiên đăng nhập…</div>;
  if (user) return children(user, logout);
  return <main className="auth-page"><section className="auth-intro"><a className="brand" href="#"><span className="brand-mark">C</span><span>Công dân<span className="brand-subtitle">TRỢ LÝ DỊCH VỤ CÔNG</span></span></a><div className="eyebrow">TRA CỨU CÓ NGUỒN ĐỐI CHIẾU</div><h1>Thông tin rõ ràng.<br />Đúng vai trò của bạn.</h1><p>Tìm hiểu thủ tục, chuẩn bị hồ sơ và đối chiếu tài liệu nguồn trong cùng một không gian.</p><div className="auth-role"><span>◌</span><div><strong>Người dân</strong><p>Tra cứu thủ tục, hỏi chatbot và xem lịch sử hội thoại của riêng mình.</p></div></div><div className="auth-role"><span>▤</span><div><strong>Nhân sự hành chính công</strong><p>Quản lý tài liệu Drive, cập nhật thủ tục, các bước thực hiện và hồ sơ có nguồn.</p></div></div></section>
    <section className="auth-form-wrap"><form onSubmit={submit} className="auth-form panel" key={register ? 'register' : 'login'}><div className="eyebrow">{register ? 'TÀI KHOẢN NGƯỜI DÂN' : 'CHÀO MỪNG BẠN'}</div><h2>{register ? 'Tạo tài khoản' : 'Đăng nhập'}</h2><p className="muted small">{register ? 'Đăng ký dành cho người dân. Tài khoản nhân sự được cấp riêng.' : 'Quyền sử dụng được xác định theo tài khoản đã được cấp.'}</p>
      {error && <div role="alert" className="alert error">{error}</div>}<fieldset disabled={busy}>
        {register && <label>Họ tên<input name="full_name" required maxLength={200} autoComplete="name" /></label>}
        <label>Tên đăng nhập<input name="username" required minLength={3} maxLength={64} pattern="[A-Za-z0-9_.-]+" autoComplete="username" placeholder="Tên đăng nhập của bạn" /></label>
        <label>Mật khẩu<input name="password" type="password" required minLength={register ? 10 : 1} maxLength={128} autoComplete={register ? 'new-password' : 'current-password'} /></label>
        {register && <label>Nhập lại mật khẩu<input name="confirmation" type="password" required minLength={10} maxLength={128} autoComplete="new-password" /></label>}
        <button className="primary wide" type="submit">{busy ? 'Đang xử lý…' : register ? 'Đăng ký tài khoản người dân' : 'Đăng nhập'}</button>
        <button className="auth-switch wide" type="button" onClick={() => { setRegister(value => !value); setError(''); }}>{register ? 'Đã có tài khoản? Đăng nhập' : 'Chưa có tài khoản? Đăng ký người dân'}</button>
      </fieldset><p className="small muted auth-footnote">Lịch sử hội thoại được tách riêng cho từng tài khoản.</p></form></section>
  </main>;
}
