// The trade check's verdict, as the main thing in the trade box: a ring that fills to the share
// of checks passed, in the verdict's colour, and one plain line of advice beside it.
// The ring draws in (Anime.js) and moves when the checks run again; with Reduce Motion it is
// drawn at once. Colours come from the theme through useTheme, because SVG attributes cannot
// read CSS variables.
import { useLayoutEffect, useRef } from 'react';
import { animate } from 'animejs';
import { useTheme } from '@astryxdesign/core/theme';
import { Card } from '@astryxdesign/core/Card';
import { HStack } from '@astryxdesign/core/HStack';
import { VStack } from '@astryxdesign/core/VStack';
import { Text } from '@astryxdesign/core/Text';
import { reducedMotion } from '../lib/motion';
import { Toned } from './bits';

export type VerdictTone = 'pass' | 'warn' | 'block';

export function verdictOf(sum: { block: number; warn: number } | undefined, canTrade: boolean): VerdictTone {
  if (!canTrade || (sum?.block ?? 0) > 0) return 'block';
  return (sum?.warn ?? 0) > 0 ? 'warn' : 'pass';
}

const SIZE = 88;
const R = 37;
const STROKE = 7;
const C = 2 * Math.PI * R;
const TONE = { pass: 'success', warn: 'warning', block: 'error' } as const;
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

export function Verdict({ pass, warn, block, canTrade, isChecking }: {
  pass: number; warn: number; block: number; canTrade: boolean; isChecking?: boolean;
}) {
  const { token } = useTheme();
  const tone = verdictOf({ block, warn }, canTrade);
  const total = Math.max(1, pass + warn + block);
  const arc = useRef<SVGCircleElement>(null);
  const shown = useRef(C);   // the ring starts empty and draws in

  useLayoutEffect(() => {
    const el = arc.current;
    if (!el) return;
    const to = C * (1 - pass / total);
    const from = shown.current;
    shown.current = to;
    if (reducedMotion() || from === to) {
      el.style.strokeDashoffset = String(to);
      return;
    }
    const a = animate(el, { strokeDashoffset: [from, to], duration: 900, ease: 'out(3)' });
    return () => { a.pause(); };
  }, [pass, total]);

  const colour = token(`--color-${TONE[tone]}`);
  const title = tone === 'pass' ? 'Clear to practise' : tone === 'warn' ? 'Read the warnings' : 'Blocked';
  const line = tone === 'pass'
    ? 'Every check passed at the live price'
    : tone === 'warn'
      ? `${plural(warn, 'warning')} to read before you place it`
      : block > 0 ? `${plural(block, 'check')} stop this trade. Don't place it` : "Don't place this trade";

  return (
    <Card variant={`verdict-${tone}`}>
      <HStack gap={4} vAlign="center">
        <svg width={SIZE} height={SIZE} viewBox={`0 0 ${SIZE} ${SIZE}`} role="img"
          aria-label={`${pass} of ${total} checks passed`}>
          <circle cx={SIZE / 2} cy={SIZE / 2} r={R} fill="none" stroke={token('--color-border')} strokeWidth={STROKE} />
          <circle ref={arc} cx={SIZE / 2} cy={SIZE / 2} r={R} fill="none" stroke={colour} strokeWidth={STROKE}
            strokeLinecap="round" strokeDasharray={C} strokeDashoffset={C} transform={`rotate(-90 ${SIZE / 2} ${SIZE / 2})`} />
          <text x="50%" y="47%" textAnchor="middle" dominantBaseline="middle" fontSize={22} fontWeight={600}
            fill={token('--color-text-primary')}>{`${pass}/${total}`}</text>
          <text x="50%" y="67%" textAnchor="middle" dominantBaseline="middle" fontSize={11}
            fill={token('--color-text-secondary')}>passed</text>
        </svg>
        <VStack gap={1}>
          <Toned tone={TONE[tone]} type="large" weight="semibold">{title}</Toned>
          <Text>{isChecking ? 'Checking again' : line}</Text>
          <Text type="supporting" color="secondary" hasTabularNumbers>
            {`${block} blocking, ${plural(warn, 'warning')}, ${pass} passed`}
          </Text>
        </VStack>
      </HStack>
    </Card>
  );
}
