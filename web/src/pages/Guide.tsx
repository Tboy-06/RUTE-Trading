import type { ReactNode } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid } from '@astryxdesign/core/Grid';
import { Text } from '@astryxdesign/core/Text';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { List, ListItem } from '@astryxdesign/core/List';
import { MetadataList, MetadataListItem } from '@astryxdesign/core/MetadataList';
import { PageHead, Panel } from '../components/bits';

const P = ({ children }: { children: ReactNode }) => <Text as="p" color="secondary">{children}</Text>;
const B = ({ children }: { children: ReactNode }) => <Text weight="semibold">{children}</Text>;

function Steps({ items }: { items: ReactNode[] }) {
  return (
    <List listStyle="decimal" density="compact" edge="flush">
      {items.map((it, i) => <ListItem key={i} label={<Text>{it}</Text>} />)}
    </List>
  );
}

export default function Guide() {
  return (
    <VStack gap={6} maxWidth={1100}>
      <PageHead title="Guide">
        How to pick a setup, practise it with paper money and read the results. Everything here is practice: no real money moves.
      </PageHead>
      <Grid columns={{ minWidth: 420, max: 2, repeat: 'fit' }} gap={4} align="start">
        <Panel title="1. Which setup to practise">
          <P>Every minute RUTE scans about 270 markets. When a strategy gives a buy or sell signal, the market is listed with that strategy's backtest: how it did on past candles of that market, after trading costs. Each card then gets one of three grades.</P>
          <VStack gap={3}>
            {([
              ['success', 'Best pick', 'Made money after costs over at least 20 past trades, by a margin that is not tiny (+0.10R a trade or more). Its wins add up to at least 1.2 times its losses, the price data is clean, and the 15 min, 1 hour and daily trends do not point against it. Practise these first.'],
              ['warning', 'Riskier option', 'Made money in the backtest but misses one of those checks: a thin edge, wins that only just cover losses, mixed or opposing trends, or doubtful data. The card says which.'],
              ['neutral', 'Not recommended', 'Fewer than 20 past trades, or it lost money after costs. Kept in a folded list so you can study them. The trade checker warns you if you try one.'],
            ] as const).map(([dot, title, text]) => (
              <VStack key={title} gap={1}>
                <HStack gap={2} vAlign="center"><StatusDot variant={dot} label={title} /><B>{title}</B></HStack>
                <P>{text}</P>
              </VStack>
            ))}
          </VStack>
          <P>Under each card, the green ticks say why it could work and the amber marks say what can go wrong. Even a best pick loses often: a strategy that wins 45% of the time still has losing streaks. The grade shows where the odds have been better, not what the next trade will do.</P>
        </Panel>

        <Panel title="2. Read a card">
          <MetadataList>
            <MetadataListItem label="R"><Text>One R is what you lose if the stop is hit. A +2R win makes twice that.</Text></MetadataListItem>
            <MetadataListItem label="Avg result"><Text>Average R per past trade after costs. Above zero means it made money overall.</Text></MetadataListItem>
            <MetadataListItem label="Win rate"><Text>Share of past trades that reached the target before the stop.</Text></MetadataListItem>
            <MetadataListItem label="Profit factor"><Text>All wins divided by all losses. 1.0 breaks even; 1.5 means the wins were half as big again as the losses.</Text></MetadataListItem>
          </MetadataList>
        </Panel>

        <Panel title="3. Take a practice trade">
          <Steps items={[
            <>Pick a card, ideally a best pick. Press <B>Chart</B> to see the price with the setup's entry, stop and target lines.</>,
            <>Press <B>Practice trade</B>. RUTE runs 24 checks with the live price: is the price still near the entry, is the market open, is big news due, do you already hold something similar, have you reached your daily loss limit.</>,
            <>Read the result. A blocking problem stops the trade. Warnings let you go on once you tick that you read them.</>,
            <>To practise your own levels, drag the stop or the target on the ruler, or select one and use the arrow keys. The checks and the size run again for your levels. The strategy's record was earned with its own levels, so RUTE warns that it does not apply to yours. <B>Use the strategy's levels</B> puts them back.</>,
            <>Press <B>Place paper trade</B>. The size is worked out for you, so that hitting the stop costs your risk per trade: 1% of your balance unless you change it in Settings.</>,
            <>RUTE watches the trade while this laptop runs it. It closes the trade at the stop or the target, and moves the stop to your entry once the trade is 1R in profit, so a winner cannot turn into a full loss.</>,
            <>Follow open trades, your balance curve and every closed trade on <B>Paper trading</B>.</>,
          ]} />
        </Panel>

        <Panel title="4. Copy a setup">
          <P>The copy button on a card copies the setup as plain text: the market, buy or sell, candle size, entry, stop, target, its grade and the reasons. Paste it into your notes or a chat, or type the levels into a broker's demo account to practise there. RUTE never places real-money trades.</P>
        </Panel>

        <Panel title="5. The chart">
          <P>On Analysis, the buttons above the chart change the candle size from 1 minute to daily, like TradingView. The chart updates every 5 seconds and counts down to the close of the current candle. Crypto trades all week. Stocks and forex stop at the weekend and outside market hours, so their charts sit still until the market opens. Stock prices come from Yahoo and can run a few minutes behind.</P>
          <P>The candle size above the chart only changes the chart. The menu at the top of the page sets the candles the scan and the backtests use: 15 min, 1 hour, 4 hour or daily.</P>
        </Panel>

        <Panel title="6. Habits that help">
          <List listStyle="disc" density="compact" edge="flush">
            {[
              'Risk 1% a trade or less. A run of 10 losses then costs about 10%, not half the account.',
              'Wait for best picks. No trade is better than a bad one.',
              'Judge a strategy after 30 or more practice trades, not after 3. The Journal shows how listed setups did afterwards.',
              'Only think about real money after months of practice that made money, and after reading the legal note in the project docs.',
            ].map((t) => <ListItem key={t} label={<Text>{t}</Text>} />)}
          </List>
        </Panel>
      </Grid>
    </VStack>
  );
}
