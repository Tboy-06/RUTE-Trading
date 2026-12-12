// RUTE insights: strategy lab (tuning + your own strategies), charts, performance, lists.
// Loaded after trading.js; uses RUTE.api and RUTE.esc from it. No inline handlers: events are wired here.

(function () {
  const { api, esc } = window.RUTE;
  const toast = (m) => (window.showToast ? window.showToast(m) : alert(m));
  const isAdmin = () => !!(window.RUTE_USER || {}).is_admin;
  const rTxt = (r) => (r === null || r === undefined || isNaN(r)) ? '--' : `${r >= 0 ? '+' : ''}${Number(r).toFixed(2)}R`;
  const rCls = (r) => (r || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400';
  const card = (id, title, body) => `<section id="${id}" class="glass-panel rounded-3xl p-4 text-xs" aria-labelledby="${id}-h"><h3 id="${id}-h" class="text-sm font-black text-white mb-2">${title}</h3>${body}</section>`;
  // 16px text on phones so iOS does not zoom when a field is tapped; smaller on wider screens.
  const input = 'bg-slate-900 border border-white/10 rounded-lg px-2 py-1.5 text-white mono text-base sm:text-xs';
  const btn = 'px-3 py-1.5 rounded-lg font-bold text-[11px]';
  const btnMain = `${btn} bg-brand-cyan/20 text-brand-cyan border border-brand-cyan/30`;
  const btnSoft = `${btn} bg-slate-800 text-slate-200`;
  RUTE.insights = {};

  // Markets for the <datalist> (typed search over 200+ markets).
  let symbolsLoaded = false;
  async function ensureSymbolList() {
    if (symbolsLoaded) return;
    symbolsLoaded = true;
    try {
      const wl = await api('/api/watchlist');
      const list = document.createElement('datalist');
      list.id = 'rute-symbols';
      const all = Object.values(wl.watchlist || wl).flat().filter(a => a && a.symbol);
      list.innerHTML = all.map(a => `<option value="${esc(a.symbol)}">${esc(a.name || '')}</option>`).join('');
      document.body.appendChild(list);
    } catch (e) { symbolsLoaded = false; }
  }

  // =====================================================================
  // Strategy lab
  // =====================================================================
  let lab = null;          // /api/strategies response
  const COND_TEXT = {
    ema_cross_up: 'EMA fast crosses above EMA slow', ema_cross_down: 'EMA fast crosses below EMA slow',
    close_above_ema: 'Price closes above EMA', close_below_ema: 'Price closes below EMA',
    rsi_below: 'RSI below level', rsi_above: 'RSI above level',
    close_below_lower_bb: 'Price below lower Bollinger band', close_above_upper_bb: 'Price above upper Bollinger band',
    macd_cross_up: 'MACD crosses above signal', macd_cross_down: 'MACD crosses below signal',
    bullish_candle: 'Candle closes up', bearish_candle: 'Candle closes down',
  };
  const PARAM_TEXT = { fast: 'Fast EMA', slow: 'Slow EMA', period: 'Period', level: 'Level', std: 'Band width (std)' };
  let rowSeq = 0;

  function strategyOptions() {
    const b = (lab.built_in || []).map(s => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('');
    const c = (lab.custom || []).map(s => `<option value="${esc(s.id)}">${esc(s.name)} (yours)</option>`).join('');
    return b + c;
  }

  function overridesTable() {
    const rows = Object.entries(lab.overrides || {});
    if (!rows.length) return '<p class="text-slate-500">No market uses tuned settings. Every strategy runs on its normal settings.</p>';
    return `<div tabindex="0" role="region" aria-labelledby="ovCap" class="overflow-x-auto"><table class="w-full mono">
      <caption id="ovCap" class="text-left text-slate-400 pb-1">Markets using tuned settings</caption>
      <thead class="text-slate-500 text-[10px] uppercase"><tr><th scope="col" class="text-left p-1.5">Market | strategy</th><th scope="col" class="p-1.5">Target (R)</th><th scope="col" class="p-1.5">Stop (ATR x)</th><th scope="col" class="p-1.5">Unseen-data result</th><th scope="col"></th></tr></thead><tbody>
      ${rows.map(([k, v]) => `<tr class="border-t border-white/5"><th scope="row" class="text-left p-1.5 text-white font-normal">${esc(k)}</th>
        <td class="p-1.5 text-center">${esc(v.rr_ratio)}</td><td class="p-1.5 text-center">${esc(v.atr_multiplier)}</td>
        <td class="p-1.5 text-center ${rCls(v.oos_avg_r)}">${rTxt(v.oos_avg_r)} <span class="text-slate-500">(${esc(v.oos_trades)} trades)</span></td>
        <td class="p-1.5 text-right">${isAdmin() ? `<button type="button" class="${btnSoft}" data-act="clear-override" data-key="${esc(k)}">Back to normal</button>` : ''}</td></tr>`).join('')}
      </tbody></table></div>`;
  }

  function tuneCard() {
    const form = isAdmin() ? `
      <form id="tuneForm" class="grid sm:grid-cols-4 gap-2 items-end" aria-labelledby="tuneCard-h">
        <div class="flex flex-col gap-1"><label for="tuneSymbol" class="text-slate-400">Market</label>
          <input id="tuneSymbol" name="symbol" list="rute-symbols" required maxlength="20" autocomplete="off" autocapitalize="none" spellcheck="false" placeholder="EURUSD=X" class="${input}"></div>
        <div class="flex flex-col gap-1"><label for="tuneStrategy" class="text-slate-400">Strategy</label>
          <select id="tuneStrategy" name="strategy_id" class="${input}">${strategyOptions()}</select></div>
        <fieldset class="flex flex-col gap-1"><legend class="text-slate-400 mb-1">Candles</legend>
          <div class="flex gap-2">${['15m', '1h', '4h', '1d'].map(iv => `<label class="inline-flex items-center gap-1"><input type="radio" name="interval" value="${iv}" ${iv === '1h' ? 'checked' : ''} class="accent-cyan-400">${iv}</label>`).join('')}</div></fieldset>
        <button type="submit" class="${btnMain} h-9">Run walk-forward test</button>
      </form>` : '<p class="text-slate-500">Only the admin can tune strategies. Results below apply to everyone.</p>';
    return card('tuneCard', 'Tune a strategy (walk-forward test)', `
      <p class="text-slate-400 mb-3">Tries 20 stop and target settings on older data, then checks the winner on newer data it has never seen.
        Tuned settings are only offered when they beat the normal ones on that unseen data by more than luck would explain.</p>
      ${form}
      <div id="tuneResult" role="status" aria-live="polite" class="mt-3"></div>
      <div class="mt-3">${overridesTable()}</div>`);
  }

  function renderTune(rep) {
    const box = document.getElementById('tuneResult');
    const good = rep.verdict === 'BETTER';
    box.innerHTML = `
      <div class="rounded-xl p-3 border ${good ? 'border-emerald-500/40 bg-emerald-500/10' : 'border-white/10 bg-slate-950/60'}">
        <div class="font-black ${good ? 'text-emerald-300' : 'text-slate-200'}">${good ? 'Tuned settings did better on unseen data' : 'Keep the normal settings'}</div>
        <div class="text-slate-400 mt-1">${esc(rep.explain)}</div>
        <div class="mono mt-2">Unseen data: tuned <span class="${rCls(rep.tuned_oos_avg_r)}">${rTxt(rep.tuned_oos_avg_r)}</span> over ${esc(rep.tuned_oos_trades)} trades
          vs normal <span class="${rCls(rep.default_oos_avg_r)}">${rTxt(rep.default_oos_avg_r)}</span> over ${esc(rep.default_oos_trades)} trades.
          Needed gain: ${rTxt(rep.needed_gain_r)}.</div>
        <div class="mono text-slate-500">${esc(rep.symbol)} ${esc(rep.interval)}, ${esc(rep.bars)} candles, ${esc(rep.from)} to ${esc(rep.to)}, costs ${esc(rep.cost_pct)}%.</div>
      </div>
      <div tabindex="0" role="region" aria-labelledby="foldCap" class="overflow-x-auto mt-2"><table class="w-full mono">
        <caption id="foldCap" class="text-left text-slate-400 pb-1">Each step: picked on older data, then traded on the next part</caption>
        <thead class="text-slate-500 text-[10px] uppercase"><tr><th scope="col" class="p-1.5 text-left">Step</th><th scope="col" class="p-1.5">Picked (target R / stop ATR)</th><th scope="col" class="p-1.5">On older data</th><th scope="col" class="p-1.5">On next part</th><th scope="col" class="p-1.5">Normal on next part</th></tr></thead><tbody>
        ${rep.folds.map(f => `<tr class="border-t border-white/5"><th scope="row" class="p-1.5 text-left font-normal">${f.fold} <span class="text-slate-500">to ${esc(f.test_until)}</span></th>
          <td class="p-1.5 text-center">${esc(f.chosen.rr_ratio)} / ${esc(f.chosen.atr_multiplier)}</td>
          <td class="p-1.5 text-center">${rTxt(f.in_sample_avg_r)} (${esc(f.in_sample_trades)})</td>
          <td class="p-1.5 text-center ${rCls(f.oos_avg_r)}">${rTxt(f.oos_avg_r)} (${esc(f.oos_trades)})</td>
          <td class="p-1.5 text-center ${rCls(f.default_oos_avg_r)}">${rTxt(f.default_oos_avg_r)} (${esc(f.default_oos_trades)})</td></tr>`).join('')}
        </tbody></table></div>
      ${good && isAdmin() ? `<button type="button" class="${btnMain} mt-2" data-act="apply-tune" data-symbol="${esc(rep.symbol)}" data-strategy="${esc(rep.strategy_id)}" data-interval="${esc(rep.interval)}">Use tuned settings (target ${esc(rep.recommended_params.rr_ratio)}R, stop ${esc(rep.recommended_params.atr_multiplier)} ATR) on ${esc(rep.symbol)}</button>` : ''}`;
  }

  function condRow(side, cond = {}) {
    const id = `c${++rowSeq}`;
    const name = cond.if || 'ema_cross_up';
    const params = (lab.conditions || {})[name] || {};
    return `<div class="cond-row flex flex-wrap items-end gap-2 bg-slate-950/50 rounded-lg p-2" data-side="${side}">
      <div class="flex flex-col gap-1"><label for="${id}-if" class="text-slate-400">Condition</label>
        <select id="${id}-if" data-field="if" class="${input}">${Object.keys(COND_TEXT).map(k => `<option value="${k}" ${k === name ? 'selected' : ''}>${esc(COND_TEXT[k])}</option>`).join('')}</select></div>
      ${Object.entries(params).map(([p, [lo, hi, def]]) => `<div class="flex flex-col gap-1"><label for="${id}-${p}" class="text-slate-400">${esc(PARAM_TEXT[p] || p)}</label>
        <input id="${id}-${p}" data-field="${p}" type="number" min="${lo}" max="${hi}" step="${Number.isInteger(def) ? 1 : 0.1}" value="${esc(cond[p] ?? def)}" required class="${input} w-20"></div>`).join('')}
      <button type="button" class="${btnSoft}" data-act="remove-cond" aria-label="Remove this condition">Remove</button>
    </div>`;
  }

  function customCard() {
    const list = (lab.custom || []).length ? `<ul class="space-y-2 mb-3">${lab.custom.map(s => `<li class="bg-slate-950/60 rounded-xl p-2.5 border border-white/5 flex items-start justify-between gap-2">
        <div><div class="text-white font-bold">${esc(s.name)}</div><div class="text-slate-400">${esc(s.description)}</div>
        <div class="mono text-slate-500">Target ${esc(s.rr_ratio)}R, stop ${esc(s.atr_multiplier)} ATR</div></div>
        ${isAdmin() ? `<button type="button" class="${btnSoft}" data-act="delete-custom" data-id="${esc(s.id)}">Delete</button>` : ''}</li>`).join('')}</ul>`
      : '<p class="text-slate-500 mb-3">No strategies of your own yet.</p>';
    const builder = isAdmin() ? `
      <form id="customForm" class="space-y-2" aria-labelledby="customCard-h" novalidate>
        <div class="flex flex-col gap-1 max-w-xs"><label for="cName" class="text-slate-400">Name (1-40 characters)</label>
          <input id="cName" name="name" required maxlength="40" class="${input}" autocomplete="off"></div>
        <fieldset class="space-y-2"><legend class="text-emerald-300 font-bold">Buy when ALL of these are true</legend>
          <div data-rows="long">${condRow('long', { if: 'ema_cross_up' })}</div>
          <button type="button" class="${btnSoft}" data-act="add-cond" data-side="long">Add buy condition</button></fieldset>
        <fieldset class="space-y-2"><legend class="text-rose-300 font-bold">Sell when ALL of these are true</legend>
          <div data-rows="short">${condRow('short', { if: 'ema_cross_down' })}</div>
          <button type="button" class="${btnSoft}" data-act="add-cond" data-side="short">Add sell condition</button></fieldset>
        <div class="flex flex-wrap gap-3 items-end">
          <div class="flex flex-col gap-1"><label for="cRR" class="text-slate-400">Target (R, 0.5-10)</label><input id="cRR" name="rr_ratio" type="number" min="0.5" max="10" step="0.1" value="2" required class="${input} w-24"></div>
          <div class="flex flex-col gap-1"><label for="cATR" class="text-slate-400">Stop (ATR x, 0.5-5)</label><input id="cATR" name="atr_multiplier" type="number" min="0.5" max="5" step="0.1" value="1.5" required class="${input} w-24"></div>
          <div class="flex flex-col gap-1"><label for="cSymbol" class="text-slate-400">Test on market</label><input id="cSymbol" name="symbol" list="rute-symbols" value="EURUSD=X" maxlength="20" autocomplete="off" autocapitalize="none" spellcheck="false" class="${input} w-32"></div>
          <button type="button" class="${btnSoft} h-9" data-act="test-custom">Backtest it</button>
          <button type="submit" class="${btnMain} h-9">Save strategy</button>
        </div>
        <p class="text-slate-500">A signal fires on the candle where all conditions first become true. Saved strategies join every scan and must prove themselves like the built-in ones (20+ past trades, positive after costs).</p>
      </form>
      <div id="customResult" role="status" aria-live="polite" class="mt-2"></div>` : '';
    return card('customCard', 'Your own strategies', list + builder);
  }

  function readSpec(form) {
    const rows = (side) => [...form.querySelectorAll(`.cond-row[data-side="${side}"]`)].map(r => {
      const c = {};
      r.querySelectorAll('[data-field]').forEach(el => { c[el.dataset.field] = el.dataset.field === 'if' ? el.value : Number(el.value); });
      return c;
    });
    const f = form.elements;
    return { name: f.namedItem('name').value.trim(), long: rows('long'), short: rows('short'), rr_ratio: Number(f.namedItem('rr_ratio').value), atr_multiplier: Number(f.namedItem('atr_multiplier').value) };
  }

  function renderBacktest(res) {
    const b = res.backtest || {};
    const proven = b.proven ? (b.avg_r > 0 ? 'Proven with a positive edge' : 'Proven, but it lost money after costs') : `Not proven yet (${b.total_trades} of 20 trades needed)`;
    document.getElementById('customResult').innerHTML = `<div class="rounded-xl p-3 border border-white/10 bg-slate-950/60">
      <div class="font-black text-white">${esc(res.symbol)} ${esc(res.interval)}: ${esc(proven)}</div>
      <div class="mono mt-1">${esc(b.total_trades)} trades, win rate ${esc(b.win_rate)}%, average <span class="${rCls(b.avg_r)}">${rTxt(b.avg_r)}</span>, total ${rTxt(b.total_r)}, worst run ${esc(b.max_drawdown_r)}R. Now: ${esc(res.signal)}.</div>
      <div class="text-slate-400 mt-1">${esc(res.description)}</div></div>`;
  }

  async function loadLab() {
    const view = document.getElementById('viewLab');
    if (!view) return;
    let box = document.getElementById('labTools');
    if (!box) { box = document.createElement('div'); box.id = 'labTools'; box.className = 'space-y-4 mt-4'; view.appendChild(box); }
    try {
      [lab] = await Promise.all([api('/api/strategies'), ensureSymbolList()]);
      box.innerHTML = tuneCard() + customCard();
    } catch (e) { box.innerHTML = `<p class="text-rose-400 text-xs">${esc(e.message)}</p>`; }
  }
  RUTE.insights.loadLab = loadLab;

  document.addEventListener('submit', async (e) => {
    const form = e.target;
    if (form.id === 'tuneForm') {
      e.preventDefault();
      const out = document.getElementById('tuneResult');
      const submit = form.querySelector('[type=submit]');
      submit.disabled = true;
      out.innerHTML = '<p class="text-slate-400">Testing 20 settings across 4 steps...</p>';
      try {
        renderTune(await api('/api/admin/tune', { method: 'POST', body: { symbol: form.symbol.value.trim(), strategy_id: form.strategy_id.value, interval: form.interval.value } }));
      } catch (err) { out.innerHTML = `<p class="text-rose-400">${esc(err.message)}</p>`; }
      finally { submit.disabled = false; }
    }
    if (form.id === 'customForm') {
      e.preventDefault();
      if (!form.reportValidity()) return;
      try { const s = await api('/api/admin/custom-strategies', { method: 'POST', body: { spec: readSpec(form) } }); toast(`Saved "${s.name}". It joins the next scan.`); loadLab(); }
      catch (err) { document.getElementById('customResult').innerHTML = `<p class="text-rose-400">${esc(err.message)}</p>`; }
    }
  });

  document.addEventListener('click', async (e) => {
    const el = e.target.closest('[data-act]');
    if (!el) return;
    const act = el.dataset.act;
    if (act === 'add-cond') {
      const rows = el.parentElement.querySelector('[data-rows]');
      if (rows.children.length >= 6) { toast('Up to 6 conditions per side'); return; }
      rows.insertAdjacentHTML('beforeend', condRow(el.dataset.side));
      rows.lastElementChild.querySelector('select').focus();
    } else if (act === 'remove-cond') {
      el.closest('.cond-row').remove();
    } else if (act === 'test-custom') {
      const form = el.closest('form');
      if (!form.reportValidity()) return;
      const out = document.getElementById('customResult');
      out.innerHTML = '<p class="text-slate-400">Backtesting...</p>';
      try { renderBacktest(await api('/api/admin/custom-strategies/test', { method: 'POST', body: { spec: readSpec(form), symbol: form.symbol.value.trim() || 'EURUSD=X' } })); }
      catch (err) { out.innerHTML = `<p class="text-rose-400">${esc(err.message)}</p>`; }
    } else if (act === 'delete-custom') {
      if (!confirm('Delete this strategy? It stops appearing in scans.')) return;
      try { await api(`/api/admin/custom-strategies/${encodeURIComponent(el.dataset.id)}`, { method: 'DELETE' }); loadLab(); }
      catch (err) { toast(err.message); }
    } else if (act === 'apply-tune') {
      el.disabled = true;
      try { await api('/api/admin/tune/apply', { method: 'POST', body: { symbol: el.dataset.symbol, strategy_id: el.dataset.strategy, interval: el.dataset.interval } }); toast('Tuned settings saved; used from the next scan'); loadLab(); }
      catch (err) { toast(err.message); el.disabled = false; }
    } else if (act === 'clear-override') {
      const [sym, sid] = el.dataset.key.split('|');
      try { await api(`/api/admin/tune/${encodeURIComponent(sym)}/${encodeURIComponent(sid)}`, { method: 'DELETE' }); loadLab(); }
      catch (err) { toast(err.message); }
    }
  });

  document.addEventListener('change', (e) => {
    const sel = e.target;
    if (sel.matches('.cond-row [data-field="if"]')) {
      const row = sel.closest('.cond-row');
      row.outerHTML = condRow(row.dataset.side, { if: sel.value });
    }
  });

  // =====================================================================
  // Candlestick chart (TradingView lightweight-charts 5.4.0, Apache-2.0)
  // =====================================================================
  const LWC_URL = 'https://unpkg.com/lightweight-charts@5.4.0/dist/lightweight-charts.standalone.production.js';
  const LWC_SRI = 'sha384-oqMcaI4Wk8y8LxBb5ZeIshGgv++WObZxJFlX2Q4YR6G15wDLNptTLuNelkiGmQzX';
  let lwcPromise = null;
  function loadChartLib() {
    if (window.LightweightCharts) return Promise.resolve();
    if (!lwcPromise) {
      lwcPromise = new Promise((resolve, reject) => {
        const s = document.createElement('script');
        s.src = LWC_URL;
        s.integrity = LWC_SRI;          // refuses a changed file
        s.crossOrigin = 'anonymous';
        s.onload = resolve;
        s.onerror = () => { lwcPromise = null; reject(new Error('The chart library did not load (no internet?).')); };
        document.head.appendChild(s);
      });
    }
    return lwcPromise;
  }

  const charts = new WeakMap();
  async function drawChart(el, symbol, interval = '1h', lines = null) {
    if (!el || !symbol) return;
    el.innerHTML = '<p class="text-slate-500 p-3 text-xs">Loading chart...</p>';
    const req = {};
    el._chartReq = req;
    try {
      const [data] = await Promise.all([api(`/api/chart/${encodeURIComponent(symbol)}?interval=${encodeURIComponent(interval)}`), loadChartLib()]);
      if (el._chartReq !== req) return;            // a newer chart was asked for meanwhile
      const old = charts.get(el);
      if (old) old.remove();
      el.innerHTML = '';
      if (!data.candles.length) { el.innerHTML = '<p class="text-slate-500 p-3 text-xs">No price history for this market.</p>'; return; }
      const L = window.LightweightCharts;
      const chart = L.createChart(el, {
        autoSize: true,
        layout: { background: { type: 'solid', color: 'transparent' }, textColor: '#94a3b8' },
        grid: { vertLines: { color: 'rgba(255,255,255,0.04)' }, horzLines: { color: 'rgba(255,255,255,0.04)' } },
        rightPriceScale: { borderColor: 'rgba(255,255,255,0.1)' },
        timeScale: { borderColor: 'rgba(255,255,255,0.1)', timeVisible: interval !== '1d' },
      });
      // Enough decimals for the market: 1.08452 for forex, 0.1258 for cheap coins, 4321.50 for indices.
      const last = data.candles[data.candles.length - 1].close;
      const precision = last < 0.01 ? 8 : last < 10 ? 5 : last < 1000 ? 3 : 2;
      const series = chart.addSeries(L.CandlestickSeries, {
        upColor: '#34d399', downColor: '#fb7185', borderVisible: false, wickUpColor: '#34d399', wickDownColor: '#fb7185',
        priceFormat: { type: 'price', precision, minMove: 1 / 10 ** precision },
      });
      series.setData(data.candles);
      const line = (price, color, title, style = 2) => {
        if (price === null || price === undefined || isNaN(price)) return;
        series.createPriceLine({ price: Number(price), color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title });
      };
      const s = lines || data.setup;
      if (s) { line(s.entry, '#22d3ee', 'Entry'); line(s.sl, '#fb7185', 'Stop'); line(s.tp1, '#34d399', 'Target'); }
      (data.positions || []).forEach(p => { line(p.entry, '#e2e8f0', 'Your entry', 0); line(p.sl, '#f43f5e', 'Your stop', 0); line(p.tp, '#10b981', 'Your target', 0); });
      if ((data.markers || []).length) L.createSeriesMarkers(series, data.markers);
      chart.timeScale().fitContent();
      charts.set(el, chart);
      el.setAttribute('aria-label', `${symbol} ${interval} candles${s ? `, entry ${s.entry}, stop ${s.sl}, target ${s.tp1}` : ''}`);
    } catch (e) {
      el.innerHTML = `<p class="text-rose-400 p-3 text-xs">${esc(e.message)}</p>`;
    }
  }
  RUTE.insights.drawChart = drawChart;

  // Chart card at the top of the Lab tab for the market picked with "Analyze".
  let labChart = { symbol: null, interval: '1h' };
  function showLabChart(symbol) {
    if (!symbol) return;
    labChart.symbol = symbol;
    const view = document.getElementById('viewLab');
    if (!view) return;
    let el = document.getElementById('labChartCard');
    if (!el) {
      el = document.createElement('section');
      el.id = 'labChartCard';
      el.className = 'glass-panel rounded-3xl p-4 text-xs mb-4';
      el.setAttribute('aria-labelledby', 'labChartTitle');
      view.prepend(el);
    }
    el.innerHTML = `<div class="flex flex-wrap items-center justify-between gap-2 mb-2">
        <h3 id="labChartTitle" class="text-sm font-black text-white">Price chart: ${esc(symbol)}</h3>
        <fieldset class="flex gap-2"><legend class="sr-only">Candle size</legend>
          ${['15m', '1h', '4h', '1d'].map(iv => `<label class="inline-flex items-center gap-1"><input type="radio" name="labChartIv" value="${iv}" ${iv === labChart.interval ? 'checked' : ''} class="accent-cyan-400">${iv}</label>`).join('')}
        </fieldset></div>
      <div id="labChartBox" role="img" class="h-80 w-full"></div>
      <p class="text-slate-500 mt-1">Dashed lines: the listed setup. Solid lines: your open trade. Arrows and dots: your past entries and exits.</p>`;
    drawChart(document.getElementById('labChartBox'), symbol, labChart.interval);
  }
  RUTE.insights.showLabChart = showLabChart;
  document.addEventListener('change', (e) => {
    if (e.target.name === 'labChartIv') { labChart.interval = e.target.value; showLabChart(labChart.symbol); }
  });
  if (typeof window.loadAssetForChart === 'function') {
    const origLoadAsset = window.loadAssetForChart;
    let latestAsset = null;
    window.loadAssetForChart = async function (symbol) {
      latestAsset = symbol;                        // a slower, older request must not replace a newer pick
      const out = await origLoadAsset(symbol);
      if (symbol === latestAsset) showLabChart(symbol);
      return out;
    };
  }

  // =====================================================================
  // Performance (Paper tab)
  // =====================================================================
  let perfCurrency = localStorage.getItem('rute.perfCurrency') === 'NGN' ? 'NGN' : 'USD';
  let perfData = null;
  let perfChart = null;

  function amount(usd, rate) {
    if (usd === null || usd === undefined || isNaN(usd)) return '--';
    const ngn = perfCurrency === 'NGN' && rate;
    const v = ngn ? usd * rate : usd;
    const txt = Math.abs(v).toLocaleString(undefined, { minimumFractionDigits: ngn ? 0 : 2, maximumFractionDigits: ngn ? 0 : 2 });
    return `${v < 0 ? '-' : ''}${ngn ? '₦' : '$'}${txt}`;
  }

  function groupTable(id, caption, rows, rate) {
    if (!rows.length) return '';
    return `<div tabindex="0" role="region" aria-labelledby="${id}" class="overflow-x-auto"><table class="w-full mono">
      <caption id="${id}" class="text-left text-slate-400 pb-1">${esc(caption)}</caption>
      <thead class="text-slate-500 text-[10px] uppercase"><tr><th scope="col" class="text-left p-1.5">Name</th><th scope="col" class="p-1.5 text-right">Trades</th><th scope="col" class="p-1.5 text-right">Win rate</th><th scope="col" class="p-1.5 text-right">Avg</th><th scope="col" class="p-1.5 text-right">Result</th></tr></thead><tbody>
      ${rows.map(g => `<tr class="border-t border-white/5"><th scope="row" class="text-left p-1.5 text-white font-normal">${esc(g.name)}</th>
        <td class="p-1.5 text-right">${esc(g.trades)}</td><td class="p-1.5 text-right">${esc(g.win_rate)}%</td>
        <td class="p-1.5 text-right ${rCls(g.avg_r)}">${rTxt(g.avg_r)}</td><td class="p-1.5 text-right ${rCls(g.pnl)}">${amount(g.pnl, rate)}</td></tr>`).join('')}
      </tbody></table></div>`;
  }

  function renderPerf() {
    const box = document.getElementById('perfContent');
    if (!box || !perfData) return;
    const d = perfData, t = d.totals, rate = d.ngn_rate;
    const kpi = (label, val, c = 'text-white') => `<div class="bg-slate-950/60 rounded-xl p-3 border border-white/5"><span class="text-[10px] text-slate-400 uppercase tracking-wider">${label}</span><div class="text-lg font-black mono ${c}">${val}</div></div>`;
    box.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
        <fieldset class="flex items-center gap-3"><legend class="sr-only">Show amounts in</legend>
          <label class="inline-flex items-center gap-1"><input type="radio" name="perfCcy" value="USD" ${perfCurrency === 'USD' ? 'checked' : ''} class="accent-cyan-400">Dollars ($)</label>
          <label class="inline-flex items-center gap-1"><input type="radio" name="perfCcy" value="NGN" ${perfCurrency === 'NGN' ? 'checked' : ''} ${rate ? '' : 'disabled'} class="accent-cyan-400">Naira (₦)</label>
        </fieldset>
        <div class="flex gap-2"><button type="button" class="${btnSoft}" data-act="perf-refresh">Refresh</button>
          <a href="/api/performance/export.csv" download class="${btnMain}">Download all trades (CSV)</a></div>
      </div>
      ${t.trades ? `
      <div class="grid grid-cols-2 md:grid-cols-6 gap-2 mb-3">
        ${kpi('Closed trades', t.trades)}
        ${kpi('Win rate', `${t.win_rate}%`)}
        ${kpi('Average', rTxt(t.avg_r), rCls(t.avg_r))}
        ${kpi('Result', amount(t.total_pnl, rate), rCls(t.total_pnl))}
        ${kpi('Profit factor', t.profit_factor ?? '--')}
        ${kpi('Worst drop', `${t.max_drawdown_pct}%`, t.max_drawdown_pct > 0 ? 'text-rose-300' : 'text-white')}
      </div>
      <div id="perfCurve" role="img" aria-label="Balance after each closed trade" class="h-52 w-full mb-3"></div>
      <div class="grid md:grid-cols-2 gap-3">${groupTable('perfStratCap', 'By strategy', d.by_strategy, rate)}${groupTable('perfMktCap', 'By market type', d.by_market, rate)}</div>`
      : '<p class="text-slate-500">No closed paper trades yet. Results appear here after your first trade closes.</p>'}
      <p class="text-slate-500 mt-2">${rate ? `Naira amounts use today's rate (₦${rate.toLocaleString()} per $1) for every trade, not the rate on the day of each trade.` : 'Naira rate unavailable right now.'} Paper money only.</p>`;
    if (t.trades) drawCurve(d.equity_curve, rate);
  }

  async function drawCurve(points, rate) {
    const el = document.getElementById('perfCurve');
    if (!el) return;
    try {
      await loadChartLib();
      if (perfChart) { perfChart.remove(); perfChart = null; }
      const L = window.LightweightCharts;
      perfChart = L.createChart(el, {
        autoSize: true,
        layout: { background: { type: 'solid', color: 'transparent' }, textColor: '#94a3b8' },
        grid: { vertLines: { visible: false }, horzLines: { color: 'rgba(255,255,255,0.04)' } },
        rightPriceScale: { borderColor: 'rgba(255,255,255,0.1)' },
        timeScale: { borderColor: 'rgba(255,255,255,0.1)', timeVisible: true },
      });
      const mult = perfCurrency === 'NGN' && rate ? rate : 1;
      const area = perfChart.addSeries(L.AreaSeries, {
        lineColor: '#22d3ee', topColor: 'rgba(34,211,238,0.25)', bottomColor: 'rgba(34,211,238,0)', lineWidth: 2,
        priceFormat: { type: 'price', precision: mult > 1 ? 0 : 2, minMove: mult > 1 ? 1 : 0.01 },
      });
      area.setData(points.map(p => ({ time: p.time, value: p.equity * mult })));
      area.createPriceLine({ price: points[0].equity * mult, color: '#64748b', lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: 'Start' });
      perfChart.timeScale().fitContent();
    } catch (e) { el.innerHTML = `<p class="text-rose-400 text-xs">${esc(e.message)}</p>`; }
  }

  async function loadPerf() {
    const box = document.getElementById('perfContent');
    if (!box) return;
    try { perfData = await api('/api/performance'); renderPerf(); }
    catch (e) { box.innerHTML = `<p class="text-rose-400 text-xs">${esc(e.message)}</p>`; }
  }
  RUTE.insights.loadPerf = loadPerf;

  function ensurePerfCard() {
    const paper = document.getElementById('paperContent');
    if (!paper || document.getElementById('perfCard')) return;
    const el = document.createElement('section');
    el.id = 'perfCard';
    el.className = 'glass-panel rounded-3xl p-4 text-xs';
    el.setAttribute('aria-labelledby', 'perfTitle');
    el.innerHTML = '<h3 id="perfTitle" class="text-sm font-black text-white mb-2">Performance</h3><div id="perfContent" class="text-slate-400">Loading...</div>';
    paper.after(el);
    loadPerf();
  }

  document.addEventListener('change', (e) => {
    if (e.target.name === 'perfCcy') {
      perfCurrency = e.target.value;
      localStorage.setItem('rute.perfCurrency', perfCurrency);
      renderPerf();
    }
  });
  document.addEventListener('click', (e) => {
    if (e.target.closest('[data-act="perf-refresh"]')) loadPerf();
  });

  const origLoadPaper = RUTE.loadPaper;
  RUTE.loadPaper = async function () {
    await origLoadPaper();
    ensurePerfCard();
  };

  // =====================================================================
  // Watchlist (star) and blacklist (hide)
  // =====================================================================
  let myLists = { watchlist: [], blacklist: [] };

  async function changeList(list, symbol, on) {
    try {
      myLists = await api('/api/lists', { method: 'POST', body: { list, symbol, on } });
      if (list === 'blacklist' && on) showToast(`${symbol} hidden. It will not be shown or traded.`);
      if (typeof window.triggerScan === 'function') await window.triggerScan();
    } catch (e) { showToast(e.message); }
  }

  function renderListsBar(scan) {
    const bar = document.getElementById('listsBar');
    if (!bar) return;
    const hidden = myLists.blacklist;
    const starred = myLists.watchlist;
    if (!hidden.length && !starred.length) { bar.innerHTML = ''; return; }
    const chip = (sym, list) => `<li class="inline-flex items-center gap-1 bg-slate-900 border border-white/10 rounded-lg pl-2">
        <span class="mono">${esc(sym)}</span>
        <button type="button" data-act="list-remove" data-list="${list}" data-symbol="${esc(sym)}" aria-label="${list === 'blacklist' ? 'Show' : 'Unstar'} ${esc(sym)}" class="px-2 py-1 text-slate-400 hover:text-white">&times;</button></li>`;
    bar.innerHTML = `<details class="glass-panel rounded-2xl px-4 py-2">
        <summary class="cursor-pointer text-slate-300">Your lists: ${starred.length} starred, ${hidden.length} hidden${scan && scan.hidden_count ? ` (${scan.hidden_count} setup${scan.hidden_count === 1 ? '' : 's'} hidden now)` : ''}</summary>
        <div class="py-2 space-y-2">
          ${starred.length ? `<div><span class="text-slate-500 block mb-1">Starred (shown first)</span><ul class="flex flex-wrap gap-1.5">${starred.map(s => chip(s, 'watchlist')).join('')}</ul></div>` : ''}
          ${hidden.length ? `<div><span class="text-slate-500 block mb-1">Hidden (not shown, not traded)</span><ul class="flex flex-wrap gap-1.5">${hidden.map(s => chip(s, 'blacklist')).join('')}</ul></div>` : ''}
        </div></details>`;
  }
  RUTE.insights.renderListsBar = renderListsBar;

  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-act^="list-"]');
    if (!b) return;
    const sym = b.dataset.symbol;
    if (b.dataset.act === 'list-star') changeList('watchlist', sym, b.getAttribute('aria-pressed') !== 'true');
    else if (b.dataset.act === 'list-hide') changeList('blacklist', sym, true);
    else if (b.dataset.act === 'list-remove') changeList(b.dataset.list, sym, false);
  });

  api('/api/lists').then(l => { myLists = l; renderListsBar(null); }).catch(() => {});

  // Load each panel when its tab opens.
  const origSwitch = window.switchTab;
  window.switchTab = function (tab) {
    origSwitch(tab);
    if (tab === 'lab') loadLab();
  };
})();
