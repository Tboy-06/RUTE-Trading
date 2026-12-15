/* eslint-disable @typescript-eslint/no-explicit-any */
// Small pieces shared by the pages.
import { useEffect, useRef, useState } from 'react';
import type { ReactNode, Ref } from 'react';
import { Card } from '@astryxdesign/core/Card';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { fmtR, toneOf } from '../lib/format';
import { tweenNumber } from '../lib/motion';

const TONE_COLOR = {
  success: 'var(--color-text-success)',
  error: 'var(--color-text-error)',
  warning: 'var(--color-text-warning)',
  neutral: undefined,
} as const;

export type ToneName = keyof typeof TONE_COLOR;

/** Text in a status colour: green for gains, red for losses, amber for warnings. */
export function Toned({ tone, children, type = 'body', weight, tabular, textRef }: {
  tone: ToneName; children: ReactNode; type?: 'body' | 'supporting' | 'large' | 'display-3'; weight?: 'medium' | 'semibold' | 'bold'; tabular?: boolean;
  textRef?: Ref<HTMLElement>;
}) {
  return (
    <Text ref={textRef as any} type={type} weight={weight} hasTabularNumbers={tabular} color={tone === 'neutral' ? 'secondary' : undefined}
      style={TONE_COLOR[tone] ? { color: TONE_COLOR[tone] } : undefined}>
      {children}
    </Text>
  );
}

export function RValue({ r, type = 'body' }: { r: unknown; type?: 'body' | 'supporting' | 'large' | 'display-3' }) {
  return <Toned tone={toneOf(r)} type={type} tabular>{fmtR(r)}</Toned>;
}

export function Side({ action }: { action?: string }) {
  if (action === 'BUY') return <Toned tone="success" weight="semibold">Buy</Toned>;
  if (action === 'SELL') return <Toned tone="error" weight="semibold">Sell</Toned>;
  return <Text color="secondary">No signal</Text>;
}

/** Page title and the sentence under it. */
export function PageHead({ title, children, end }: { title: string; children?: ReactNode; end?: ReactNode }) {
  return (
    <HStack gap={4} hAlign="between" vAlign="end" wrap="wrap">
      <VStack gap={1} maxWidth={760}>
        <Heading level={1}>{title}</Heading>
        {children ? <Text color="secondary">{children}</Text> : null}
      </VStack>
      {end}
    </HStack>
  );
}

/** A headline number: label, big figure, note. */
export function Stat({ label, value, note, tone = 'neutral' }: { label: string; value: ReactNode; note?: ReactNode; tone?: ToneName }) {
  return (
    <Card>
      <VStack gap={1}>
        <Text type="supporting" color="secondary">{label}</Text>
        {tone === 'neutral'
          ? <Text type="display-3" weight="semibold" hasTabularNumbers>{value}</Text>
          : <Toned tone={tone} type="display-3" weight="semibold" tabular>{value}</Toned>}
        {note ? <Text type="supporting" color="secondary">{note}</Text> : null}
      </VStack>
    </Card>
  );
}

/** A card with a heading and optional actions. */
export function Panel({ title, intro, end, children }: { title: string; intro?: ReactNode; end?: ReactNode; children: ReactNode }) {
  return (
    <Card>
      <VStack gap={4}>
        <HStack gap={3} hAlign="between" vAlign="center" wrap="wrap">
          <VStack gap={1}>
            <Heading level={3} accessibilityLevel={2}>{title}</Heading>
            {intro ? <Text type="supporting" color="secondary">{intro}</Text> : null}
          </VStack>
          {end}
        </HStack>
        {children}
      </VStack>
    </Card>
  );
}

export const gradeOf = (s: any): 'best' | 'riskier' | 'avoid' =>
  (s?.grade?.level) || (s?.proven && s?.avg_r > 0 ? 'riskier' : 'avoid');

export const GRADE = {
  best: { label: 'Best pick', dot: 'success' as const },
  riskier: { label: 'Riskier option', dot: 'warning' as const },
  avoid: { label: 'Not recommended', dot: 'neutral' as const },
};

/** A number that rolls to its new value instead of jumping (the React Bits "Count Up" idea, on Anime.js).
 *  React renders the first value once; later values are painted by the tween, so React never fights it. */
export function RollingNumber({ value, format, tone = 'neutral', type = 'body', weight, plain = false }: {
  value: number; format: (v: number) => string; tone?: ToneName; type?: 'body' | 'supporting' | 'large' | 'display-3';
  weight?: 'medium' | 'semibold' | 'bold'; plain?: boolean;
}) {
  const el = useRef<HTMLElement>(null);
  const shown = useRef(value);
  const [first] = useState(() => format(value));
  const fmtRef = useRef(format);
  fmtRef.current = format;
  useEffect(() => {
    const from = shown.current;
    shown.current = value;
    return tweenNumber(from, value, (v) => { if (el.current) el.current.textContent = fmtRef.current(v); });
  }, [value]);
  if (plain) return <Text ref={el as any} type={type} weight={weight} hasTabularNumbers>{first}</Text>;
  return <Toned tone={tone} type={type} weight={weight} tabular textRef={el}>{first}</Toned>;
}
