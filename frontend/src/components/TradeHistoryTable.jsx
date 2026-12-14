import React from 'react';
import { Card, Chip, Separator, Table, Tabs } from '@heroui/react';
import { ArrowRight, History } from 'lucide-react';
import { formatINR } from '../services/api';

function ExitReasonChip({ reason }) {
  const colorMap = {
    TARGET: 'success',
    TRAILING_TARGET: 'success',
    STOP_LOSS: 'danger',
    AUTO_SQUAREOFF_1512: 'warning',
    MANUAL_SQUAREOFF: 'accent',
  };
  const labelMap = {
    TARGET: 'TARGET (+15%)',
    TRAILING_TARGET: 'TRAIL TARGET',
    STOP_LOSS: 'STOP LOSS',
    AUTO_SQUAREOFF_1512: 'AUTO SQ-OFF 15:12',
    MANUAL_SQUAREOFF: 'MANUAL SQ-OFF',
  };
  return (
    <Chip
      size="sm"
      variant="soft"
      color={colorMap[reason] || 'default'}
      className="font-mono text-[10px] font-bold"
    >
      {labelMap[reason] || reason || '--'}
    </Chip>
  );
}

export default function TradeHistoryTable({ trades, activeFilter, onFilterChange }) {
  return (
    <Card className="border border-white/10">
      <Card.Header className="flex flex-col items-start justify-between gap-3 px-5 py-4 sm:flex-row sm:items-center">
        <div className="flex items-center gap-2.5">
          <History className="h-4 w-4 text-emerald-400" />
          <Card.Title className="text-sm font-bold uppercase tracking-wider">
            Trade History
          </Card.Title>
          <Chip size="sm" variant="soft" className="font-mono text-xs font-semibold">
            {trades.length}
          </Chip>
        </div>

        <Tabs
          selectedKey={activeFilter}
          onSelectionChange={(key) => onFilterChange(String(key))}
        >
          <Tabs.ListContainer>
            <Tabs.List aria-label="Trade History Filter" className="text-xs font-bold">
              <Tabs.Tab id="all">
                All
                <Tabs.Indicator />
              </Tabs.Tab>
              <Tabs.Tab id="today">
                Today
                <Tabs.Indicator />
              </Tabs.Tab>
              <Tabs.Tab id="live">
                LIVE
                <Tabs.Indicator />
              </Tabs.Tab>
              <Tabs.Tab id="paper">
                PAPER
                <Tabs.Indicator />
              </Tabs.Tab>
            </Tabs.List>
          </Tabs.ListContainer>
        </Tabs>
      </Card.Header>

      <Separator />

      <Card.Content className="p-0">
        <Table>
          <Table.ScrollContainer>
            <Table.Content aria-label="Trade History Table" className="min-w-[820px]">
              <Table.Header>
                <Table.Column isRowHeader>Date / Time</Table.Column>
                <Table.Column>Option Contract</Table.Column>
                <Table.Column>Mode</Table.Column>
                <Table.Column>Lots &amp; Capital</Table.Column>
                <Table.Column>Buy → Sell Price</Table.Column>
                <Table.Column className="text-right">Net P&amp;L</Table.Column>
                <Table.Column className="text-right">Exit Reason</Table.Column>
              </Table.Header>
              <Table.Body
                renderEmptyState={() => (
                  <div className="py-10 text-center text-xs text-muted">
                    No closed trades found for the{' '}
                    <strong className="text-foreground">{activeFilter.toUpperCase()}</strong> filter
                    yet.
                  </div>
                )}
              >
                {trades.map((t) => {
                  const win = t.net_pnl >= 0;
                  return (
                    <Table.Row key={t.id} id={String(t.id)}>
                      <Table.Cell>
                        <div className="font-mono text-[11px] text-foreground/85 tabular-nums">
                          <div>{t.entry_time}</div>
                          {t.exit_time && (
                            <div className="text-[10px] text-muted">
                              Exit {t.exit_time.slice(11)}
                            </div>
                          )}
                        </div>
                      </Table.Cell>

                      <Table.Cell>
                        <div className="flex items-center gap-1.5">
                          <span className="font-mono text-xs font-bold text-foreground">
                            {t.option_symbol}
                          </span>
                          <Chip
                            size="sm"
                            variant="soft"
                            color={t.option_type === 'CE' ? 'success' : 'danger'}
                            className="font-mono text-[10px] font-bold"
                          >
                            {t.option_type}
                          </Chip>
                        </div>
                        <div className="mt-0.5 text-[10px] text-muted">
                          Exp {t.expiry} ·{' '}
                          <span className="text-emerald-400">{t.strategy_name || '24Seven'}</span>
                        </div>
                      </Table.Cell>

                      <Table.Cell>
                        <Chip
                          size="sm"
                          variant="soft"
                          color={t.mode === 'LIVE' ? 'danger' : 'accent'}
                          className="font-mono text-[10px] font-bold"
                        >
                          {t.mode}
                        </Chip>
                      </Table.Cell>

                      <Table.Cell>
                        <div className="font-mono text-xs tabular-nums">
                          <div className="font-semibold text-foreground">
                            {t.lots} Lot{t.lots > 1 ? 's' : ''} ({t.quantity})
                          </div>
                          <div className="text-[11px] text-muted">
                            {formatINR(t.capital_deployed)}
                          </div>
                        </div>
                      </Table.Cell>

                      <Table.Cell>
                        <div className="flex items-center gap-1.5 font-mono text-xs tabular-nums text-foreground/85">
                          <span>₹{t.entry_price.toFixed(2)}</span>
                          <ArrowRight className="h-3 w-3 text-muted" />
                          <span className="font-bold text-foreground">
                            ₹{(t.exit_price ?? t.entry_price).toFixed(2)}
                          </span>
                        </div>
                      </Table.Cell>

                      <Table.Cell className="text-right">
                        <div className="font-mono text-xs tabular-nums">
                          <div className={`font-bold ${win ? 'text-emerald-400' : 'text-rose-400'}`}>
                            {formatINR(t.net_pnl, true)}
                          </div>
                          <div
                            className={`text-[11px] ${
                              win ? 'text-emerald-400/80' : 'text-rose-400/80'
                            }`}
                          >
                            {t.net_pnl_pct >= 0 ? '+' : ''}
                            {t.net_pnl_pct.toFixed(2)}%
                          </div>
                        </div>
                      </Table.Cell>

                      <Table.Cell>
                        <div className="flex justify-end">
                          <ExitReasonChip reason={t.exit_reason} />
                        </div>
                      </Table.Cell>
                    </Table.Row>
                  );
                })}
              </Table.Body>
            </Table.Content>
          </Table.ScrollContainer>
        </Table>
      </Card.Content>
    </Card>
  );
}
