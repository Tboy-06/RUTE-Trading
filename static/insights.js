// RUTE insights: strategy lab (tuning and your own strategies), charts, performance, lists.
// Loaded after trading.js; uses RUTE.api and RUTE.esc from it. No inline handlers: events are wired here.

(function () {
  const { api, esc } = window.RUTE;
  const toast = (m) => (window.showToast ? window.showToast(m) : alert(m));
  const isAdmin = () => !!(window.RUTE_USER || {}).is_admin;
  const rTxt = (r) => (r === null || r === undefined || isNaN(r)) ? '--' : `${r > 0 ? '+' : r < 0 ? '−' : ''}${Math.abs(Number(r)).toFixed(2)}R`;
  const rCls = (r) => (r || 0) > 0 ? 'up' : (r || 0) < 0 ? 'down' : 't2';
  const ic = (name) => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const errHtml = (e) => `<p class="note down"><span class="dot"></span>${esc(e.message || e)}</p>`;
  const card = (id, title, intro, body) => `<section id="${id}" class="card" aria-labelledby="${id}-h">
      <div class="card-head"><div><h2 id="${id}-h">${title}</h2>${intro ? `<p style="margin-top: 4px; max-width: 72ch">${intro}</p>` : ''}</div></div>${body}</section>`;
  const INTERVALS = [['15m', '15 min'], ['1h', '1 hour'], ['4h', '4 hour'], ['1d', 'Daily']];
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
    ema_cross_up: 'Fast EMA crosses above slow EMA', ema_cross_down: 'Fast EMA crosses below slow EMA',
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
    if (!rows.length) return '<p class="body-s t2">No market uses tuned settings. Every strategy runs on its normal settings.</p>';
    return `<div class="table-wrap" tabindex="0" role="region" aria-labelledby="ovCap"><table class="table stackable">
      <caption id="ovCap">Markets using tuned settings</caption>
      <thead><tr><th scope="col">Market and strategy</th><th scope="col" class="num">Target</th><th scope="col" class="num">Stop</th><th scope="col" class="num">Unseen-data result</th><th scope="col" class="act"><span class="sr-only">Actions</span></th></tr></thead><tbody>
      ${rows.map(([k, v]) => `<tr><th scope="row" class="mono">${esc(k.replace('|', ' · '))}<span class="t3 body-s" style="display: block">${v.interval ? `${esc((INTERVALS.find(([iv]) => iv === v.interval) || [0, v.interval])[1])} candles only` : 'every candle size'}</span></th>
        <td class="num" data-label="Target">${esc(v.rr_ratio)}R</td><td class="num" data-label="Stop">${esc(v.atr_multiplier)} ATR</td>
        <td class="num ${rCls(v.oos_avg_r)}" data-label="Unseen-data result">${rTxt(v.oos_avg_r)} <span class="t3">over ${esc(v.oos_trades)}</span></td>
        <td class="act">${isAdmin() ? `<button type="button" class="btn btn-sm btn-quiet" data-act="clear-override" data-key="${esc(k)}">Back to normal</button>` : ''}</td></tr>`).join('')}
      </tbody></table></div>`;
  }

  function intervalSeg(name, current) {
    return `<div class="seg" role="radiogroup" aria-label="Candle size">${INTERVALS.map(([iv, label]) =>
      `<label><input type="radio" name="${name}" value="${iv}" ${iv === current ? 'checked' : ''}>${label}</label>`).join('')}</div>`;
  }

  function tuneCard() {
    const form = isAdmin() ? `
      <form id="tuneForm" class="form-row" aria-labelledby="tuneCard-h">
        <label class="field" style="flex: 1 1 160px"><span>Market</span>
          <input id="tuneSymbol" name="symbol" list="rute-symbols" required maxlength="20" autocomplete="off" autocapitalize="none" spellcheck="false" value="EURUSD=X" class="input mono"></label>
        <label class="field" style="flex: 2 1 220px"><span>Strategy</span>
          <select id="tuneStrategy" name="strategy_id" class="select">${strategyOptions()}</select></label>
        <div class="field"><span>Candles</span>${intervalSeg('interval', '1h')}</div>
        <button type="submit" class="btn btn-primary">Run walk-forward test</button>
      </form>` : '<p class="body-s t2">Only the admin can tune strategies. Results below apply to everyone.</p>';
    return card('tuneCard', 'Tune a strategy',
      'Tries 20 stop and target settings on older data, then checks the winner on newer data it has never seen. Tuned settings are only offered when they beat the normal ones on that unseen data by more than luck would explain.',
      `${form}<div id="tuneResult" role="status" aria-live="polite" class="stack" style="margin-top: 16px"></div>
       <div style="margin-top: 16px">${overridesTable()}</div>`);
  }

  function renderTune(rep) {
    const box = document.getElementById('tuneResult');
    const good = rep.verdict === 'BETTER';
    box.innerHTML = `
      <div class="callout ${good ? 'up' : ''}">
        <h3>${good ? 'Tuned settings did better on unseen data' : 'Keep the normal settings'}</h3>
        <p class="t2" style="margin-top: 4px">${esc(rep.explain)}</p>
        <p class="mono" style="margin-top: 8px">Unseen data: tuned <span class="${rCls(rep.tuned_oos_avg_r)}">${rTxt(rep.tuned_oos_avg_r)}</span> over ${esc(rep.tuned_oos_trades)} trades,
          normal <span class="${rCls(rep.default_oos_avg_r)}">${rTxt(rep.default_oos_avg_r)}</span> over ${esc(rep.default_oos_trades)} trades. Needed gain ${rTxt(rep.needed_gain_r)}</p>
        <p class="small t3 mono" style="margin-top: 4px">${esc(rep.symbol)} ${esc(rep.interval)}, ${esc(rep.bars)} candles, ${esc(rep.from)} to ${esc(rep.to)}, costs ${esc(rep.cost_pct)}%</p>
      </div>
      <div class="table-wrap" tabindex="0" role="region" aria-labelledby="foldCap"><table class="table stackable">
        <caption id="foldCap">Each step picks on older data, then trades the next part</caption>
        <thead><tr><th scope="col">Step</th><th scope="col" class="num">Picked target and stop</th><th scope="col" class="num">On older data</th><th scope="col" class="num">On the next part</th><th scope="col" class="num">Normal on the next part</th></tr></thead><tbody>
        ${rep.folds.map(f => `<tr><th scope="row">${esc(f.fold)} <span class="t3">to ${esc(f.test_until)}</span></th>
          <td class="num" data-label="Picked">${esc(f.chosen.rr_ratio)}R · ${esc(f.chosen.atr_multiplier)} ATR</td>
          <td class="num" data-label="On older data">${rTxt(f.in_sample_avg_r)} <span class="t3">${esc(f.in_sample_trades)}</span></td>
          <td class="num ${rCls(f.oos_avg_r)}" data-label="On the next part">${rTxt(f.oos_avg_r)} <span class="t3">${esc(f.oos_trades)}</span></td>
          <td class="num ${rCls(f.default_oos_avg_r)}" data-label="Normal on the next part">${rTxt(f.default_oos_avg_r)} <span class="t3">${esc(f.default_oos_trades)}</span></td></tr>`).join('')}
        </tbody></table></div>
      ${good && isAdmin() ? `<div><button type="button" class="btn btn-primary" data-act="apply-tune" data-symbol="${esc(rep.symbol)}" data-strategy="${esc(rep.strategy_id)}" data-interval="${esc(rep.interval)}">Use target ${esc(rep.recommended_params.rr_ratio)}R and stop ${esc(rep.recommended_params.atr_multiplier)} ATR on ${esc(rep.symbol)}</button></div>` : ''}`;
  }

  function condRow(side, cond = {}) {
    const id = `c${++rowSeq}`;
    const name = cond.if || 'ema_cross_up';
    const params = (lab.conditions || {})[name] || {};
    return `<div class="cond-row" data-side="${side}">
      <label class="field" style="flex: 1 1 240px"><span class="small">Condition</span>
        <select id="${id}-if" data-field="if" class="select">${Object.keys(COND_TEXT).map(k => `<option value="${k}" ${k === name ? 'selected' : ''}>${esc(COND_TEXT[k])}</option>`).join('')}</select></label>
      ${Object.entries(params).map(([p, [lo, hi, def]]) => `<label class="field"><span class="small">${esc(PARAM_TEXT[p] || p)}</span>
        <input id="${id}-${p}" data-field="${p}" type="number" min="${lo}" max="${hi}" step="${Number.isInteger(def) ? 1 : 0.1}" value="${esc(cond[p] ?? def)}" required class="input input-num"></label>`).join('')}
      <button type="button" class="icon-btn" data-act="remove-cond" aria-label="Remove this condition" title="Remove">${ic('x')}</button>
    </div>`;
  }

  function customCard() {
    const list = (lab.custom || []).length ? `<ul class="stack" style="list-style: none; margin: 0 0 16px; padding: 0; gap: 8px">${lab.custom.map(s => `<li class="inset spread" style="align-items: flex-start">
        <div><h3>${esc(s.name)}</h3><p class="body-s t2">${esc(s.description)}</p>
        <p class="small t3 mono" style="margin-top: 2px">Target ${esc(s.rr_ratio)}R, stop ${esc(s.atr_multiplier)} ATR</p></div>
        ${isAdmin() ? `<button type="button" class="btn btn-sm btn-quiet" data-act="delete-custom" data-id="${esc(s.id)}">Delete</button>` : ''}</li>`).join('')}</ul>`
      : '<p class="body-s t2" style="margin-bottom: 16px">No strategies of your own yet.</p>';
    const builder = isAdmin() ? `
      <form id="customForm" class="stack" aria-labelledby="customCard-h" novalidate>
        <label class="field" style="max-width: 320px"><span>Name, 1 to 40 characters</span>
          <input id="cName" name="name" required maxlength="40" class="input" autocomplete="off"></label>
        <fieldset class="settings-group stack" style="gap: 8px"><legend><span class="side buy">Buy</span> when all of these are true</legend>
          <div class="stack" style="gap: 8px" data-rows="long">${condRow('long', { if: 'ema_cross_up' })}</div>
          <div><button type="button" class="btn btn-sm btn-quiet" data-act="add-cond" data-side="long">${ic('plus')}Add buy condition</button></div></fieldset>
        <fieldset class="settings-group stack" style="gap: 8px"><legend><span class="side sell">Sell</span> when all of these are true</legend>
          <div class="stack" style="gap: 8px" data-rows="short">${condRow('short', { if: 'ema_cross_down' })}</div>
          <div><button type="button" class="btn btn-sm btn-quiet" data-act="add-cond" data-side="short">${ic('plus')}Add sell condition</button></div></fieldset>
        <div class="form-row">
          <label class="field"><span>Target, R (0.5 to 10)</span><input id="cRR" name="rr_ratio" type="number" min="0.5" max="10" step="0.1" value="2" required class="input input-num" style="width: 120px"></label>
          <label class="field"><span>Stop, ATR (0.5 to 5)</span><input id="cATR" name="atr_multiplier" type="number" min="0.5" max="5" step="0.1" value="1.5" required class="input input-num" style="width: 120px"></label>
          <label class="field"><span>Test on market</span><input id="cSymbol" name="symbol" list="rute-symbols" value="EURUSD=X" maxlength="20" autocomplete="off" autocapitalize="none" spellcheck="false" class="input mono" style="width: 160px"></label>
          <button type="button" class="btn" data-act="test-custom">Backtest it</button>
          <button type="submit" class="btn btn-primary">Save strategy</button>
        </div>
        <p class="body-s t3">A signal fires on the candle where all conditions first become true. Saved strategies join every scan and must prove themselves like the built-in ones: 20 or more past trades, positive after costs.</p>
      </form>
      <div id="customResult" role="status" aria-live="polite" style="margin-top: 12px"></div>` : '';
    return card('customCard', 'Your own strategies', '', list + builder);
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
    const [c, verdict] = b.proven ? (b.avg_r > 0 ? ['up', 'Proven with a positive edge'] : ['down', 'Proven, but it lost money after costs']) : ['warn', `Not proven yet: ${b.total_trades} of 20 trades`];
    document.getElementById('customResult').innerHTML = `<div class="callout ${c}">
      <h3>${esc(res.symbol)} ${esc(res.interval)}: ${esc(verdict)}</h3>
      <p class="mono" style="margin-top: 4px">${esc(b.total_trades)} trades, win rate ${esc(b.win_rate)}%, average <span class="${rCls(b.avg_r)}">${rTxt(b.avg_r)}</span>, total ${rTxt(b.total_r)}, worst run ${esc(b.max_drawdown_r)}R. Now: ${esc(String(res.signal || '').toLowerCase())}</p>
      <p class="t2" style="margin-top: 4px">${esc(res.description)}</p></div>`;
  }

  async function loadLab() {
    const box = document.getElementById('labTools');
    if (!box) return;
    try {
      [lab] = await Promise.all([api('/api/strategies'), ensureSymbolList()]);
      box.innerHTML = tuneCard() + customCard();
    } catch (e) { box.innerHTML = errHtml(e); }
  }
  RUTE.insights.loadLab = loadLab;

  document.addEventListener('submit', async (e) => {
    const form = e.target;
    if (form.id === 'tuneForm') {
      e.preventDefault();
      if (!form.reportValidity()) return;
      const out = document.getElementById('tuneResult');
      const submit = form.querySelector('[type=submit]');
      submit.disabled = true;
      out.innerHTML = '<p class="body-s t2">Testing 20 settings across 4 steps. This takes a little while</p>';
      try {
        renderTune(await api('/api/admin/tune', { method: 'POST', body: { symbol: form.symbol.value.trim(), strategy_id: form.strategy_id.value, interval: form.interval.value } }));
      } catch (err) { out.innerHTML = errHtml(err); }
      finally { submit.disabled = false; }
    }
    if (form.id === 'customForm') {
      e.preventDefault();
      if (!form.reportValidity()) return;
      try { const s = await api('/api/admin/custom-strategies', { method: 'POST', body: { spec: readSpec(form) } }); toast(`Saved ${s.name}. It joins the next scan`); loadLab(); }
      catch (err) { document.getElementById('customResult').innerHTML = errHtml(err); }
    }
  });

  document.addEventListener('click', async (e) => {
    const el = e.target.closest('[data-act]');
    if (!el) return;
    const act = el.dataset.act;
    if (act === 'add-cond') {
      const rows = el.closest('fieldset').querySelector('[data-rows]');
      if (rows.children.length >= 6) { toast('Up to 6 conditions per side'); return; }
      rows.insertAdjacentHTML('beforeend', condRow(el.dataset.side));
      rows.lastElementChild.querySelector('select').focus();
    } else if (act === 'remove-cond') {
      const rows = el.closest('[data-rows]');
      if (rows && rows.children.length <= 1) { toast('Each side needs at least one condition'); return; }
      el.closest('.cond-row').remove();
    } else if (act === 'test-custom') {
      const form = el.closest('form');
      if (!form.reportValidity()) return;
      const out = document.getElementById('customResult');
      out.innerHTML = '<p class="body-s t2">Backtesting</p>';
      try { renderBacktest(await api('/api/admin/custom-strategies/test', { method: 'POST', body: { spec: readSpec(form), symbol: form.symbol.value.trim() || 'EURUSD=X' } })); }
      catch (err) { out.innerHTML = errHtml(err); }
    } else if (act === 'delete-custom') {
      if (!confirm('Delete this strategy? It stops appearing in scans.')) return;
      try { await api(`/api/admin/custom-strategies/${encodeURIComponent(el.dataset.id)}`, { method: 'DELETE' }); loadLab(); }
      catch (err) { toast(err.message); }
    } else if (act === 'apply-tune') {
      el.disabled = true;
      try { await api('/api/admin/tune/apply', { method: 'POST', body: { symbol: el.dataset.symbol, strategy_id: el.dataset.strategy, interval: el.dataset.interval } }); toast('Tuned settings saved. Used from the next scan'); loadLab(); }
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
  // TradingView Lightweight Charts 5.4.0 (Apache 2.0), shipped with RUTE so charts work offline.
  const LWC_URL = '/vendor/lightweight-charts-5.4.0.js';
  const LWC_SRI = 'sha384-oqMcaI4Wk8y8LxBb5ZeIshGgv++WObZxJFlX2Q4YR6G15wDLNptTLuNelkiGmQzX';
  const C = { text: '#7f868f', grid: 'rgba(226,232,240,0.05)', border: 'rgba(226,232,240,0.1)', up: '#52b78e', down: '#e3726f', entry: '#a7adb5', mine: '#e6e8eb', accent: '#e2a84b' };
  const chartBase = (timeVisible) => ({
    autoSize: true,
    layout: { background: { type: 'solid', color: 'transparent' }, textColor: C.text, fontFamily: '"IBM Plex Mono", ui-monospace, monospace', fontSize: 11 },
    grid: { vertLines: { color: C.grid }, horzLines: { color: C.grid } },
    rightPriceScale: { borderColor: C.border },
    // Times in your own time zone (the library works in UTC).
    localization: {
      timeFormatter: (t) => new Date(t * 1000).toLocaleString([], timeVisible
        ? { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }
        : { day: 'numeric', month: 'short', year: 'numeric' }),
    },
    timeScale: {
      borderColor: C.border, timeVisible,
      tickMarkFormatter: (t, type) => {
        const d = new Date(t * 1000);
        if (type === 0) return String(d.getFullYear());
        if (type === 1) return d.toLocaleString([], { month: 'short' });
        if (type === 2) return String(d.getDate());
        return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      },
    },
    crosshair: { vertLine: { color: C.text, labelBackgroundColor: '#22252a' }, horzLine: { color: C.text, labelBackgroundColor: '#22252a' } },
  });
  let lwcPromise = null;
  function loadChartLib() {
    if (window.LightweightCharts) return Promise.resolve();
    if (!lwcPromise) {
      lwcPromise = new Promise((resolve, reject) => {
        const s = document.createElement('script');
        s.src = LWC_URL;
        s.integrity = LWC_SRI;          // refuses a changed or damaged file
        s.onload = resolve;
        s.onerror = () => { lwcPromise = null; reject(new Error('The chart library did not load. Refresh the page')); };
        document.head.appendChild(s);
      });
    }
    return lwcPromise;
  }

  const charts = new WeakMap();
  async function drawChart(el, symbol, interval = '1h', lines = null) {
    if (!el || !symbol) return;
    if (!charts.get(el)) el.innerHTML = '<p class="muted-block">Loading chart</p>';
    const req = {};
    el._chartReq = req;
    try {
      const [data] = await Promise.all([api(`/api/chart/${encodeURIComponent(symbol)}?interval=${encodeURIComponent(interval)}`), loadChartLib()]);
      if (el._chartReq !== req) return;            // a newer chart was asked for meanwhile
      if (charts.get(el)) { charts.get(el).remove(); charts.delete(el); }
      el.innerHTML = '';
      if (!data.candles.length) { el.innerHTML = '<p class="muted-block">No price history for this market</p>'; return; }
      const L = window.LightweightCharts;
      const chart = L.createChart(el, chartBase(interval !== '1d'));
      // Enough decimals for the market: 1.08452 for forex, 0.1258 for cheap coins, 4321.50 for indices.
      const last = data.candles[data.candles.length - 1].close;
      const precision = last < 0.01 ? Math.min(12, Math.ceil(-Math.log10(Math.max(last, 1e-12))) + 4) : last < 10 ? 5 : last < 1000 ? 3 : 2;
      const series = chart.addSeries(L.CandlestickSeries, {
        upColor: C.up, downColor: C.down, borderVisible: false, wickUpColor: C.up, wickDownColor: C.down,
        priceFormat: { type: 'price', precision, minMove: 1 / 10 ** precision },
      });
      series.setData(data.candles);
      const line = (price, color, title, style = 2) => {
        if (price === null || price === undefined || isNaN(price)) return;
        series.createPriceLine({ price: Number(price), color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title });
      };
      const s = lines || data.setup;
      if (s) { line(s.entry, C.entry, 'Entry'); line(s.sl, C.down, 'Stop'); line(s.tp1, C.up, 'Target'); }
      (data.positions || []).forEach(p => { line(p.entry, C.mine, 'Your entry', 0); line(p.sl, C.down, 'Your stop', 0); line(p.tp, C.up, 'Your target', 0); });
      if ((data.markers || []).length) L.createSeriesMarkers(series, data.markers);
      // Show the latest ~120 candles, like TradingView; scroll or pinch to see the rest.
      const n = data.candles.length;
      const frame = () => {
        if (n > 120) chart.timeScale().setVisibleLogicalRange({ from: n - 120, to: n + 3 });
        else chart.timeScale().fitContent();
      };
      // Drawn while its page is hidden, the chart has no width yet and the range comes out squeezed:
      // wait until it is on screen.
      if (el.clientWidth > 0) frame();
      else {
        const ro = new ResizeObserver(() => { if (el.clientWidth > 0) { ro.disconnect(); requestAnimationFrame(frame); } });
        ro.observe(el);
      }
      charts.set(el, chart);
      el._live = { series, symbol, interval, lastTime: data.candles[n - 1].time, lastClose: last, precision };
      el.setAttribute('aria-label', `${symbol} ${interval} candles${s ? `, entry ${s.entry}, stop ${s.sl}, target ${s.tp1}` : ''}`);
    } catch (e) {
      if (el._chartReq === req) el.innerHTML = `<div style="padding: 16px">${errHtml(e)}</div>`;
    }
  }
  RUTE.insights.drawChart = drawChart;

  // Chart in the Analysis view for the market picked with Analyze or a chip.
  // Its candle size is its own (1m to 1D, like TradingView); the scan keeps 15m, 1h, 4h or daily.
  const TF_SECONDS = { '1m': 60, '5m': 300, '15m': 900, '30m': 1800, '1h': 3600, '2h': 7200, '4h': 14400, '1d': 86400 };
  const TF_WORDS = { '1m': '1 minute', '5m': '5 minute', '15m': '15 minute', '30m': '30 minute', '1h': '1 hour', '2h': '2 hour', '4h': '4 hour', '1d': 'daily' };
  let chartTf = TF_SECONDS[localStorage.getItem('rute.chartTf')] ? localStorage.getItem('rute.chartTf') : (window.ruteInterval ? window.ruteInterval() : '1h');
  let chartSymbol = null;

  function markTf() {
    document.querySelectorAll('#chartTfs [data-tf]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tf === chartTf)));
  }
  function showLabChart(symbol) {
    const el = document.getElementById('analysisChart');
    if (!symbol || !el) return;
    chartSymbol = symbol;
    el._live = null;
    markTf();
    document.getElementById('chartTitle').textContent = `Price chart · ${TF_WORDS[chartTf]} candles`;
    setLive('<span class="t3">Loading candles</span>');
    drawChart(el, symbol, chartTf).then(() => { liveTick(); });
  }
  RUTE.insights.showLabChart = showLabChart;
  RUTE.insights.setChartTf = (tf, redraw = true) => {
    if (!TF_SECONDS[tf]) return;
    chartTf = tf;
    localStorage.setItem('rute.chartTf', tf);
    markTf();
    if (redraw && chartSymbol) showLabChart(chartSymbol);
  };
  document.getElementById('chartTfs')?.addEventListener('click', (e) => {
    const b = e.target.closest('[data-tf]');
    if (b && b.dataset.tf !== chartTf) RUTE.insights.setChartTf(b.dataset.tf);
  });

  // ---- Live candles: ask for the last 3 every 5 seconds and move the chart in place ----
  function setLive(html) { const p = document.getElementById('chartLive'); if (p) p.innerHTML = html; }
  function mmss(sec) {
    sec = Math.max(0, Math.floor(sec));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s2 = sec % 60;
    return (h ? `${h}:${String(m).padStart(2, '0')}` : String(m)) + ':' + String(s2).padStart(2, '0');
  }
  let liveFailures = 0;
  let liveBusy = false;
  function analysisVisible() {
    const v = document.getElementById('view-analysis');
    return v && !v.hidden && !document.hidden;
  }
  async function liveTick() {
    const el = document.getElementById('analysisChart');
    const live = el && el._live;
    if (!live || liveBusy || !analysisVisible()) return;
    liveBusy = true;
    try {
      const d = await api(`/api/chart/${encodeURIComponent(live.symbol)}/live?interval=${encodeURIComponent(live.interval)}`);
      if (el._live !== live) return;                 // the market or candle size changed meanwhile
      liveFailures = 0;
      const step = TF_SECONDS[live.interval];
      for (const c of d.candles || []) {
        if (c.time < live.lastTime) continue;        // older than the chart's last candle: already drawn
        if (c.time > live.lastTime + step * 3) { showLabChart(live.symbol); return; }   // missed candles: reload
        live.series.update(c);
        live.lastTime = c.time;
        live.lastClose = c.close;
      }
      const price = document.getElementById('anPrice');
      if (price && window.fmtPrice && document.getElementById('anSymbol')?.textContent === live.symbol) price.textContent = window.fmtPrice(live.lastClose);
      live.checkedAt = Date.now();
    } catch (e) {
      liveFailures += 1;
      if (liveFailures >= 2) setLive('<span class="warn">Live updates paused: no answer from the price feed. Trying again</span>');
    } finally {
      liveBusy = false;
    }
  }
  // Every second: the candle countdown. Every 5 seconds: new prices.
  let tickCount = 0;
  setInterval(() => {
    const el = document.getElementById('analysisChart');
    const live = el && el._live;
    if (!live || !analysisVisible()) return;
    tickCount += 1;
    if (tickCount % 5 === 0) liveTick();
    if (liveFailures >= 2) return;
    const step = TF_SECONDS[live.interval];
    const left = live.lastTime + step - Date.now() / 1000;
    if (left < -Math.max(step, 600)) {             // Yahoo can lag a few minutes; past that the market is shut
      setLive('<span class="t3">No new candles: this market is closed right now. It moves again when it opens</span>');
    } else if (live.interval === '1d') {
      setLive('<span class="dot up"></span> <span class="t2">Live, updates every 5 seconds</span>');
    } else {
      setLive(`<span class="dot up"></span> <span class="t2">Live · this candle closes in <span class="mono">${mmss(Math.max(0, left))}</span></span>`);
    }
  }, 1000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) liveTick(); });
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
  // Performance (Paper trading view)
  // =====================================================================
  let perfCurrency = localStorage.getItem('rute.perfCurrency') === 'NGN' ? 'NGN' : 'USD';
  let perfData = null;
  let perfChart = null;
  let perfKey = '';

  function amount(usd, rate) {
    if (usd === null || usd === undefined || isNaN(usd)) return '--';
    const ngn = perfCurrency === 'NGN' && rate;
    const v = ngn ? usd * rate : usd;
    const txt = Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: ngn ? 0 : 2, maximumFractionDigits: ngn ? 0 : 2 });
    return `${v < 0 ? '−' : ''}${ngn ? '₦' : '$'}${txt}`;
  }

  function groupTable(id, caption, rows, rate) {
    if (!rows.length) return '';
    return `<div class="table-wrap" tabindex="0" role="region" aria-labelledby="${id}"><table class="table stackable">
      <caption id="${id}">${esc(caption)}</caption>
      <thead><tr><th scope="col">Name</th><th scope="col" class="num">Trades</th><th scope="col" class="num">Win rate</th><th scope="col" class="num">Avg</th><th scope="col" class="num">Result</th></tr></thead><tbody>
      ${rows.map(g => `<tr><th scope="row">${esc(g.name)}</th>
        <td class="num" data-label="Trades">${esc(g.trades)}</td><td class="num" data-label="Win rate">${esc(g.win_rate)}%</td>
        <td class="num ${rCls(g.avg_r)}" data-label="Avg">${rTxt(g.avg_r)}</td><td class="num ${rCls(g.pnl)}" data-label="Result">${amount(g.pnl, rate)}</td></tr>`).join('')}
      </tbody></table></div>`;
  }

  function renderPerf() {
    const box = document.getElementById('perfContent');
    if (!box || !perfData) return;
    const d = perfData, t = d.totals, rate = d.ngn_rate;
    const stat = (label, val, c = '') => `<div class="stat" style="background: var(--surface-2)"><div class="stat-label">${label}</div><div class="stat-value ${c}">${val}</div></div>`;
    if (perfChart) { perfChart.remove(); perfChart = null; }
    box.innerHTML = `
      <div class="spread" style="margin-bottom: 16px">
        <div class="seg" role="radiogroup" aria-label="Show amounts in">
          <label><input type="radio" name="perfCcy" value="USD" ${perfCurrency === 'USD' ? 'checked' : ''}>Dollars</label>
          <label><input type="radio" name="perfCcy" value="NGN" ${perfCurrency === 'NGN' ? 'checked' : ''} ${rate ? '' : 'disabled'}>Naira</label>
        </div>
        <div class="row"><button type="button" class="btn btn-sm btn-quiet" data-act="perf-refresh">${ic('refresh')}Refresh</button>
          <a href="/api/performance/export.csv" download class="btn btn-sm">${ic('download')}Download CSV</a></div>
      </div>
      ${t.trades ? `
      <div class="stats" style="margin-bottom: 16px">
        ${stat('Closed trades', esc(t.trades))}
        ${stat('Win rate', `${esc(t.win_rate)}%`)}
        ${stat('Average', rTxt(t.avg_r), rCls(t.avg_r))}
        ${stat('Result', amount(t.total_pnl, rate), rCls(t.total_pnl))}
        ${stat('Profit factor', esc(t.profit_factor ?? '--'))}
        ${stat('Worst drop', `${esc(t.max_drawdown_pct)}%`, t.max_drawdown_pct > 0 ? 'down' : '')}
      </div>
      <div id="perfCurve" class="chart-box" style="height: 280px; margin-bottom: 16px" role="img" aria-label="Balance after each closed trade"></div>
      <div class="grid-side" style="grid-template-columns: repeat(auto-fit, minmax(300px, 1fr))">${groupTable('perfStratCap', 'By strategy', d.by_strategy, rate)}${groupTable('perfMktCap', 'By market type', d.by_market, rate)}</div>`
      : '<p class="body-s t2">No closed paper trades yet. Results show here after your first trade closes.</p>'}
      <p class="small t3" style="margin-top: 16px">${rate ? `Naira amounts use today's rate, ₦${rate.toLocaleString('en-US')} per $1, for every trade, not the rate on the day of each trade.` : 'The Naira rate is not available right now.'} Paper money only.</p>`;
    if (t.trades) drawCurve(d.equity_curve, rate);
  }

  async function drawCurve(points, rate) {
    const el = document.getElementById('perfCurve');
    if (!el) return;
    try {
      await loadChartLib();
      if (perfChart) { perfChart.remove(); perfChart = null; }
      const L = window.LightweightCharts;
      const opts = chartBase(true);
      opts.grid.vertLines = { visible: false };
      perfChart = L.createChart(el, opts);
      const mult = perfCurrency === 'NGN' && rate ? rate : 1;
      const area = perfChart.addSeries(L.AreaSeries, {
        lineColor: C.accent, topColor: 'rgba(226,168,75,0.16)', bottomColor: 'rgba(226,168,75,0)', lineWidth: 2,
        priceFormat: { type: 'price', precision: mult > 1 ? 0 : 2, minMove: mult > 1 ? 1 : 0.01 },
      });
      area.setData(points.map(p => ({ time: p.time, value: p.equity * mult })));
      area.createPriceLine({ price: points[0].equity * mult, color: C.text, lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: 'Start' });
      perfChart.timeScale().fitContent();
    } catch (e) { el.innerHTML = errHtml(e); }
  }

  async function loadPerf(force = false) {
    const box = document.getElementById('perfContent');
    if (!box) return;
    try {
      const d = await api('/api/performance');
      const key = JSON.stringify([d.totals, (d.equity_curve || []).length, d.ngn_rate]);
      if (!force && key === perfKey && perfData) return;   // nothing changed: keep the chart as it is
      perfKey = key;
      perfData = d;
      renderPerf();
    } catch (e) { box.innerHTML = errHtml(e); }
  }
  RUTE.insights.loadPerf = loadPerf;

  document.addEventListener('change', (e) => {
    if (e.target.name === 'perfCcy') {
      perfCurrency = e.target.value;
      localStorage.setItem('rute.perfCurrency', perfCurrency);
      renderPerf();
    }
  });
  document.addEventListener('click', (e) => {
    if (e.target.closest('[data-act="perf-refresh"]')) loadPerf(true);
  });

  // =====================================================================
  // Watchlist (star) and blacklist (hide)
  // =====================================================================
  let myLists = { watchlist: [], blacklist: [] };
  let lastScan = null;

  async function changeList(list, symbol, on) {
    try {
      myLists = await api('/api/lists', { method: 'POST', body: { list, symbol, on } });
      if (list === 'blacklist' && on) showToast(`${symbol} hidden. It is not shown or traded`);
      renderListsBar(lastScan);
      if (typeof window.triggerScan === 'function') await window.triggerScan();
    } catch (e) { showToast(e.message); }
  }

  function renderListsBar(scan) {
    lastScan = scan || lastScan;
    const bar = document.getElementById('listsBar');
    if (!bar) return;
    const hidden = myLists.blacklist;
    const starred = myLists.watchlist;
    const chip = (sym, list) => `<li><span class="chip" style="cursor: default; padding-right: 2px">
        <span class="mono">${esc(sym)}</span>
        <button type="button" class="icon-btn" style="width: 24px; height: 24px" data-act="list-remove" data-list="${list}" data-symbol="${esc(sym)}" aria-label="${list === 'blacklist' ? 'Show' : 'Unstar'} ${esc(sym)}">${ic('x')}</button></span></li>`;
    const group = (title, items, list) => `<div><p class="small t3" style="margin-bottom: 8px">${title}</p><ul class="row" style="list-style: none; margin: 0; padding: 0; gap: 6px">${items.map(s => chip(s, list)).join('')}</ul></div>`;
    const hiddenNow = lastScan && lastScan.hidden_count ? `<p class="small t3">${lastScan.hidden_count} setup${lastScan.hidden_count === 1 ? '' : 's'} hidden in this scan</p>` : '';
    bar.innerHTML = `<div class="card-head" style="margin-bottom: 12px"><h2 id="listsTitle">Your lists</h2></div>
      ${!hidden.length && !starred.length
        ? '<p class="body-s t2">Star a setup to keep it at the top. Hide a market to stop seeing and trading it.</p>'
        : `<div class="stack" style="gap: 16px">${starred.length ? group('Starred, shown first', starred, 'watchlist') : ''}${hidden.length ? group('Hidden, not shown or traded', hidden, 'blacklist') : ''}${hiddenNow}</div>`}`;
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

  api('/api/lists').then(l => { myLists = l; renderListsBar(null); }).catch(() => renderListsBar(null));

  // Load the lab when its view opens.
  const origSwitch = window.switchTab;
  window.switchTab = function (tab, opts) {
    origSwitch(tab, opts);
    if (tab === 'lab') loadLab();
  };
})();
