/* eslint-disable @typescript-eslint/no-explicit-any */
import { useCallback, useEffect, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import QRCode from 'qrcode';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid } from '@astryxdesign/core/Grid';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { Link } from '@astryxdesign/core/Link';
import { Button } from '@astryxdesign/core/Button';
import { Icon } from '@astryxdesign/core/Icon';
import { Divider } from '@astryxdesign/core/Divider';
import { Banner } from '@astryxdesign/core/Banner';
import { NumberInput } from '@astryxdesign/core/NumberInput';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Switch } from '@astryxdesign/core/Switch';
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput';
import { RadioList, RadioListItem } from '@astryxdesign/core/RadioList';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { ProgressBar } from '@astryxdesign/core/ProgressBar';
import { List, ListItem } from '@astryxdesign/core/List';
import { AlertDialog } from '@astryxdesign/core/AlertDialog';
import { PlusIcon } from '@heroicons/react/24/outline';
import { useRute } from '../app/rute';
import { api, del, errorText, post } from '../lib/api';
import { fmtR } from '../lib/format';
import { PageHead, Panel } from '../components/bits';

// [key, label, kind, min, max, step]
type Row = [string, string, 'number' | 'switch' | 'text', number?, number?, number?];
const GROUPS: [string, Row[]][] = [
  ['Each trade', [
    ['risk_pct', 'Risk per trade, % of balance', 'number', 0.05, 5, 0.05],
    ['max_open_positions', 'Most open trades at once', 'number', 1, 50, 1],
    ['max_same_currency', 'Warn when this many trades share one currency or coin', 'number', 1, 20, 1],
    ['max_entry_drift_r', 'Block when price has run this many R past the entry', 'number', 0.1, 2, 0.1],
  ]],
  ['Protections', [
    ['daily_loss_limit_pct', 'Daily loss limit, %', 'number', 0.5, 20, 0.5],
    ['loss_streak_limit', 'Pause after this many losses in a row (0 is off)', 'number', 0, 20, 1],
    ['loss_streak_pause_hours', 'Pause length, hours', 'number', 1, 168, 1],
    ['symbol_cooldown_hours', 'Wait after a loss on a market, hours (0 is off)', 'number', 0, 72, 0.5],
    ['max_drawdown_pct', 'Stop at this % below the best balance (0 is off)', 'number', 0, 90, 1],
    ['kill_switch', 'Kill switch: block all new trades', 'switch'],
  ]],
  ['Exits', [
    ['breakeven_at_r', 'Move the stop to entry at this R (0 is off)', 'number', 0, 5, 0.1],
    ['trailing_enabled', 'Trailing stop', 'switch'],
    ['trailing_start_r', 'Trailing starts at, R', 'number', 0.5, 10, 0.1],
    ['trailing_distance_r', 'Trailing distance, R', 'number', 0.2, 5, 0.1],
  ]],
  ['Auto mode', [
    ['auto_mode', 'Auto mode: take clean, proven setups for me', 'switch'],
    ['auto_min_score', 'Lowest score auto mode takes', 'number', -100, 1000, 1],
    ['auto_max_trades_per_day', 'Most auto trades per day', 'number', 0, 50, 1],
    ['auto_require_brain', 'Only when the brain says take it', 'switch'],
  ]],
  ['Alerts', [
    ['telegram_chat_id', 'Telegram chat id', 'text'],
    ['brief_hour_utc', 'Daily Telegram brief at this hour, UTC (Lagos is UTC+1, −1 is off)', 'number', -1, 23, 1],
  ]],
];
const MARKETS: [string, string][] = [['crypto', 'Crypto'], ['forex', 'Forex'], ['stock', 'Stocks'], ['index', 'Indices'], ['commodity', 'Commodities']];
const FIELD_LABELS: Record<string, string> = { key_id: 'API key id', secret: 'Secret key', api_key: 'API key', login: 'Account number', password: 'Password', server: 'Server' };
const same = (a: unknown, b: unknown) => JSON.stringify(Array.isArray(a) ? [...a].sort() : a) === JSON.stringify(Array.isArray(b) ? [...b].sort() : b);

