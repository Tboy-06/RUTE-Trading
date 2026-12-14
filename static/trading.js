// RUTE trading UI: trade checks, paper account, settings, brokers, brain and account.
// Loaded by index.html after its main script; uses rute.css classes and the icon sprite.

(function () {
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const money = (v) => (v === null || v === undefined || isNaN(v)) ? '--' : `${v < 0 ? '−' : ''}$${Math.abs(Number(v)).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const rTxt = (r) => (r === null || r === undefined || isNaN(r)) ? '--' : `${r > 0 ? '+' : r < 0 ? '−' : ''}${Math.abs(Number(r)).toFixed(2)}R`;
  const cls = (v) => (v || 0) > 0 ? 'up' : (v || 0) < 0 ? 'down' : 't2';
  const px = (v) => (typeof fmtPrice === 'function' ? fmtPrice(v) : (v === null || v === undefined || isNaN(v) ? '--' : Number(v).toPrecision(6)));
  const ic = (name) => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const side = (a) => a === 'BUY' ? '<span class="side buy">Buy</span>' : a === 'SELL' ? '<span class="side sell">Sell</span>' : esc(a);
  const isAdmin = () => !!(window.RUTE_USER || {}).is_admin;
  const fail = (box, e) => { if (box) box.innerHTML = `<p class="note down"><span class="dot"></span>${esc(e.message)}</p>`; };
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

  // =====================================================================
  // Trade check dialog
  // =====================================================================
  let pending = null;

  function ensureModal() {
    if (document.getElementById('tradeModal')) return;
    // Native modal dialog: focus moves in, the page behind is inert, Esc, back gesture or a click outside close it.
    const dlg = document.createElement('dialog');
    dlg.id = 'tradeModal';
    dlg.className = 'sheet';
    dlg.setAttribute('closedby', 'any');
    dlg.setAttribute('aria-labelledby', 'tmTitle');
    dlg.innerHTML = `
      <div class="sheet-head">
        <h2 id="tmTitle">Trade check</h2>
        <button type="button" class="icon-btn" data-close aria-label="Close">${ic('x')}</button>
      </div>
      <div id="tmBody" class="sheet-body" aria-live="polite"></div>
      <div id="tmFooter" class="sheet-foot"></div>`;
    dlg.querySelector('[data-close]').addEventListener('click', () => RUTE.closeTradeModal());
    dlg.addEventListener('close', () => { pending = null; });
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

  const LEVEL = { BLOCK: ['block', 'ban', 'Blocks the trade'], WARN: ['warn', 'alert', 'Warning'], PASS: ['pass', 'check', 'Passed'] };
  const checkItem = (c) => {
    const [k, icon, word] = LEVEL[c.level] || LEVEL.WARN;
    return `<li class="check-item ${k}">${ic(icon)}<div><h3>${esc(c.title)}<span class="sr-only">: ${word}</span></h3><p>${esc(c.message)}</p></div></li>`;
  };

  function renderCheck(result) {
    const s = result.setup || {};
    const sizing = result.sizing || {};
    const body = document.getElementById('tmBody');
    document.getElementById('tmTitle').innerHTML = `${esc(s.name || s.symbol || 'Trade check')} ${s.action ? `<span class="t3">·</span> ${side(s.action)}` : ''}`;
    const checks = result.checks || [];
    const problems = checks.filter(c => c.level !== 'PASS').sort((a, b) => (a.level === 'BLOCK' ? 0 : 1) - (b.level === 'BLOCK' ? 0 : 1));
    const passed = checks.filter(c => c.level === 'PASS');
    const sum = result.summary;
    body.innerHTML = `
      <dl class="kv" style="grid-template-columns: repeat(4, minmax(0, 1fr))">
        <div><dt>Live</dt><dd>${px(result.live_price)}</dd></div>
        <div><dt>Entry</dt><dd>${px(s.entry)}</dd></div>
        <div><dt>Stop</dt><dd>${px(s.sl)}</dd></div>
        <div><dt>Target</dt><dd>${px(s.tp1)}</dd></div>
      </dl>
      ${typeof rRuler === 'function' ? rRuler(s) : ''}
      <div id="tmChart" class="chart-box chart-box-sm" role="img" aria-label="Price chart"></div>
      ${sum ? `<p class="body-s"><span class="${sum.block ? 'down' : 't3'}">${esc(sum.block)} blocking</span> <span class="t3">·</span> <span class="${sum.warn ? 'warn' : 't3'}">${esc(sum.warn)} warning${sum.warn === 1 ? '' : 's'}</span> <span class="t3">·</span> <span class="${sum.pass ? 'up' : 't3'}">${esc(sum.pass)} passed</span></p>` : ''}
      ${sizing.qty ? `<p class="body-s t2 mono">Size ${esc(sizing.qty)} units · value ${money(sizing.notional)} · at risk ${money(sizing.risk_amount)}</p>` : ''}
      ${problems.length ? `<ul class="checks">${problems.map(checkItem).join('')}</ul>` : ''}
      ${passed.length ? `<details class="disclosure"><summary>${passed.length} checks passed</summary><ul class="checks" style="margin-top:8px">${passed.map(checkItem).join('')}</ul></details>` : ''}
      <p class="small t3">Paper trading only. Not financial advice.</p>`;
    if (RUTE.insights && s.symbol) RUTE.insights.drawChart(document.getElementById('tmChart'), s.symbol, s.interval || '1h', s);

    const footer = document.getElementById('tmFooter');
    if (!result.can_trade) {
      footer.innerHTML = `<p class="callout down">Blocked. Fix the items marked in red, or pick another setup.</p>
        <button type="button" class="btn btn-block" data-close>Close</button>`;
      footer.querySelector('[data-close]').addEventListener('click', () => RUTE.closeTradeModal());
    } else if (result.needs_ack) {
      footer.innerHTML = `<label class="check body-s"><input type="checkbox" id="tmAck"><span>I read the warnings and still want this trade</span></label>
        <button type="button" class="btn btn-primary btn-block" id="tmGo">Place paper trade</button>`;
    } else {
      footer.innerHTML = '<button type="button" class="btn btn-primary btn-block" id="tmGo">Place paper trade</button>';
    }
    document.getElementById('tmGo')?.addEventListener('click', () => RUTE.confirmTrade());
  }

  RUTE.openTrade = async (symbol, strategyId, action, interval) => {
    ensureModal();
    pending = { symbol, strategy_id: strategyId, action, interval: interval || null };
    document.getElementById('tmTitle').textContent = 'Checking the trade';
    document.getElementById('tmBody').innerHTML = '<p class="muted-block">Running 24 checks against the live price</p>';
    document.getElementById('tmFooter').innerHTML = '';
    const dlg = document.getElementById('tradeModal');
    if (!dlg.open) dlg.showModal();
    try {
      renderCheck(await api('/api/trade/check', { method: 'POST', body: pending }));
    } catch (e) {
      fail(document.getElementById('tmBody'), e);
    }
  };

  RUTE.confirmTrade = async () => {
    if (!pending) return;
    const ack = document.getElementById('tmAck');
    if (ack && !ack.checked) { showToast('Tick the box to confirm you read the warnings'); ack.focus(); return; }
    const req = { ...pending, acknowledge_warnings: !!ack };
    const go = document.getElementById('tmGo');
    if (go) go.disabled = true;
    try {
      const res = await api('/api/trade/open', { method: 'POST', body: req });
      RUTE.closeTradeModal();
      showToast(`Paper trade opened: ${res.position.symbol} ${res.position.action === 'BUY' ? 'buy' : 'sell'}`);
      if (window.currentTab === 'paper') RUTE.loadPaper();
    } catch (e) {
      if (e.detail && e.detail.checks) renderCheck({ ...e.detail, setup: (pending && e.detail.setup) || {} });
      showToast(e.message);
      if (go) go.disabled = false;
    }
  };

  // =====================================================================
  // Paper trading
  // =====================================================================
  const EXIT = { TAKE_PROFIT: 'Target', STOP_LOSS: 'Stop', BREAKEVEN_STOP: 'Stop at entry', TRAILING_STOP: 'Trailing stop', MANUAL: 'Closed by you', KILL_SWITCH: 'Kill switch' };
  const exitText = (r) => EXIT[r] || (String(r || '').replace(/_/g, ' ').toLowerCase().replace(/^./, (c) => c.toUpperCase()) || '--');

  RUTE.closePosition = async (id) => {
    if (!confirm('Close this trade at the current price?')) return;
    try { await api(`/api/paper/positions/${id}/close`, { method: 'POST' }); showToast('Trade closed'); RUTE.loadPaper(); }
    catch (e) { showToast(e.message); }
  };

  RUTE.resetPaper = async () => {
    if (!confirm('Reset the paper account to $10,000? All paper trades and history are deleted.')) return;
    try { await api('/api/paper/reset', { method: 'POST' }); RUTE.loadPaper(); showToast('Paper account reset'); }
    catch (e) { showToast(e.message); }
  };

  const stat = (label, val, c = '', note = '') => `<div class="stat"><div class="stat-label">${label}</div><div class="stat-value ${c}">${val}</div>${note ? `<div class="stat-note">${note}</div>` : ''}</div>`;

  RUTE.loadPaper = async () => {
    const box = document.getElementById('paperContent');
    const histBox = document.getElementById('paperHistory');
    if (!box) return;
    try {
      const [acct, hist] = await Promise.all([api('/api/paper/account'), api('/api/paper/history?limit=50')]);
      const open = acct.open_positions || [];
      const trades = hist.trades || [];
      box.innerHTML = `
        <div class="stats">
          ${stat('Balance', money(acct.balance))}
          ${stat('Equity', money(acct.equity), '', 'Balance plus open trades')}
          ${stat('Today', money(acct.today_pnl), cls(acct.today_pnl), `${esc(acct.closed_trades ?? 0)} closed trade${acct.closed_trades === 1 ? '' : 's'} in all`)}
        </div>
        <section class="card table-card" aria-labelledby="openTitle">
          <div class="card-head"><h2 id="openTitle">Open trades <span class="t3 mono">${open.length}</span></h2></div>
          ${open.length ? `<div class="table-wrap" tabindex="0" role="region" aria-labelledby="openTitle" style="margin-top:8px"><table class="table stackable">
            <thead><tr><th scope="col">Market</th><th scope="col">Side</th><th scope="col" class="num">Entry</th><th scope="col" class="num">Stop</th><th scope="col" class="num">Target</th><th scope="col" class="num">Now</th><th scope="col" class="num">Result</th><th scope="col" class="act"><span class="sr-only">Actions</span></th></tr></thead><tbody>
            ${open.map(p => `<tr>
              <th scope="row">${esc(p.name || p.symbol)}<span class="sub">${esc(p.strategy || '')}${p.broker ? ` · ${esc(String(p.broker).replace(/_/g, ' '))}` : ''}</span></th>
              <td data-label="Side">${side(p.action)}</td>
              <td class="num" data-label="Entry">${px(p.entry_price)}</td>
              <td class="num" data-label="Stop">${px(p.sl)}</td>
              <td class="num" data-label="Target">${px(p.tp)}</td>
              <td class="num" data-label="Now">${p.last_price ? px(p.last_price) : '--'}</td>
              <td class="num ${cls(p.unrealized_pnl)}" data-label="Result">${money(p.unrealized_pnl)}<span class="sub">${rTxt(p.unrealized_r)}</span></td>
              <td class="act"><button type="button" class="btn btn-sm" onclick="RUTE.closePosition(${Number(p.id)})">Close</button></td>
            </tr>`).join('')}</tbody></table></div>`
            : '<p class="body-s t2" style="padding: 0 20px 20px">No open trades. Press Practice trade on any setup to start one.</p>'}
        </section>`;
      if (histBox) {
        histBox.innerHTML = `<section class="card table-card" aria-labelledby="histTitle">
          <div class="card-head"><h2 id="histTitle">History</h2><span class="small t3">Last 50 closed trades</span></div>
          ${trades.length ? `<div class="table-wrap" tabindex="0" role="region" aria-labelledby="histTitle" style="margin-top:8px"><table class="table stackable">
            <thead><tr><th scope="col">Market</th><th scope="col">Side</th><th scope="col" class="num">Entry</th><th scope="col" class="num">Exit</th><th scope="col">Closed by</th><th scope="col" class="num">Result</th><th scope="col" class="num">R</th></tr></thead><tbody>
            ${trades.map(t => `<tr>
              <th scope="row">${esc(t.name || t.symbol)}<span class="sub">${new Date(t.closed_at * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</span></th>
              <td data-label="Side">${side(t.action)}</td>
              <td class="num" data-label="Entry">${px(t.entry_price)}</td>
              <td class="num" data-label="Exit">${px(t.exit_price)}</td>
              <td class="t2" data-label="Closed by">${esc(exitText(t.exit_reason))}</td>
              <td class="num ${cls(t.pnl)}" data-label="Result">${money(t.pnl)}</td>
              <td class="num ${cls(t.r_result)}" data-label="R">${rTxt(t.r_result)}</td></tr>`).join('')}
            </tbody></table></div>`
            : '<p class="body-s t2" style="padding: 0 20px 20px">No closed trades yet.</p>'}
        </section>`;
      }
      if (RUTE.insights && RUTE.insights.loadPerf) RUTE.insights.loadPerf();
    } catch (e) {
      fail(box, e);
    }
  };

  // =====================================================================
  // Settings page
  // =====================================================================
  // [key, label, type, min, max, step]
  const SETTING_GROUPS = [
    ['Each trade', [
      ['risk_pct', 'Risk per trade, % of balance', 'number', '0.05', '5', '0.05'],
      ['max_open_positions', 'Most open trades at once', 'number', '1', '50', '1'],
      ['max_same_currency', 'Warn when this many trades share one currency or coin', 'number', '1', '20', '1'],
      ['max_entry_drift_r', 'Block when price has run this many R past the entry', 'number', '0.1', '2', '0.1'],
    ]],
    ['Protections', [
      ['daily_loss_limit_pct', 'Daily loss limit, %', 'number', '0.5', '20', '0.5'],
      ['loss_streak_limit', 'Pause after this many losses in a row (0 is off)', 'number', '0', '20', '1'],
      ['loss_streak_pause_hours', 'Pause length, hours', 'number', '1', '168', '1'],
      ['symbol_cooldown_hours', 'Wait after a loss on a market, hours (0 is off)', 'number', '0', '72', '0.5'],
      ['max_drawdown_pct', 'Stop at this % below the best balance (0 is off)', 'number', '0', '90', '1'],
      ['kill_switch', 'Kill switch: block all new trades', 'checkbox'],
    ]],
    ['Exits', [
      ['breakeven_at_r', 'Move the stop to entry at this R (0 is off)', 'number', '0', '5', '0.1'],
      ['trailing_enabled', 'Trailing stop', 'checkbox'],
      ['trailing_start_r', 'Trailing starts at, R', 'number', '0.5', '10', '0.1'],
      ['trailing_distance_r', 'Trailing distance, R', 'number', '0.2', '5', '0.1'],
    ]],
    ['Auto mode', [
      ['auto_mode', 'Auto mode: take clean, proven setups for me', 'checkbox'],
      ['auto_min_score', 'Lowest score auto mode takes', 'number', '-100', '1000', '1'],
      ['auto_max_trades_per_day', 'Most auto trades per day', 'number', '0', '50', '1'],
      ['auto_require_brain', 'Only when the brain says take it', 'checkbox'],
    ]],
    ['Alerts', [
      ['telegram_chat_id', 'Telegram chat id', 'text'],
      ['brief_hour_utc', 'Daily Telegram brief at this hour, UTC (Lagos is UTC+1, −1 is off)', 'number', '-1', '23', '1'],
    ]],
  ];
  const MARKETS = [['crypto', 'Crypto'], ['forex', 'Forex'], ['stock', 'Stocks'], ['index', 'Indices'], ['commodity', 'Commodities']];

  function settingRow([k, label, type, min, max, step], s) {
    const id = `set-${k}`;
    if (type === 'checkbox') {
      return `<label class="setting-row" for="${id}"><span>${esc(label)}</span><input type="checkbox" id="${id}" data-setting="${k}" ${s[k] ? 'checked' : ''}></label>`;
    }
    if (type === 'text') {
      return `<label class="setting-row" for="${id}"><span>${esc(label)}</span><input type="text" id="${id}" class="input mono input-wide" inputmode="numeric" spellcheck="false" autocomplete="off" data-setting="${k}" data-kind="text" value="${esc(s[k])}"></label>`;
    }
    return `<label class="setting-row" for="${id}"><span>${esc(label)}</span><input type="number" id="${id}" class="input input-num" data-setting="${k}" value="${esc(s[k])}" min="${min}" max="${max}" step="${step}" required></label>`;
  }

  let loadedSettings = null;   // what the form showed when it was drawn

  RUTE.loadSettings = async () => {
    const box = document.getElementById('settingsContent');
    if (!box) return;
    try {
      const s = await api('/api/settings');
      loadedSettings = s;
      box.innerHTML = `<form id="settingsForm" novalidate>
          ${SETTING_GROUPS.map(([title, rows]) => `<fieldset class="settings-group"><legend>${esc(title)}</legend>${rows.map(r => settingRow(r, s)).join('')}</fieldset>`).join('')}
          <fieldset class="settings-group"><legend>Markets you trade</legend>
            <div class="row" style="gap: 16px">${MARKETS.map(([m, label]) => `<label class="check body-s"><input type="checkbox" data-market="${m}" ${(s.allowed_markets || []).includes(m) ? 'checked' : ''}>${label}</label>`).join('')}</div>
          </fieldset>
          <div class="row" style="margin-top: 24px"><button type="submit" class="btn btn-primary">Save settings</button></div>
        </form>`;
      document.getElementById('settingsForm').addEventListener('submit', (e) => { e.preventDefault(); RUTE.saveSettings(); });
    } catch (e) { fail(box, e); }
  };

  RUTE.saveSettings = async () => {
    const form = document.getElementById('settingsForm');
    if (form && !form.reportValidity()) return;
    const shown = {};
    form.querySelectorAll('[data-setting]').forEach(el => {
      shown[el.dataset.setting] = el.type === 'checkbox' ? el.checked : (el.dataset.kind === 'text' ? el.value.trim() : Number(el.value));
    });
    shown.allowed_markets = [...form.querySelectorAll('[data-market]')].filter(el => el.checked).map(el => el.dataset.market);
    // Send only what you changed here. Sending the whole form would undo changes made elsewhere since it
    // was drawn, such as /pause from Telegram turning the kill switch on.
    const same = (a, b) => JSON.stringify(Array.isArray(a) ? [...a].sort() : a) === JSON.stringify(Array.isArray(b) ? [...b].sort() : b);
    const changes = Object.fromEntries(Object.entries(shown).filter(([k, v]) => !loadedSettings || !same(v, loadedSettings[k])));
    if (!Object.keys(changes).length) { showToast('Nothing changed'); return; }
    try {
      const saved = await api('/api/settings', { method: 'POST', body: { changes } });
      loadedSettings = saved || loadedSettings;
      showToast('Settings saved');
    } catch (e) { showToast(e.message); }
  };

  // ---------------- Account and users ----------------
  function renderAccount() {
    const box = document.getElementById('accountContent');
    if (!box) return;
    const u = window.RUTE_USER || {};
    box.innerHTML = `
      <p class="body-s t2" style="margin-bottom: 12px">Signed in as <span style="color: var(--text)">${esc(u.username || '')}</span>${u.is_admin ? ' · admin' : ''}</p>
      <form class="stack" id="pwForm" style="gap: 12px">
        <input type="text" name="username" autocomplete="username" value="${esc(u.username || '')}" hidden>
        <label class="field"><span>Current password</span><input id="pwCurrent" type="password" class="input" autocomplete="current-password" maxlength="128" required></label>
        <label class="field"><span>New password, 10 or more characters</span><input id="pwNew" type="password" class="input" autocomplete="new-password" minlength="10" maxlength="128" required></label>
        <div><button type="submit" class="btn">Change password</button></div>
      </form>
      ${u.is_admin ? `<hr class="divider"><h3 style="margin-bottom: 12px">Users</h3><div id="usersContent"><p class="muted-block">Loading</p></div>` : ''}`;
    document.getElementById('pwForm').addEventListener('submit', (e) => { e.preventDefault(); if (e.target.reportValidity()) RUTE.changePassword(); });
    if (u.is_admin) RUTE.loadUsers();
  }

  RUTE.changePassword = async () => {
    const cur = document.getElementById('pwCurrent');
    const nw = document.getElementById('pwNew');
    try {
      await api('/api/auth/password', { method: 'POST', body: { current_password: cur.value, new_password: nw.value } });
      showToast('Password changed');
      cur.value = ''; nw.value = '';
    } catch (e) { showToast(e.message); }
  };

  RUTE.loadUsers = async () => {
    const box = document.getElementById('usersContent');
    if (!box) return;
    try {
      const d = await api('/api/auth/users');
      const me = (window.RUTE_USER || {}).id;
      box.innerHTML = `
        <ul class="stack" style="gap: 0; list-style: none; margin: 0; padding: 0">
          ${d.users.map(u => `<li class="spread" style="min-height: 44px; border-top: 1px solid var(--line)">
            <span class="body-s">${esc(u.username)}${u.is_admin ? ' <span class="t3">admin</span>' : ''}</span>
            <span class="row" style="gap: 12px"><span class="tag ${u.is_active ? 'up' : 't3'}"><span class="dot"></span>${u.is_active ? 'Active' : 'Switched off'}</span>
            ${u.id === me ? '' : `<button type="button" class="btn btn-sm btn-quiet" onclick="RUTE.setActive(${Number(u.id)}, ${u.is_active ? 'false' : 'true'})">${u.is_active ? 'Switch off' : 'Switch on'}</button>`}</span>
          </li>`).join('')}
        </ul>
        <form class="stack" id="newUserForm" style="gap: 12px; margin-top: 12px">
          <label class="field"><span>New username</span><input id="nuName" class="input" autocomplete="off" autocapitalize="none" spellcheck="false" minlength="3" maxlength="32" required></label>
          <label class="field"><span>Password, 10 or more characters</span><input id="nuPass" type="password" class="input" autocomplete="new-password" minlength="10" maxlength="128" required></label>
          <div><button type="submit" class="btn">${ic('plus')}Add user</button></div>
        </form>
        <label class="check body-s" style="margin-top: 16px"><input type="checkbox" id="signupToggle" ${d.allow_signup ? 'checked' : ''}>Let people create their own accounts on the login page</label>`;
      document.getElementById('newUserForm').addEventListener('submit', (e) => { e.preventDefault(); if (e.target.reportValidity()) RUTE.createUser(); });
      document.getElementById('signupToggle').addEventListener('change', (e) => RUTE.setSignup(e.target.checked));
    } catch (e) { fail(box, e); }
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
    try { await api('/api/auth/signup-setting', { method: 'POST', body: { allow_signup: on } }); showToast(on ? 'Sign-up is open' : 'Sign-up is closed'); }
    catch (e) { showToast(e.message); }
  };

  // ---------------- Brokers, kill switch and Telegram ----------------
  const FIELD_LABELS = { key_id: 'API key id', secret: 'Secret key', api_key: 'API key', login: 'Account number', password: 'Password', server: 'Server' };

  RUTE.loadBrokers = async () => {
    const box = document.getElementById('brokersContent');
    if (!box) return;
    try {
      const [d, s] = await Promise.all([api('/api/brokers'), api('/api/settings')]);
      box.innerHTML = `
        <div class="stack" style="gap: 12px" role="radiogroup" aria-label="Send new trades to">
          ${d.brokers.map(b => {
            const isDef = s.default_broker === b.name;
            const needsKeys = b.key_fields.length && !b.has_keys;
            return `<div class="broker ${isDef ? 'is-default' : ''}">
              <div class="spread">
                <label class="check"><input type="radio" name="defBroker" value="${esc(b.name)}" ${isDef ? 'checked' : ''} ${needsKeys ? 'disabled' : ''}><span style="font-weight: 500">${esc(b.label)}</span></label>
                <span class="small t3">${esc(b.markets.join(', '))}</span>
              </div>
              ${b.key_fields.length ? (b.has_keys
                ? `<div class="row" style="margin-top: 12px"><span class="tag up"><span class="dot"></span>Keys saved ${b.hint ? `<span class="mono t3">${esc(b.hint)}</span>` : ''}</span>
                     <span style="margin-left: auto" class="row"><button type="button" class="btn btn-sm" onclick="RUTE.testBroker('${esc(b.name)}')">Test connection</button>
                     <button type="button" class="btn btn-sm btn-quiet" onclick="RUTE.removeKeys('${esc(b.name)}')">Remove keys</button></span></div>`
                : `<form class="form-row" style="margin-top: 12px" data-broker="${esc(b.name)}">
                     ${b.key_fields.map(f => `<label class="field" style="flex: 1 1 160px"><span class="small">${esc(FIELD_LABELS[f] || f)}</span><input name="${esc(f)}" class="input mono" ${f === 'secret' || f === 'password' ? 'type="password"' : ''} autocomplete="off" spellcheck="false" required></label>`).join('')}
                     <button type="submit" class="btn">Save keys</button>
                   </form>
                   ${b.signup ? `<p class="small t3" style="margin-top: 8px">No keys yet? <a href="${esc(b.signup)}" target="_blank" rel="noopener noreferrer">Get free practice keys</a></p>` : ''}`)
                : '<p class="small t3" style="margin-top: 6px">No keys needed. $10,000 of practice money.</p>'}
            </div>`;
          }).join('')}
        </div>
        <p class="small t3" style="margin-top: 12px">Keys are stored encrypted on this laptop and never sent back to the browser.</p>
        <hr class="divider">
        <h3>Safety and alerts</h3>
        ${s.kill_switch ? '<p class="callout down" style="margin-top: 12px">The kill switch is on. No new trades can be opened.</p>' : ''}
        <div class="row" style="margin-top: 12px">
          ${s.kill_switch
            ? '<button type="button" class="btn" onclick="RUTE.unkill()">Turn the kill switch off</button>'
            : '<button type="button" class="btn btn-danger" onclick="RUTE.killAll()">Kill switch: close everything</button>'}
          <button type="button" class="btn btn-quiet" onclick="RUTE.testAlert()">Send a test Telegram alert</button>
        </div>
        ${isAdmin() ? `<form class="form-row" id="tgForm" style="margin-top: 16px">
          <label class="field" style="flex: 1 1 240px"><span class="small">Telegram bot token from @BotFather</span><input name="token" type="password" class="input mono" autocomplete="off" spellcheck="false"></label>
          <button type="submit" class="btn">Save bot token</button></form>` : ''}`;
      box.querySelectorAll('input[name="defBroker"]').forEach(r => r.addEventListener('change', () => RUTE.setBroker(r.value)));
      box.querySelectorAll('form[data-broker]').forEach(f => f.addEventListener('submit', (e) => { e.preventDefault(); RUTE.saveKeys(f.dataset.broker, f); }));
      document.getElementById('tgForm')?.addEventListener('submit', (e) => { e.preventDefault(); RUTE.saveTelegram(e.target); });
    } catch (e) { fail(box, e); }
  };

  RUTE.saveKeys = async (name, form) => {
    const keys = Object.fromEntries(new FormData(form).entries());
    try { await api(`/api/brokers/${encodeURIComponent(name)}/keys`, { method: 'POST', body: { keys } }); form.reset(); showToast('Keys saved, encrypted'); RUTE.loadBrokers(); }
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
    try { await api('/api/settings', { method: 'POST', body: { changes: { default_broker: name } } }); showToast('New trades go to ' + name.replace(/_/g, ' ')); RUTE.loadBrokers(); }
    catch (e) { showToast(e.message); }
  };
  RUTE.killAll = async () => {
    if (!confirm('Kill switch: block all new trades, switch off auto mode and close every open trade now?')) return;
    try {
      const r = await api('/api/killswitch', { method: 'POST', body: { on: true, close_all: true } });
      showToast(`Kill switch on. Closed ${r.closed} trade${r.closed === 1 ? '' : 's'}` + (r.failed.length ? `. Could not close ${r.failed.join(', ')}` : ''));
      RUTE.loadBrokers(); RUTE.loadSettings();
    } catch (e) { showToast(e.message); }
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
    try { const r = await api('/api/admin/telegram', { method: 'POST', body: { token: form.token.value.trim() } }); form.reset(); showToast(r.configured ? 'Bot token saved, encrypted' : 'Bot token removed'); }
    catch (e) { showToast(e.message); }
  };

  // ---------------- Brain ----------------
  RUTE.loadBrain = async () => {
    const box = document.getElementById('brainContent');
    if (!box) return;
    try {
      const b = await api('/api/brain');
      const [c, label] = {
        active: ['up', 'On'],
        not_enough_data: ['t2', 'Learning, not enough data yet'],
        no_better_than_baseline: ['t3', 'Off: it did not beat taking every setup'],
        not_trained: ['t3', 'Not trained yet'],
      }[b.status] || ['t2', b.status];
      box.innerHTML = `
        <p class="tag ${c}" style="font-size: 14px"><span class="dot"></span><span style="color: var(--text)">${esc(label)}</span></p>
        <p class="body-s t2" style="margin-top: 8px">${esc(b.message || 'Trains daily from the journal. Needs 300 closed setups.')}</p>
        ${b.samples !== undefined ? `<p class="small t3 mono" style="margin-top: 8px">${esc(b.samples)} of ${esc(b.min_samples)} closed setups</p>` : ''}
        ${b.baseline_avg_r !== undefined ? `<p class="small mono" style="margin-top: 4px">Unseen data: brain ${rTxt(b.brain_avg_r)}, take everything ${rTxt(b.baseline_avg_r)}</p>` : ''}
        ${isAdmin() ? '<button type="button" class="btn btn-sm" style="margin-top: 12px" onclick="RUTE.trainBrain()">Retrain now</button>' : ''}`;
    } catch (e) { fail(box, e); }
  };
  RUTE.trainBrain = async () => {
    try { const r = await api('/api/admin/brain/train', { method: 'POST' }); showToast(r.message || r.status); RUTE.loadBrain(); }
    catch (e) { showToast(e.message); }
  };

  RUTE.loadSettingsPage = () => {
    RUTE.loadSettings();
    RUTE.loadBrokers();
    RUTE.loadBrain();
    renderAccount();
  };

  setInterval(() => { if (window.currentTab === 'paper' && !document.hidden) RUTE.loadPaper(); }, 15000);
})();
