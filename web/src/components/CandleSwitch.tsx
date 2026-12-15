// The candle sizes side by side in a glass switch whose lit pane slides to the choice
// (Astryx's segmented control: it slides, and on a touch screen it can be dragged).
// Its own file, because the slide and drag code is large and only wide screens show it.
import { SegmentedControl, SegmentedControlItem } from '@astryxdesign/core/SegmentedControl';

export type Candle = { value: string; label: string; short: string };

export default function CandleSwitch({ candles, value, onChange }: {
  candles: Candle[]; value: string; onChange: (v: string) => void;
}) {
  return (
    <SegmentedControl label="Candle size" size="sm" value={value} onChange={onChange}>
      {candles.map((c) => <SegmentedControlItem key={c.value} value={c.value} label={c.short} />)}
    </SegmentedControl>
  );
}