/** Risk settings. Saves only the fields you changed, so an older copy of the form can never undo
 *  a change made elsewhere, such as /pause from Telegram turning the kill switch on. */
function RiskSettings({ version, onSaved }: { version: number; onSaved: () => void }) {
  const { notify } = useRute();
  const [loaded, setLoaded] = useState<any | null>(null);
  const [form, setForm] = useState<any | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => { api('/api/settings').then((s) => { setLoaded(s); setForm(s); }).catch((e) => notify(errorText(e))); }, [version, notify]);
  if (!form) return <Text color="secondary">Loading</Text>;

  const set = (k: string, v: unknown) => setForm((f: any) => ({ ...f, [k]: v }));
  const keys = [...GROUPS.flatMap(([, rows]) => rows.map((r) => r[0])), 'allowed_markets'];
  const changes = Object.fromEntries(keys.filter((k) => !same(form[k], loaded[k])).map((k) => [k, form[k]]));
  const dirty = Object.keys(changes).length > 0;

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!dirty) { notify('Nothing changed'); return; }
    setSaving(true);
    try {
      const saved = await post('/api/settings', { changes });
      setLoaded(saved);
      setForm(saved);
      notify('Settings saved');
      onSaved();
    } catch (err) {
      notify(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  const field = ([k, label, kind, min, max, step]: Row): ReactNode => {
    if (kind === 'switch') return <Switch key={k} label={label} value={!!form[k]} onChange={(v) => set(k, v)} labelSpacing="spread" width="100%" />;
    if (kind === 'text') {
      return <TextInput key={k} label={label} value={String(form[k] ?? '')} onChange={(v) => set(k, v.trim())} inputMode="numeric"
        hasSpellCheck={false} autoComplete="off" />;
    }
    return <NumberInput key={k} label={label} value={form[k] ?? null} onChange={(v) => set(k, v)} min={min} max={max} step={step}
      isIntegerOnly={Number.isInteger(step)} />;
  };

  return (
    <form onSubmit={save} noValidate>
      <VStack gap={5}>
        {GROUPS.map(([title, rows]) => (
          <VStack key={title} gap={3}>
            <Text weight="semibold">{title}</Text>
            <Grid columns={{ minWidth: 260, max: 2, repeat: 'fit' }} gap={3}>{rows.map(field)}</Grid>
          </VStack>
        ))}
        <VStack gap={2}>
          <Text weight="semibold">Markets you trade</Text>
          <HStack gap={4} wrap="wrap">
            {MARKETS.map(([m, label]) => (
              <CheckboxInput key={m} label={label} value={(form.allowed_markets || []).includes(m)}
                onChange={(on) => set('allowed_markets', on ? [...(form.allowed_markets || []), m] : (form.allowed_markets || []).filter((x: string) => x !== m))} />
            ))}
          </HStack>
        </VStack>
        <HStack gap={3} vAlign="center">
          <Button type="submit" variant="primary" label="Save settings" isLoading={saving} />
          {dirty ? <Text type="supporting" color="secondary">{Object.keys(changes).length} unsaved change{Object.keys(changes).length === 1 ? '' : 's'}</Text> : null}
        </HStack>
      </VStack>
    </form>
  );
}

function KeysForm({ b, onSaved }: { b: any; onSaved: () => void }) {
  const { notify } = useRute();
  const [vals, setVals] = useState<Record<string, string>>({});
  const save = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await post(`/api/brokers/${encodeURIComponent(b.name)}/keys`, { keys: vals });
      setVals({});
      notify('Keys saved, encrypted');
      onSaved();
    } catch (err) { notify(errorText(err)); }
  };
  return (
    <form onSubmit={save} noValidate>
      <VStack gap={2}>
        <HStack gap={2} wrap="wrap" vAlign="end">
          {b.key_fields.map((f: string) => (
            <TextInput key={f} label={FIELD_LABELS[f] || f} size="sm" value={vals[f] || ''} onChange={(v) => setVals((x) => ({ ...x, [f]: v }))}
              type={f === 'secret' || f === 'password' ? 'password' : 'text'} autoComplete="off" hasSpellCheck={false} width={200} />
          ))}
          <Button type="submit" size="sm" label="Save keys" />
        </HStack>
        {b.signup ? <Text type="supporting" color="secondary">No keys yet? <Link href={b.signup} isExternalLink>Get free practice keys</Link></Text> : null}
      </VStack>
    </form>
  );
}

