import { useEffect, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { api, ApiError, setCsrfToken } from '../services/api';
import type { AuthResponse, User } from '../types';
import ChatbotAbout from './ChatbotAbout';
import { destination, loginPath, navigate, protectedPath, useLocation } from '../services/navigation';

export default function AuthGate({ children }: { children: (user: User, logout: () => Promise<void>) => ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [register, setRegister] = useState(false);
  const [error, setError] = useState('');
  const [aboutOpen, setAboutOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    let active = true;
    api<AuthResponse>('/auth/me').then(result => { if (active) { setCsrfToken(result.csrf_token); setUser(result.user); } }).catch(err => { if (active && (!(err instanceof ApiError) || err.status !== 401)) setError('Không kết nối được backend. Hãy kiểm tra server và tải lại trang.'); }).finally(() => { if (active) setLoading(false); });
    const expired = () => { setCsrfToken(null); setUser(null); navigate(loginPath(), true); setError('Phiên đăng nhập đã kết thúc. Vui lòng đăng nhập lại.'); };
    window.addEventListener('auth-expired', expired);
    return () => { active = false; window.removeEventListener('auth-expired', expired); };
  }, []);

  useEffect(() => {
    if (loading) return;
    if (user) {
      if (!protectedPath(window.location.pathname)) navigate(destination(), true);
      else if (user.role !== 'staff' && /^\/(procedures|documents)/.test(window.location.pathname)) navigate('/chat', true);
    } else if (window.location.pathname !== '/login') navigate(loginPath(), true);
  }, [loading, user, location]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user) { navigate(destination(), true); return; }
    const fields = new FormData(event.currentTarget);
    const payload: Record<string, string> = { username: String(fields.get('username')), password: String(fields.get('password')) };
    if (register) {
      payload.full_name = String(fields.get('full_name'));
      if (payload.password !== fields.get('confirmation')) { setError('Hai mật khẩu chưa khớp.'); return; }
    }
    setBusy(true); setError('');
    try {
      const result = await api<AuthResponse>(register ? '/auth/register' : '/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      setCsrfToken(result.csrf_token); setUser(result.user); navigate(destination(), true);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  async function logout() {
    try { await api('/auth/logout', { method: 'POST' }); }
    catch (err) { if (!(err instanceof ApiError) || err.status !== 401) throw err; }
    setCsrfToken(null); setUser(null); navigate('/login', true); setError(''); setRegister(false);
  }

  if (loading) return <div className="auth-loading" role="status">Đang kiểm tra phiên đăng nhập…</div>;
  if (user) return children(user, logout);
  return <main className="auth-page auth-landing">
    <header className="auth-header"><a className="brand" href="#"><img className="brand-drum" src="/trong-dong.png" alt="Trống đồng" /><span>Tra cứu thông tin dịch vụ công</span></a><button className="chatbot-about-trigger" onClick={() => setAboutOpen(true)}>Thông tin chatbot</button></header>
    {aboutOpen && <ChatbotAbout onClose={() => setAboutOpen(false)} />}
    <div className="auth-login-layout">
      <section className="auth-photo-panel" aria-label="Hình ảnh Việt Nam"><img src="/login-temple.jpg" alt="Khuê Văn Các, Văn Miếu – Quốc Tử Giám" fetchPriority="high" /></section>
      <section className="auth-form-wrap"><div className="auth-welcome"><h1>Đồng hành cùng bạn<br />khi thực hiện thủ tục.</h1></div><form onSubmit={submit} className="auth-form panel" key={register ? 'register' : 'login'}><div className="eyebrow">{register ? 'TÀI KHOẢN NGƯỜI DÂN' : 'CHÀO MỪNG BẠN'}</div><h2>{register ? 'Tạo tài khoản' : 'Đăng nhập'}</h2><p className="muted small">{register ? 'Đăng ký dành cho người dân. Tài khoản nhân sự được cấp riêng.' : 'Đăng nhập để bắt đầu tra cứu thủ tục bạn cần.'}</p>
      {error && <div role="alert" className="alert error">{error}</div>}<fieldset disabled={busy}>
        {register && <label>Họ tên<input name="full_name" required maxLength={200} autoComplete="name" /></label>}
        <label>Tên đăng nhập<input name="username" required minLength={3} maxLength={64} pattern="[A-Za-z0-9_.-]+" autoComplete="username" placeholder="Tên đăng nhập của bạn" /></label>
        <label>Mật khẩu<input name="password" type="password" required minLength={register ? 10 : 1} maxLength={128} autoComplete={register ? 'new-password' : 'current-password'} /></label>
        {register && <label>Nhập lại mật khẩu<input name="confirmation" type="password" required minLength={10} maxLength={128} autoComplete="new-password" /></label>}
        <button className="primary wide" type="submit">{busy ? 'Đang xử lý…' : register ? 'Đăng ký tài khoản người dân' : 'Đăng nhập'}</button>
        <button className="auth-switch wide" type="button" onClick={() => { setRegister(value => !value); setError(''); }}>{register ? 'Đã có tài khoản? Đăng nhập' : 'Chưa có tài khoản? Đăng ký người dân'}</button>
      </fieldset></form></section>
    </div>
  </main>;
}
