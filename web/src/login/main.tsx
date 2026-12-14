import { StrictMode, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import '@astryxdesign/core/reset.css';
import '@astryxdesign/core/astryx.css';
import { Theme } from '@astryxdesign/core/theme';
import { Center } from '@astryxdesign/core/Center';
import { AppShell } from '@astryxdesign/core/AppShell';
import { Card } from '@astryxdesign/core/Card';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { TextInput } from '@astryxdesign/core/TextInput';
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput';
import { Button } from '@astryxdesign/core/Button';
import { Banner } from '@astryxdesign/core/Banner';
import { Link } from '@astryxdesign/core/Link';
import { themes, defaultThemeSlug, themeModes } from '../astryx-themes';
import { api, errorText, post } from '../lib/api';

type Mode = 'login' | 'signup' | 'setup' | 'blocked';
type Status = { logged_in?: boolean; needs_setup?: boolean; setup_allowed_here?: boolean; allow_signup?: boolean };

const COPY: Record<Mode, { title: string; sub: string; submit: string }> = {
  login: { title: 'Log in', sub: 'Scan forex, crypto and stocks, and practise any setup with paper money.', submit: 'Log in' },
  signup: { title: 'Create your account', sub: 'Each account gets its own $10,000 paper balance.', submit: 'Create account' },
  setup: { title: 'Create the admin account', sub: 'First run on this laptop. Use a password of 10 or more characters.', submit: 'Create admin account' },
  blocked: { title: 'Not set up yet', sub: 'Open RUTE on the laptop that runs it to create the admin account.', submit: 'Log in' },
};

function Login() {
  const [status, setStatus] = useState<Status | null>(null);
  const [mode, setMode] = useState<Mode>('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [show, setShow] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Status>('/api/auth/status').then((st) => {
      if (st.logged_in) { location.href = '/'; return; }
      setStatus(st);
      if (st.needs_setup) setMode(st.setup_allowed_here ? 'setup' : 'blocked');
    }).catch((e) => setError(errorText(e)));
  }, []);

  const creating = mode === 'signup' || mode === 'setup';

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    if (username.trim().length < 3) { setError('Enter your username (3 or more characters)'); return; }
    if (!password) { setError('Enter your password'); return; }
    if (creating && password.length < 10) { setError('Use a password of 10 or more characters'); return; }
    if (creating && password !== confirm) { setError('The two passwords do not match'); return; }
    setBusy(true);
    try {
      await post(`/api/auth/${mode}`, { username: username.trim(), password });
      location.href = '/';
    } catch (err) {
      setError(errorText(err) || 'Something went wrong. Try again');
    } finally {
      setBusy(false);
    }
  };

  const c = COPY[mode];
  return (
    <AppShell variant="wash">
    <Center height="100%" padding={4}>
      <Card width="100%" maxWidth={420}>
        <form onSubmit={submit} noValidate>
        <VStack gap={5}>
          <VStack gap={1}>
            <HStack gap={2} vAlign="center">
              <Text weight="bold">RUTE</Text>
              <Text type="supporting" color="secondary">Scanner</Text>
            </HStack>
            <Heading level={1}>{c.title}</Heading>
            <Text color="secondary">{c.sub}</Text>
          </VStack>
          {error ? <Banner status="error" title={error} /> : null}
          {mode !== 'blocked' ? (
            <VStack gap={4}>
              <TextInput label="Username" value={username} onChange={setUsername} autoComplete="username"
                autoCapitalize="none" hasAutoCorrect={false} hasSpellCheck={false} hasAutoFocus />
              <TextInput label="Password" type={show ? 'text' : 'password'} value={password} onChange={setPassword}
                autoComplete={creating ? 'new-password' : 'current-password'}
                description={creating ? '10 or more characters, without your username' : undefined} />
              {creating ? (
                <TextInput label="Password again" type={show ? 'text' : 'password'} value={confirm} onChange={setConfirm}
                  autoComplete="new-password" />
              ) : null}
              <CheckboxInput label="Show password" value={show} onChange={setShow} size="sm" />
              <Button type="submit" variant="primary" label={c.submit} isLoading={busy} width="100%" />
              {mode === 'login' && status?.allow_signup ? (
                <Link onClick={() => { setMode('signup'); setError(''); }}>Create an account</Link>
              ) : null}
              {mode === 'signup' ? (
                <Link onClick={() => { setMode('login'); setError(''); }}>I already have an account</Link>
              ) : null}
              {mode === 'login' ? (
                <Text type="supporting" color="secondary">Forgot your password? Ask the admin of this RUTE to set a new one.</Text>
              ) : null}
            </VStack>
          ) : null}
          <Text type="supporting" color="secondary">Paper trading only. Nothing here is financial advice.</Text>
        </VStack>
        </form>
      </Card>
    </Center>
    </AppShell>
  );
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Theme theme={themes[defaultThemeSlug]} mode={themeModes[defaultThemeSlug] ?? 'dark'}>
      <Login />
    </Theme>
  </StrictMode>,
);