function Brokers({ version, onChange }: { version: number; onChange: () => void }) {
  const { notify, user } = useRute();
  const [d, setD] = useState<any | null>(null);
  const [s, setS] = useState<any | null>(null);
  const [kill, setKill] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const [token, setToken] = useState('');

  const load = useCallback(async () => {
    try {
      const [b, st] = await Promise.all([api('/api/brokers'), api('/api/settings')]);
      setD(b); setS(st);
    } catch (e) { notify(errorText(e)); }
  }, [notify]);
  useEffect(() => { void load(); }, [load, version]);
  if (!d || !s) return <Text color="secondary">Loading</Text>;

  const setBroker = async (name: string) => {
    try { await post('/api/settings', { changes: { default_broker: name } }); notify(`New trades go to ${name.replace(/_/g, ' ')}`); await load(); onChange(); }
    catch (e) { notify(errorText(e)); }
  };
  const test = async (name: string) => {
    try {
      const r: any = await post(`/api/brokers/${encodeURIComponent(name)}/test`);
      notify('Connected: ' + Object.entries(r.account || {}).map(([k, v]) => `${k} ${v}`).join(', '));
    } catch (e) { notify(errorText(e)); }
  };
  const removeKeys = async () => {
    if (!removing) return;
    try {
      await del(`/api/brokers/${encodeURIComponent(removing)}/keys`);
      await post('/api/settings', { changes: { default_broker: 'paper' } });
      setRemoving(null);
      await load(); onChange();
    } catch (e) { notify(errorText(e)); }
  };
  const killAll = async () => {
    try {
      const r: any = await post('/api/killswitch', { on: true, close_all: true });
      notify(`Kill switch on. Closed ${r.closed} trade${r.closed === 1 ? '' : 's'}` + (r.failed.length ? `. Could not close ${r.failed.join(', ')}` : ''));
      setKill(false);
      await load(); onChange();
    } catch (e) { notify(errorText(e)); }
  };
  const unkill = async () => {
    try { await post('/api/killswitch', { on: false }); notify('Kill switch off'); await load(); onChange(); }
    catch (e) { notify(errorText(e)); }
  };
  const testAlert = async () => {
    try { await post('/api/notify/test'); notify('Test alert sent'); } catch (e) { notify(errorText(e)); }
  };
  const saveToken = async (e: FormEvent) => {
    e.preventDefault();
    try { const r: any = await post('/api/admin/telegram', { token }); setToken(''); notify(r.configured ? 'Bot token saved, encrypted' : 'Bot token removed'); }
    catch (err) { notify(errorText(err)); }
  };

  return (
    <VStack gap={5}>
      <RadioList label="Send new trades to" value={s.default_broker || 'paper'} onChange={setBroker}>
        {d.brokers.map((b: any) => (
          <RadioListItem key={b.name} value={b.name} isDisabled={b.key_fields.length > 0 && !b.has_keys}
            label={<Text weight="medium">{b.label}</Text>}
            description={<Text type="supporting" color="secondary">{b.markets.join(', ')}{b.key_fields.length ? '' : ' · no keys needed, $10,000 of practice money'}</Text>} />
        ))}
      </RadioList>
      <VStack gap={3}>
        {d.brokers.filter((b: any) => b.key_fields.length).map((b: any) => (
          <Card key={b.name} variant="muted">
            <VStack gap={2}>
              <HStack gap={2} hAlign="between" vAlign="center" wrap="wrap">
                <Text weight="medium">{b.label}</Text>
                {b.has_keys ? (
                  <HStack gap={2} vAlign="center">
                    <StatusDot variant="success" label="Keys saved" />
                    <Text type="supporting" color="secondary">Keys saved {b.hint || ''}</Text>
                    <Button size="sm" label="Test connection" onClick={() => void test(b.name)} />
                    <Button size="sm" variant="ghost" label="Remove keys" onClick={() => setRemoving(b.name)} />
                  </HStack>
                ) : null}
              </HStack>
              {b.has_keys ? null : <KeysForm b={b} onSaved={() => void load()} />}
            </VStack>
          </Card>
        ))}
        <Text type="supporting" color="secondary">Keys are stored encrypted on this laptop and never sent back to the browser.</Text>
      </VStack>
      <Divider />
      <VStack gap={3}>
        <Heading level={4}>Safety and alerts</Heading>
        {s.kill_switch ? <Banner status="error" title="The kill switch is on" description="No new trades can be opened." /> : null}
        <HStack gap={2} wrap="wrap">
          {s.kill_switch
            ? <Button label="Turn the kill switch off" onClick={() => void unkill()} />
            : <Button label="Kill switch: close everything" variant="destructive" onClick={() => setKill(true)} />}
          <Button label="Send a test Telegram alert" variant="ghost" onClick={() => void testAlert()} />
        </HStack>
        {user?.is_admin ? (
          <form onSubmit={saveToken} noValidate>
            <HStack gap={2} vAlign="end" wrap="wrap">
              <TextInput label="Telegram bot token from @BotFather" type="password" value={token} onChange={setToken} autoComplete="off" width={320}
                description="Leave empty and save to remove the token" />
              <Button type="submit" label="Save bot token" />
            </HStack>
          </form>
        ) : null}
      </VStack>
      <AlertDialog isOpen={kill} onOpenChange={setKill} title="Turn the kill switch on?"
        description="Blocks all new trades, switches off auto mode and closes every open trade now at the current price."
        actionLabel="Close everything" onAction={killAll} />
      <AlertDialog isOpen={!!removing} onOpenChange={(o) => { if (!o) setRemoving(null); }} title="Remove the saved keys?"
        description="New trades go back to the built-in paper account." actionLabel="Remove keys" onAction={removeKeys} />
    </VStack>
  );
}

