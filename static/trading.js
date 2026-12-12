// RUTE trading UI: trade checks, paper account, positions, history, settings.
// Loaded by index.html. Uses the same look as the rest of the dashboard.

(function () {
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const money = (v) => (v === null || v === undefined || isNaN(v)) ? '--' : `${v < 0 ? '-' : ''}$${Math.abs(Number(v)).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const rTxt = (r) => (r === null || r === undefined || isNaN(r)) ? '--' : `${r >= 0 ? '+' : ''}${Number(r).toFixed(2)}R`;
  const cls = (v) => (v || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400';
  window.RUTE = window.RUTE || {};
  RUTE.esc = esc;

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      method: opts.method || 'GET',
      headers: opts.body ? { 'Content-Type': 'application/json' } : {},
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) {
      const detail = data && data.detail;
      const err = new Error((detail && (detail.message || detail)) || `Request failed (${res.status})`);
      err.status = res.status;
      err.detail = detail;
      throw err;
    }
    return data;
  }
  RUTE.api = api;

  // ---------------- Trade modal ----------------
  let pending = null;

  function ensureModal() {
    if (document.getElementById('tradeModal')) return;
    // Native modal dialog: focus moves in, the page behind is inert, Esc / back gesture / click outside close it.
    const dlg = document.createElement('dialog');
    dlg.id = 'tradeModal';
    dlg.setAttribute('closedby', 'any');
    dlg.setAttribute('aria-labelledby', 'tmTitle');
    dlg.className = 'glass-panel rounded-3xl p-5 max-w-lg w-[calc(100%-2rem)] border border-brand-cyan/30 max-h-[90vh] overflow-y-auto text-slate-200 bg-[#0a0f1d] backdrop:bg-black/80';
    dlg.style.overscrollBehavior = 'contain';
    dlg.innerHTML = `
        <div class="flex items-center justify-between mb-3">
          <h3 id="tmTitle" class="text-lg font-black text-white">Trade check</h3>
          <button type="button" onclick="RUTE.closeTradeModal()" aria-label="Close" class="text-slate-400 hover:text-white text-xl">&times;</button>
        </div>
        <div id="tmBody" class="space-y-2 text-xs" aria-live="polite"></div>
        <div id="tmFooter" class="mt-4 space-y-2"></div>`;
    dlg.addEventListener('close', () => { pending = null; });
    // Light dismiss where the closedby attribute is not supported yet.
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      dlg.addEventListener('click', (e) => {
        const r = dlg.getBoundingClientRect();
        const inside = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
        if (!inside) dlg.close();
      });
    }
    document.body.appendChild(dlg);
  }

  RUTE.closeTradeModal = () => { document.getElementById('tradeModal')?.close(); pending = null; };

  function levelBadge(level) {
    const map = {
      PASS: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
      WARN: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
      BLOCK: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
    };
    return `<span class="px-2 py-0.5 rounded border text-[10px] font-black ${map[level] || ''}">${esc(level)}</span>`;
  }

  function renderCheck(result) {
    const s = result.setup || {};
    const sizing = result.sizing || {};
    const body = document.getElementById('tmBody');
    document.getElementById('tmTitle').textContent = `${s.name || s.symbol} ${s.action || ''}`;
    body.innerHTML = `
      <div class="grid grid-cols-4 gap-2 text-center mono mb-2">
        <div class="bg-slate-950/80 p-2 rounded-xl"><span class="text-[9px] text-slate-500 block">LIVE</span><span class="text-white font-bold">${esc(Number(result.live_price).toPrecision(6))}</span></div>
        <div class="bg-slate-950/80 p-2 rounded-xl"><span class="text-[9px] text-slate-500 block">ENTRY</span><span class="text-white font-bold">${esc(Number(s.entry).toPrecision(6))}</span></div>
        <div class="bg-rose-950/30 p-2 rounded-xl"><span class="text-[9px] text-rose-400 block">STOP</span><span class="text-rose-300 font-bold">${esc(Number(s.sl).toPrecision(6))}</span></div>
        <div class="bg-emerald-950/30 p-2 rounded-xl"><span class="text-[9px] text-emerald-400 block">TARGET</span><span class="text-emerald-300 font-bold">${esc(Number(s.tp1).toPrecision(6))}</span></div>
      </div>
      <div id="tmChart" role="img" class="h-56 w-full rounded-xl overflow-hidden bg-slate-950/60 mb-2"></div>
      ${result.summary ? `<div class="text-[11px] mono mb-1"><span class="text-emerald-400">${result.summary.pass} passed</span> &bull; <span class="text-amber-400">${result.summary.warn} warnings</span> &bull; <span class="text-rose-400">${result.summary.block} blocking</span></div>` : ''}
      ${sizing.qty ? `<div class="text-slate-300 mono text-[11px] mb-2">Size: ${esc(sizing.qty)} units &bull; value ${money(sizing.notional)} &bull; risk ${money(sizing.risk_amount)}</div>` : ''}
      ${[...(result.checks || [])].sort((a, b) => ({ BLOCK: 0, WARN: 1, PASS: 2 }[a.level] - { BLOCK: 0, WARN: 1, PASS: 2 }[b.level])).map(c => `
        <div class="flex items-start space-x-2 bg-slate-950/60 border border-white/5 rounded-xl p-2.5">
          ${levelBadge(c.level)}
          <div><div class="text-white font-bold">${esc(c.title)}</div><div class="text-slate-400">${esc(c.message)}</div></div>
        </div>`).join('')}
      <p class="text-[10px] text-slate-500 pt-1">Paper trading only. Not financial advice.</p>`;
    if (RUTE.insights && s.symbol) RUTE.insights.drawChart(document.getElementById('tmChart'), s.symbol, s.interval || '1h', s);

    const footer = document.getElementById('tmFooter');
    if (!result.can_trade) {
      footer.innerHTML = `<div class="text-rose-400 font-bold text-xs text-center">Blocked: fix the red items or pick another setup.</div>`;
    } else if (result.needs_ack) {
      footer.innerHTML = `
        <label class="flex items-center space-x-2 text-amber-300 text-xs"><input type="checkbox" id="tmAck" class="accent-amber-400"> <span>I have read the warnings and still want this trade.</span></label>
        <button onclick="RUTE.confirmTrade()" class="w-full py-2.5 rounded-2xl bg-gradient-to-r from-amber-500 to-brand-emerald text-[#050811] text-xs font-black">Place paper trade</button>`;
    } else {
      footer.innerHTML = `<button onclick="RUTE.confirmTrade()" class="w-full py-2.5 rounded-2xl bg-gradient-to-r from-brand-cyan to-brand-emerald text-[#050811] text-xs font-black">Place paper trade</button>`;
    }
  }

  RUTE.openTrade = async (symbol, strategyId, action) => {
    ensureModal();
    pending = { symbol, strategy_id: strategyId, action };
    document.getElementById('tmTitle').textContent = 'Checking trade...';
    document.getElementById('tmBody').innerHTML = '<div class="text-slate-400">Running checks against the live price...</div>';
    document.getElementById('tmFooter').innerHTML = '';
    const dlg = document.getElementById('tradeModal');
    if (!dlg.open) dlg.showModal();
    try {
      renderCheck(await api('/api/trade/check', { method: 'POST', body: pending }));
    } catch (e) {
      document.getElementById('tmBody').innerHTML = `<div class="text-rose-400">${esc(e.message)}</div>`;
    }
  };

  RUTE.confirmTrade = async () => {
    if (!pending) return;
    const ack = document.getElementById('tmAck');
    if (ack && !ack.checked) { showToast('Tick the box to confirm you read the warnings'); return; }
    const req = { ...pending, acknowledge_warnings: !!ack };
    try {
      const res = await api('/api/trade/open', { method: 'POST', body: req });
      RUTE.closeTradeModal();
      showToast(`Paper trade opened: ${res.position.symbol} ${res.position.action}`);
      RUTE.loadPaper();
    } catch (e) {
      if (e.detail && e.detail.checks) renderCheck({ ...e.detail, setup: (pending && e.detail.setup) || {} });
      showToast(e.message);
    }
  };

  // ---------------- Paper tab ----------------
  RUTE.closePosition = async (id) => {
    if (!confirm('Close this trade at the current price?')) return;
    try { await api(`/api/paper/positions/${id}/close`, { method: 'POST' }); showToast('Trade closed'); RUTE.loadPaper(); }
    catch (e) { showToast(e.message); }
  };

  RUTE.resetPaper = async () => {
    if (!confirm('Reset the paper account to $10,000? All paper trades and history will be deleted.')) return;
    try { await api('/api/paper/reset', { method: 'POST' }); RUTE.loadPaper(); showToast('Paper account reset'); }
    catch (e) { showToast(e.message); }
  };

  RUTE.loadPaper = async () => {
    const box = document.getElementById('paperContent');
    if (!box) return;
    try {
      const [acct, hist] = await Promise.all([api('/api/paper/account'), api('/api/paper/history?limit=50')]);
      const kpi = (label, val, c = 'text-white') => `<div class="glass-panel rounded-2xl p-4"><span class="text-[10px] text-slate-400 uppercase tracking-wider">${label}</span><div class="text-xl font-black mono ${c}">${val}</div></div>`;
      const open = acct.open_positions || [];
      const trades = hist.trades || [];
      box.innerHTML = `
        <div class="grid grid-cols-2 md:grid-cols-5 gap-3">
          ${kpi('Balance', money(acct.balance))}
          ${kpi('Equity', money(acct.equity), cls(acct.equity - acct.balance))}
          ${kpi('Today', money(acct.today_pnl), cls(acct.today_pnl))}
          ${kpi('Closed trades', acct.closed_trades)}
          ${kpi('Avg result', rTxt(acct.avg_r), cls(acct.avg_r))}
        </div>
        <div class="glass-panel rounded-3xl p-4">
          <div class="flex items-center justify-between mb-2"><h3 class="text-sm font-black text-white">Open trades (${open.length})</h3>
            <button onclick="RUTE.resetPaper()" class="text-[10px] text-slate-500 hover:text-rose-400">Reset paper account</button></div>
          ${open.length ? `<div class="overflow-x-auto"><table class="w-full text-xs mono"><thead class="text-slate-500 text-[10px] uppercase"><tr>
            <th class="text-left p-2">Market</th><th class="p-2">Side</th><th class="text-right p-2">Entry</th><th class="text-right p-2">Stop</th><th class="text-right p-2">Target</th><th class="text-right p-2">Now</th><th class="text-right p-2">P&amp;L</th><th class="p-2"></th></tr></thead><tbody>
            ${open.map(p => `<tr class="border-t border-white/5">
              <td class="p-2 text-white font-bold">${esc(p.name || p.symbol)}<div class="text-[10px] text-slate-500">${esc(p.strategy || '')} &bull; ${esc(p.broker)}</div></td>
              <td class="p-2 text-center ${p.action === 'BUY' ? 'text-emerald-400' : 'text-rose-400'}">${esc(p.action)}</td>
              <td class="p-2 text-right">${esc(Number(p.entry_price).toPrecision(6))}</td>
              <td class="p-2 text-right text-rose-300">${esc(Number(p.sl).toPrecision(6))}</td>
              <td class="p-2 text-right text-emerald-300">${esc(Number(p.tp).toPrecision(6))}</td>
              <td class="p-2 text-right">${p.last_price ? esc(Number(p.last_price).toPrecision(6)) : '--'}</td>
              <td class="p-2 text-right ${cls(p.unrealized_pnl)}">${money(p.unrealized_pnl)} <span class="text-slate-500">${rTxt(p.unrealized_r)}</span></td>
              <td class="p-2 text-right"><button onclick="RUTE.closePosition(${Number(p.id)})" class="px-2 py-1 rounded-lg bg-slate-800 hover:bg-rose-900/60 text-[10px]">Close</button></td>
            </tr>`).join('')}</tbody></table></div>` : '<div class="text-slate-500 text-xs">No open trades. Use "Take trade" on any setup.</div>'}
        </div>
        <div class="glass-panel rounded-3xl p-4">
          <h3 class="text-sm font-black text-white mb-2">History</h3>
          ${trades.length ? `<div class="overflow-x-auto"><table class="w-full text-xs mono"><thead class="text-slate-500 text-[10px] uppercase"><tr>
            <th class="text-left p-2">Market</th><th class="p-2">Side</th><th class="text-right p-2">Entry</th><th class="text-right p-2">Exit</th><th class="p-2">Reason</th><th class="text-right p-2">P&amp;L</th><th class="text-right p-2">R</th></tr></thead><tbody>
            ${trades.map(t => `<tr class="border-t border-white/5">
              <td class="p-2 text-white">${esc(t.name || t.symbol)}<div class="text-[10px] text-slate-500">${new Date(t.closed_at * 1000).toLocaleString()}</div></td>
              <td class="p-2 text-center">${esc(t.action)}</td>
              <td class="p-2 text-right">${esc(Number(t.entry_price).toPrecision(6))}</td>
              <td class="p-2 text-right">${esc(Number(t.exit_price).toPrecision(6))}</td>
              <td class="p-2 text-center text-slate-400">${esc(t.exit_reason)}</td>
              <td class="p-2 text-right ${cls(t.pnl)}">${money(t.pnl)}</td>
              <td class="p-2 text-right ${cls(t.r_result)}">${rTxt(t.r_result)}</td></tr>`).join('')}
            </tbody></table></div>` : '<div class="text-slate-500 text-xs">No closed trades yet.</div>'}
        </div>`;
    } catch (e) {
      box.innerHTML = `<div class="text-rose-400 text-xs">${esc(e.message)}</div>`;
    }
  };

  // ---------------- Settings ----------------
  const SETTING_FIELDS = [
    ['risk_pct', 'Risk per trade (% of balance)', 'number', '0.05', '5', '0.05'],
    ['daily_loss_limit_pct', 'Daily loss limit (%)', 'number', '0.5', '20', '0.5'],
    ['max_open_positions', 'Max open trades', 'number', '1', '50', '1'],
    ['max_same_currency', 'Warn when this many trades share one bet', 'number', '1', '20', '1'],
    ['max_entry_drift_r', 'Block if price ran this many R from entry', 'number', '0.1', '2', '0.1'],
    ['breakeven_at_r', 'Move stop to entry at (R, 0 = off)', 'number', '0', '5', '0.1'],
    ['trailing_enabled', 'Trailing stop', 'checkbox'],
    ['trailing_start_r', 'Trailing starts at (R)', 'number', '0.5', '10', '0.1'],
    ['trailing_distance_r', 'Trailing distance (R)', 'number', '0.2', '5', '0.1'],
    ['loss_streak_limit', 'Pause after this many losses in a row (0 = off)', 'number', '0', '20', '1'],
    ['loss_streak_pause_hours', 'Pause length (hours)', 'number', '1', '168', '1'],
    ['symbol_cooldown_hours', 'Wait after a loss on a market (hours, 0 = off)', 'number', '0', '72', '0.5'],
    ['max_drawdown_pct', 'Stop at this % below the best balance (0 = off)', 'number', '0', '90', '1'],
    ['kill_switch', 'Kill switch (block all new trades)', 'checkbox'],
    ['auto_mode', 'Auto mode (takes clean, proven setups for you)', 'checkbox'],
    ['auto_min_score', 'Auto: minimum score', 'number', '-100', '1000', '1'],
    ['auto_max_trades_per_day', 'Auto: max trades per day', 'number', '0', '50', '1'],
    ['auto_require_brain', 'Auto: only when the brain says TAKE', 'checkbox'],
    ['telegram_chat_id', 'Telegram chat id (for alerts)', 'text'],
    ['brief_hour_utc', 'Daily Telegram brief at hour (UTC; Lagos = UTC+1; -1 = off)', 'number', '-1', '23', '1'],
  ];
  const MARKETS = ['crypto', 'forex', 'stock', 'index', 'commodity'];

  RUTE.loadSettings = async () => {
    const box = document.getElementById('settingsContent');
    if (!box) return;
    try {
      const s = await api('/api/settings');
      box.innerHTML = `
        <div class="grid md:grid-cols-2 gap-3 text-xs">
          ${SETTING_FIELDS.map(([k, label, type, min, max, step]) => type === 'checkbox'
            ? `<label class="flex items-center justify-between bg-slate-950/60 rounded-xl p-2.5 border border-white/5"><span class="text-slate-300">${esc(label)}</span><input type="checkbox" data-setting="${k}" ${s[k] ? 'checked' : ''} class="accent-cyan-400 w-4 h-4"></label>`
            : type === 'text'
            ? `<label class="flex items-center justify-between bg-slate-950/60 rounded-xl p-2.5 border border-white/5"><span class="text-slate-300">${esc(label)}</span><input type="text" inputmode="numeric" spellcheck="false" autocomplete="off" data-setting="${k}" data-kind="text" value="${esc(s[k])}" class="w-32 bg-slate-900 border border-white/10 rounded-lg px-2 py-1 text-white mono text-right"></label>`
            : `<label class="flex items-center justify-between bg-slate-950/60 rounded-xl p-2.5 border border-white/5"><span class="text-slate-300">${esc(label)}</span><input type="number" data-setting="${k}" value="${esc(s[k])}" min="${min}" max="${max}" step="${step}" class="w-20 bg-slate-900 border border-white/10 rounded-lg px-2 py-1 text-white mono text-right"></label>`).join('')}
        </div>
        <div class="mt-3 text-xs text-slate-400">Markets you trade:
          ${MARKETS.map(m => `<label class="inline-flex items-center ml-3"><input type="checkbox" data-market="${m}" ${(s.allowed_markets || []).includes(m) ? 'checked' : ''} class="accent-cyan-400 mr-1">${m}</label>`).join('')}
        </div>
        <button onclick="RUTE.saveSettings()" class="mt-3 px-4 py-2 rounded-xl bg-brand-cyan/20 text-brand-cyan border border-brand-cyan/30 text-xs font-bold">Save settings</button>`;
    } catch (e) { box.innerHTML = `<div class="text-rose-400 text-xs">${esc(e.message)}</div>`; }
  };

  RUTE.saveSettings = async () => {
    const changes = {};
    document.querySelectorAll('[data-setting]').forEach(el => {
      changes[el.dataset.setting] = el.type === 'checkbox' ? el.checked : (el.dataset.kind === 'text' ? el.value.trim() : Number(el.value));
    });
    changes.allowed_markets = [...document.querySelectorAll('[data-market]')].filter(el => el.checked).map(el => el.dataset.market);
    try { await api('/api/settings', { method: 'POST', body: { changes } }); showToast('Settings saved'); }
    catch (e) { showToast(e.message); }
  };

  const _loadPaper = RUTE.loadPaper;
  RUTE.loadPaper = async () => {
    await _loadPaper();
    const box = document.getElementById('paperContent');
    if (box && !document.getElementById('settingsCard')) {
      const card = document.createElement('div');
      card.id = 'settingsCard';
      card.className = 'glass-panel rounded-3xl p-4';
      card.innerHTML = '<h3 class="text-sm font-black text-white mb-2">Risk settings (used by the trade checker)</h3><div id="settingsContent" class="text-xs text-slate-400">Loading...</div>';
      box.parentElement.appendChild(card);
      RUTE.loadSettings();
    }
  };

  // ---------------- Account & users ----------------
  RUTE.changePassword = async () => {
    const cur = document.getElementById('pwCurrent').value;
    const nw = document.getElementById('pwNew').value;
    try { await api('/api/auth/password', { method: 'POST', body: { current_password: cur, new_password: nw } }); showToast('Password changed'); document.getElementById('pwCurrent').value = ''; document.getElementById('pwNew').value = ''; }
    catch (e) { showToast(e.message); }
  };

  RUTE.loadUsers = async () => {
    const box = document.getElementById('usersContent');
    if (!box) return;
    try {
      const d = await api('/api/auth/users');
      box.innerHTML = `
        <table class="w-full text-xs mono mb-3"><tbody>
          ${d.users.map(u => `<tr class="border-t border-white/5"><td class="p-2 text-white">${esc(u.username)}${u.is_admin ? ' <span class="text-brand-cyan">(admin)</span>' : ''}</td>
            <td class="p-2 ${u.is_active ? 'text-emerald-400' : 'text-slate-500'}">${u.is_active ? 'active' : 'switched off'}</td>
            <td class="p-2 text-right">${u.id === (window.RUTE_USER || {}).id ? '' : `<button onclick="RUTE.setActive(${Number(u.id)}, ${u.is_active ? 'false' : 'true'})" class="px-2 py-1 rounded-lg bg-slate-800 text-[10px]">${u.is_active ? 'Switch off' : 'Switch on'}</button>`}</td></tr>`).join('')}
        </tbody></table>
        <div class="flex flex-wrap gap-2 items-center">
          <input id="nuName" placeholder="username" class="bg-slate-900 border border-white/10 rounded-lg px-2 py-1.5 text-white text-xs w-32">
          <input id="nuPass" type="password" placeholder="password (10+ chars)" autocomplete="new-password" class="bg-slate-900 border border-white/10 rounded-lg px-2 py-1.5 text-white text-xs w-44">
          <button onclick="RUTE.createUser()" class="px-3 py-1.5 rounded-lg bg-brand-cyan/20 text-brand-cyan border border-brand-cyan/30 text-xs font-bold">Add user</button>
        </div>
        <label class="flex items-center mt-3 text-xs text-slate-300"><input type="checkbox" ${d.allow_signup ? 'checked' : ''} onchange="RUTE.setSignup(this.checked)" class="accent-cyan-400 mr-2">Let people create their own accounts on the login page</label>`;
    } catch (e) { box.innerHTML = `<div class="text-rose-400 text-xs">${esc(e.message)}</div>`; }
  };
  RUTE.createUser = async () => {
    try { await api('/api/auth/users', { method: 'POST', body: { username: document.getElementById('nuName').value.trim(), password: document.getElementById('nuPass').value } }); showToast('User added'); RUTE.loadUsers(); }
    catch (e) { showToast(e.message); }
  };
  RUTE.setActive = async (id, active) => {
    try { await api(`/api/auth/users/${id}/active`, { method: 'POST', body: { is_active: active } }); RUTE.loadUsers(); }
    catch (e) { showToast(e.message); }
  };
  RUTE.setSignup = async (on) => {
    try { await api('/api/auth/signup-setting', { method: 'POST', body: { allow_signup: on } }); showToast(on ? 'Sign-up open' : 'Sign-up closed'); }
    catch (e) { showToast(e.message); }
  };

  const _loadPaper2 = RUTE.loadPaper;
  RUTE.loadPaper = async () => {
    await _loadPaper2();
    const box = document.getElementById('paperContent');
    if (box && !document.getElementById('accountCard')) {
      const card = document.createElement('div');
      card.id = 'accountCard';
      card.className = 'glass-panel rounded-3xl p-4';
      card.innerHTML = `<h3 class="text-sm font-black text-white mb-2">Account</h3>
        <div class="flex flex-wrap gap-2 items-center text-xs">
          <input id="pwCurrent" type="password" placeholder="current password" autocomplete="current-password" class="bg-slate-900 border border-white/10 rounded-lg px-2 py-1.5 text-white w-40">
          <input id="pwNew" type="password" placeholder="new password (10+ chars)" autocomplete="new-password" class="bg-slate-900 border border-white/10 rounded-lg px-2 py-1.5 text-white w-48">
          <button onclick="RUTE.changePassword()" class="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-200 font-bold">Change password</button>
        </div>
        ${(window.RUTE_USER || {}).is_admin ? '<h3 class="text-sm font-black text-white mt-4 mb-2">Users (admin)</h3><div id="usersContent" class="text-xs text-slate-400">Loading...</div>' : ''}`;
      box.parentElement.appendChild(card);
      if ((window.RUTE_USER || {}).is_admin) RUTE.loadUsers();
    }
  };

  // ---------------- Brokers, kill switch, Telegram ----------------
  const FIELD_LABELS = { key_id: 'API key ID', secret: 'Secret key', api_key: 'API key', login: 'Account number', password: 'Password', server: 'Server' };

  RUTE.loadBrokers = async () => {
    const box = document.getElementById('brokersContent');
    if (!box) return;
    try {
      const [d, s] = await Promise.all([api('/api/brokers'), api('/api/settings')]);
      box.innerHTML = `
        <div class="space-y-2">
          ${d.brokers.map(b => `
            <div class="bg-slate-950/60 rounded-xl p-3 border ${s.default_broker === b.name ? 'border-brand-cyan/50' : 'border-white/5'}">
              <div class="flex items-center justify-between flex-wrap gap-2">
                <label class="flex items-center gap-2 text-white font-bold"><input type="radio" name="defBroker" value="${esc(b.name)}" ${s.default_broker === b.name ? 'checked' : ''} ${b.key_fields.length && !b.has_keys ? 'disabled' : ''} onchange="RUTE.setBroker(this.value)" class="accent-cyan-400">${esc(b.label)}</label>
                <span class="text-[10px] text-slate-500">${esc(b.markets.join(', '))}</span>
              </div>
              ${b.key_fields.length ? (b.has_keys
                ? `<div class="mt-2 flex items-center gap-2 text-[11px]"><span class="text-emerald-400">Keys saved (${esc(b.hint || '')})</span>
                     <button type="button" onclick="RUTE.testBroker('${esc(b.name)}')" class="px-2 py-1 rounded-lg bg-slate-800">Test</button>
                     <button type="button" onclick="RUTE.removeKeys('${esc(b.name)}')" class="px-2 py-1 rounded-lg bg-slate-800 hover:bg-rose-900/60">Remove</button></div>`
                : `<form class="mt-2 flex flex-wrap gap-2 items-center" onsubmit="event.preventDefault(); RUTE.saveKeys('${esc(b.name)}', this)">
                     ${b.key_fields.map(f => `<input name="${esc(f)}" ${f === 'secret' || f === 'password' ? 'type="password"' : ''} autocomplete="off" spellcheck="false" placeholder="${esc(FIELD_LABELS[f] || f)}" required class="bg-slate-900 border border-white/10 rounded-lg px-2 py-1.5 text-white text-[11px] w-40">`).join('')}
                     <button class="px-3 py-1.5 rounded-lg bg-brand-cyan/20 text-brand-cyan border border-brand-cyan/30 text-[11px] font-bold">Save keys</button>
                     ${b.signup ? `<a href="${esc(b.signup)}" target="_blank" rel="noopener noreferrer" class="text-[10px] text-slate-400 underline">get free practice keys</a>` : ''}
                   </form>`) : '<div class="text-[11px] text-slate-500 mt-1">No keys needed. $10,000 of play money.</div>'}
            </div>`).join('')}
        </div>
        <p class="text-[10px] text-slate-500 mt-2">RUTE only connects to practice accounts (paper, testnet, demo). Keys are stored encrypted on this laptop and never sent back to the browser.</p>
        <div class="mt-4 flex flex-wrap gap-2">
          <button type="button" onclick="RUTE.killAll()" class="px-3 py-2 rounded-xl bg-rose-600/20 text-rose-300 border border-rose-500/40 text-xs font-black">Kill switch: stop and close everything</button>
          ${s.kill_switch ? '<button type="button" onclick="RUTE.unkill()" class="px-3 py-2 rounded-xl bg-slate-800 text-xs font-bold">Turn kill switch off</button>' : ''}
          <button type="button" onclick="RUTE.testAlert()" class="px-3 py-2 rounded-xl bg-slate-800 text-xs font-bold">Send test Telegram alert</button>
        </div>
        ${(window.RUTE_USER || {}).is_admin ? `<form class="mt-3 flex flex-wrap gap-2 items-center" onsubmit="event.preventDefault(); RUTE.saveTelegram(this)">
          <input name="token" type="password" autocomplete="off" spellcheck="false" placeholder="Telegram bot token from @BotFather" class="bg-slate-900 border border-white/10 rounded-lg px-2 py-1.5 text-white text-[11px] w-64">
          <button class="px-3 py-1.5 rounded-lg bg-slate-800 text-[11px] font-bold">Save bot token (admin)</button></form>` : ''}`;
    } catch (e) { box.innerHTML = `<div class="text-rose-400 text-xs">${esc(e.message)}</div>`; }
  };

  RUTE.saveKeys = async (name, form) => {
    const keys = Object.fromEntries(new FormData(form).entries());
    try { await api(`/api/brokers/${encodeURIComponent(name)}/keys`, { method: 'POST', body: { keys } }); form.reset(); showToast('Keys saved (encrypted)'); RUTE.loadBrokers(); }
    catch (e) { showToast(e.message); }
  };
  RUTE.removeKeys = async (name) => {
    if (!confirm('Remove the saved keys for this broker?')) return;
    try { await api(`/api/brokers/${encodeURIComponent(name)}/keys`, { method: 'DELETE' }); await api('/api/settings', { method: 'POST', body: { changes: { default_broker: 'paper' } } }); RUTE.loadBrokers(); }
    catch (e) { showToast(e.message); }
  };
  RUTE.testBroker = async (name) => {
    try { const r = await api(`/api/brokers/${encodeURIComponent(name)}/test`, { method: 'POST' }); showToast('Connected: ' + Object.entries(r.account || {}).map(([k, v]) => `${k} ${v}`).join(', ')); }
    catch (e) { showToast(e.message); }
  };
  RUTE.setBroker = async (name) => {
    try { await api('/api/settings', { method: 'POST', body: { changes: { default_broker: name } } }); showToast('New trades go to: ' + name.replace(/_/g, ' ')); RUTE.loadBrokers(); }
    catch (e) { showToast(e.message); }
  };
  RUTE.killAll = async () => {
    if (!confirm('Kill switch: block all new trades, switch off auto mode and close every open trade now?')) return;
    try { const r = await api('/api/killswitch', { method: 'POST', body: { on: true, close_all: true } }); showToast(`Kill switch on. Closed ${r.closed} trade(s).` + (r.failed.length ? ` Could not close: ${r.failed.join(', ')}` : '')); _loadPaper(); RUTE.loadBrokers(); RUTE.loadSettings(); }
    catch (e) { showToast(e.message); }
  };
  RUTE.unkill = async () => {
    try { await api('/api/killswitch', { method: 'POST', body: { on: false } }); showToast('Kill switch off'); RUTE.loadBrokers(); RUTE.loadSettings(); }
    catch (e) { showToast(e.message); }
  };
  RUTE.testAlert = async () => {
    try { await api('/api/notify/test', { method: 'POST' }); showToast('Test alert sent'); }
    catch (e) { showToast(e.message); }
  };
  RUTE.saveTelegram = async (form) => {
    try { const r = await api('/api/admin/telegram', { method: 'POST', body: { token: form.token.value.trim() } }); form.reset(); showToast(r.configured ? 'Bot token saved (encrypted)' : 'Bot token removed'); }
    catch (e) { showToast(e.message); }
  };

  // ---------------- Brain status ----------------
  RUTE.loadBrain = async () => {
    const box = document.getElementById('brainContent');
    if (!box) return;
    try {
      const b = await api('/api/brain');
      const label = { active: 'ON', not_enough_data: 'Learning (not enough data yet)', no_better_than_baseline: 'OFF (did not beat taking every setup)', not_trained: 'Not trained yet' }[b.status] || b.status;
      box.innerHTML = `
        <div class="text-white font-bold">${esc(label)}</div>
        <div class="text-slate-400 mt-1">${esc(b.message || 'Trains daily from the trade journal. Needs 300 closed setups.')}</div>
        ${b.samples !== undefined ? `<div class="mono text-[11px] text-slate-500 mt-1">${esc(b.samples)} / ${esc(b.min_samples)} closed setups</div>` : ''}
        ${b.baseline_avg_r !== undefined ? `<div class="mono text-[11px] mt-1">Unseen data: brain ${rTxt(b.brain_avg_r)} vs take-everything ${rTxt(b.baseline_avg_r)}</div>` : ''}
        ${(window.RUTE_USER || {}).is_admin ? '<button type="button" onclick="RUTE.trainBrain()" class="mt-2 px-3 py-1.5 rounded-lg bg-slate-800 text-[11px] font-bold">Retrain now (admin)</button>' : ''}`;
    } catch (e) { box.innerHTML = `<div class="text-rose-400 text-xs">${esc(e.message)}</div>`; }
  };
  RUTE.trainBrain = async () => {
    try { const r = await api('/api/admin/brain/train', { method: 'POST' }); showToast(r.message || r.status); RUTE.loadBrain(); }
    catch (e) { showToast(e.message); }
  };

  const _loadPaper3 = RUTE.loadPaper;
  RUTE.loadPaper = async () => {
    await _loadPaper3();
    const box = document.getElementById('paperContent');
    if (box && !document.getElementById('brokersCard')) {
      const card = document.createElement('div');
      card.id = 'brokersCard';
      card.className = 'glass-panel rounded-3xl p-4';
      card.innerHTML = '<h3 class="text-sm font-black text-white mb-2">Where trades go &amp; safety</h3><div id="brokersContent" class="text-xs text-slate-400">Loading...</div>';
      box.after(card);
      RUTE.loadBrokers();
      const bcard = document.createElement('div');
      bcard.id = 'brainCard';
      bcard.className = 'glass-panel rounded-3xl p-4 text-xs';
      bcard.innerHTML = '<h3 class="text-sm font-black text-white mb-2">RUTE brain (advice only)</h3><div id="brainContent" class="text-slate-400">Loading...</div>';
      card.after(bcard);
      RUTE.loadBrain();
    }
  };

  setInterval(() => { if (window.currentTab === 'paper') _loadPaper(); }, 15000);
})();
