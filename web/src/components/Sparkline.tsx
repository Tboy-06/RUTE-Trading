// A tiny trend line for a table row (the Bklit "sparkline" idea): recent closes, green if the
// price rose over the window and red if it fell. One SVG path, no axes, read at a glance.
import { useTheme } from '@astryxdesign/core/theme';

export function Sparkline({ values, width = 96, height = 28 }: { values?: number[]; width?: number; height?: number }) {
  const { token } = useTheme();
  const v = (values || []).filter((x) => isFinite(x));
  if (v.length < 2) return null;
  const min = Math.min(...v);
  const max = Math.max(...v);
  const range = max - min || 1;
  const pad = 2;
  const pts = v.map((y, i) => `${((i / (v.length - 1)) * 100).toFixed(2)},${(pad + (1 - (y - min) / range) * (height - pad * 2)).toFixed(2)}`);
  const up = v[v.length - 1] >= v[0];
  const change = ((v[v.length - 1] - v[0]) / (v[0] || 1)) * 100;
  return (
    <svg width={width} height={height} viewBox={`0 0 100 ${height}`} preserveAspectRatio="none" role="img"
      aria-label={`Trend over the last ${v.length} candles: ${up ? 'up' : 'down'} ${Math.abs(change).toFixed(2)}%`}>
      <polyline points={pts.join(' ')} fill="none" stroke={token(up ? '--color-success' : '--color-error')}
        strokeWidth={1.5} vectorEffect="non-scaling-stroke" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