function Brain() {
  const { notify, user } = useRute();
  const [b, setB] = useState<any | null>(null);
  const [training, setTraining] = useState(false);
  const load = useCallback(() => api('/api/brain').then(setB).catch((e) => notify(errorText(e))), [notify]);
  useEffect(() => { void load(); }, [load]);
  if (!b) return <Text color="secondary">Loading</Text>;
  const [dot, label] = ({
    active: ['success', 'On'],
    not_enough_data: ['neutral', 'Learning, not enough data yet'],
    no_better_than_baseline: ['neutral', 'Off: it did not beat taking every setup'],
    not_trained: ['neutral', 'Not trained yet'],
  } as Record<string, [string, string]>)[b.status] || ['neutral', b.status];
  const train = async () => {
    setTraining(true);
    try { const r: any = await post('/api/admin/brain/train'); notify(r.message || r.status); await load(); }
    catch (e) { notify(errorText(e)); } finally { setTraining(false); }
  };
  return (
    <VStack gap={3}>
      <HStack gap={2} vAlign="center"><StatusDot variant={dot as any} label={label} /><Text weight="medium">{label}</Text></HStack>
      <Text type="supporting" color="secondary">{b.message || 'Trains daily from the journal. Needs 300 closed setups.'}</Text>
      {b.samples !== undefined ? (
        <ProgressBar label={`${b.samples} of ${b.min_samples} closed setups`} value={Math.min(b.samples, b.min_samples)} max={b.min_samples} hasValueLabel
          formatValueLabel={(v, m) => `${v} of ${m}`} />
      ) : null}
      {b.baseline_avg_r !== undefined ? (
        <Text type="supporting" color="secondary">Unseen data: brain {fmtR(b.brain_avg_r)}, taking every setup {fmtR(b.baseline_avg_r)}</Text>
      ) : null}
      {user?.is_admin ? <Button size="sm" label="Retrain now" isLoading={training} onClick={() => void train()} /> : null}
    </VStack>
  );
}

