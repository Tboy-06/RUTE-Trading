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

  // Who is signed in: the dashboard shows the name in its sidebar and hides admin-only parts for others.
  document.addEventListener('DOMContentLoaded', async () => {
    if (location.pathname.endsWith('/login.html')) return;
    const st = await window.RUTE_AUTH.me();
    if (!st || !st.user) return;
    window.RUTE_USER = st.user;
    document.dispatchEvent(new CustomEvent('rute:user', { detail: st.user }));
  });
})();
