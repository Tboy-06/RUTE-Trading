// RUTE: adds the X-RUTE header to this site's own API calls and sends you to the
// login page when your session ends. Loaded first on every page.
(function () {
  const realFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input.url;
    const sameSite = url.startsWith('/') || url.startsWith(location.origin);
    if (sameSite) {
      init = { ...init, credentials: 'same-origin', headers: { ...(init.headers || {}), 'X-RUTE': '1' } };
    }
    const res = await realFetch(input, init);
    if (sameSite && res.status === 401 && !location.pathname.endsWith('/login.html') && !url.includes('/api/auth/')) {
      location.href = '/login.html';
    }
    return res;
  };

  window.RUTE_AUTH = {
    async logout() {
      await fetch('/api/auth/logout', { method: 'POST' });
      location.href = '/login.html';
    },
    async me() {
      const r = await fetch('/api/auth/status');
      return r.ok ? r.json() : null;
    },
  };

  // Small user badge with a logout button, top-right of the dashboard.
  document.addEventListener('DOMContentLoaded', async () => {
    if (location.pathname.endsWith('/login.html')) return;
    const st = await window.RUTE_AUTH.me();
    if (!st || !st.user) return;
    window.RUTE_USER = st.user;
    const el = document.createElement('div');
    el.className = 'fixed top-3 right-3 z-50 flex items-center space-x-2 bg-slate-950/90 border border-white/10 rounded-xl px-3 py-1.5 text-[11px] text-slate-300';
    const name = document.createElement('span');
    name.textContent = st.user.username + (st.user.is_admin ? ' (admin)' : '');
    const out = document.createElement('button');
    out.textContent = 'Log out';
    out.className = 'text-slate-400 hover:text-rose-400 font-bold';
    out.onclick = () => window.RUTE_AUTH.logout();
    el.append(name, out);
    document.body.appendChild(el);
  });
})();