function Phone() {
  const { notify, user } = useRute();
  const [lan, setLan] = useState('');
  const [tunnel, setTunnel] = useState<any | null>(null);
  const [qr, setQr] = useState('');
  const [busy, setBusy] = useState(false);
  const url = tunnel?.url || lan;

  const checkTunnel = useCallback(() => api('/api/tunnel/status').then(setTunnel).catch(() => undefined), []);
  useEffect(() => {
    api('/api/network-info').then((d) => setLan(d.mobile_url)).catch(() => undefined);
    if (user?.is_admin) void checkTunnel();
  }, [user, checkTunnel]);
  useEffect(() => {
    if (!url) return;
    QRCode.toDataURL(url, { margin: 1, width: 176, errorCorrectionLevel: 'M' }).then(setQr).catch(() => setQr(''));
  }, [url]);

  const toggle = async () => {
    setBusy(true);
    try {
      await post(tunnel?.status === 'running' ? '/api/tunnel/stop' : '/api/tunnel/start');
      for (let i = 0; i < 15; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        const t = await api('/api/tunnel/status');
        setTunnel(t);
        if (t.status !== 'starting') break;
      }
    } catch (e) { notify(errorText(e) || 'The tunnel did not start'); } finally { setBusy(false); }
  };
  const copy = () => navigator.clipboard.writeText(url).then(() => notify('Link copied'), () => notify('Copy failed'));

  return (
    <VStack gap={3}>
      <HStack gap={4} vAlign="center" wrap="wrap">
        {qr ? <img src={qr} width={176} height={176} alt={`QR code for ${url}`} /> : null}
        <VStack gap={2}>
          <Text type="supporting" color="secondary">{tunnel?.url ? 'Anywhere, through the tunnel' : 'On the same Wi-Fi as this laptop'}</Text>
          <Text weight="medium">{url || 'Loading'}</Text>
          <HStack gap={2}><Button size="sm" label="Copy link" icon={<Icon icon="copy" />} onClick={copy} isDisabled={!url} /></HStack>
          <Text type="supporting" color="secondary">The phone link works only when RUTE was started with start_scanner_phone.bat.</Text>
        </VStack>
      </HStack>
      {user?.is_admin ? (
        <HStack gap={2} vAlign="center" wrap="wrap">
          <StatusDot variant={tunnel?.status === 'running' ? 'success' : 'neutral'} label="Tunnel status" />
          <Text type="supporting" color="secondary">
            {tunnel?.status === 'running' ? 'Tunnel on' : tunnel?.is_available === false ? 'Tunnel needs cloudflared.exe in bin or on the PATH' : 'Tunnel off'}
          </Text>
          <Button size="sm" label={tunnel?.status === 'running' ? 'Stop the tunnel' : 'Start a tunnel for mobile data'} isLoading={busy}
            isDisabled={tunnel?.is_available === false} onClick={() => void toggle()} />
        </HStack>
      ) : null}
    </VStack>
  );
}

function Account() {
  const { notify, user } = useRute();
  const [cur, setCur] = useState('');
  const [nw, setNw] = useState('');
  const [users, setUsers] = useState<any | null>(null);
  const [nu, setNu] = useState({ name: '', pass: '' });

  const loadUsers = useCallback(() => api('/api/auth/users').then(setUsers).catch((e) => notify(errorText(e))), [notify]);
  useEffect(() => { if (user?.is_admin) void loadUsers(); }, [user, loadUsers]);

  const changePw = async (e: FormEvent) => {
    e.preventDefault();
    if (nw.length < 10) { notify('Use a new password of 10 or more characters'); return; }
    try { await post('/api/auth/password', { current_password: cur, new_password: nw }); notify('Password changed'); setCur(''); setNw(''); }
    catch (err) { notify(errorText(err)); }
  };
  const addUser = async (e: FormEvent) => {
    e.preventDefault();
    try { await post('/api/auth/users', { username: nu.name.trim(), password: nu.pass }); notify('User added'); setNu({ name: '', pass: '' }); await loadUsers(); }
    catch (err) { notify(errorText(err)); }
  };
  const setActive = async (id: number, on: boolean) => {
    try { await post(`/api/auth/users/${id}/active`, { is_active: on }); await loadUsers(); } catch (e) { notify(errorText(e)); }
  };
  const setSignup = async (on: boolean) => {
    try { await post('/api/auth/signup-setting', { allow_signup: on }); notify(on ? 'Sign-up is open' : 'Sign-up is closed'); await loadUsers(); }
    catch (e) { notify(errorText(e)); }
  };

  return (
    <VStack gap={4}>
      <Text color="secondary">Signed in as {user?.username}{user?.is_admin ? ' · admin' : ''}</Text>
      <form onSubmit={changePw} noValidate>
        <VStack gap={3}>
          <TextInput label="Current password" type="password" value={cur} onChange={setCur} autoComplete="current-password" />
          <TextInput label="New password, 10 or more characters" type="password" value={nw} onChange={setNw} autoComplete="new-password" />
          <HStack><Button type="submit" label="Change password" /></HStack>
        </VStack>
      </form>
      {user?.is_admin && users ? (
        <VStack gap={3}>
          <Divider />
          <Heading level={4}>Users</Heading>
          <List hasDividers density="compact" edge="flush">
            {users.users.map((u: any) => (
              <ListItem key={u.id} label={<Text>{u.username}{u.is_admin ? ' · admin' : ''}</Text>}
                startContent={<StatusDot variant={u.is_active ? 'success' : 'neutral'} label={u.is_active ? 'Active' : 'Switched off'} />}
                description={u.is_active ? 'Active' : 'Switched off'}
                endContent={u.id === user.id ? null : <Button size="sm" variant="ghost" label={u.is_active ? 'Switch off' : 'Switch on'} onClick={() => void setActive(u.id, !u.is_active)} />} />
            ))}
          </List>
          <form onSubmit={addUser} noValidate>
            <HStack gap={2} vAlign="end" wrap="wrap">
              <TextInput label="New username" value={nu.name} onChange={(v) => setNu((x) => ({ ...x, name: v }))} autoComplete="off" autoCapitalize="none" width={200} />
              <TextInput label="Password, 10 or more characters" type="password" value={nu.pass} onChange={(v) => setNu((x) => ({ ...x, pass: v }))} autoComplete="new-password" width={220} />
              <Button type="submit" label="Add user" icon={<Icon icon={PlusIcon} />} />
            </HStack>
          </form>
          <Switch label="Let people create their own accounts on the login page" value={!!users.allow_signup} onChange={(v) => void setSignup(v)} />
        </VStack>
      ) : null}
    </VStack>
  );
}

export default function Settings() {
  const [version, setVersion] = useState(0);
  const bump = () => setVersion((v) => v + 1);
  return (
    <VStack gap={6}>
      <PageHead title="Settings">Limits the trade checker enforces, where trades go, alerts and your account.</PageHead>
      <Grid columns={{ minWidth: 380, max: 2, repeat: 'fit' }} gap={6} align="start">
        <VStack gap={6}>
          <Panel title="Risk and protections" intro="Used by the trade checker for every trade, manual or auto."><RiskSettings version={version} onSaved={bump} /></Panel>
        </VStack>
        <VStack gap={6}>
          <Panel title="Where trades go" intro="Practice accounts only: paper, testnet or demo."><Brokers version={version} onChange={bump} /></Panel>
          <Panel title="RUTE brain" intro="Advice only"><Brain /></Panel>
          <Panel title="Open on your phone"><Phone /></Panel>
          <Panel title="Your account"><Account /></Panel>
        </VStack>
      </Grid>
    </VStack>
  );
}
