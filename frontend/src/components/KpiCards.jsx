import React from 'react';
import { Card, Chip, Separator } from '@heroui/react';
import {
  AlertTriangle,
  BarChart3,
  Flame,
  TrendingDown,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import { formatINR } from '../services/api';

export default function KpiCards({ kpis, mode, hasActiveTrade }) {
  const runningPnl = kpis?.running_trade_pnl ?? 0;
  const runningPct = kpis?.running_trade_pnl_pct ?? 0;
  const todayPnl = kpis?.today_pnl ?? 0;
  const totalPnl = kpis?.total_net_pnl ?? 0;

  return (
    <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {/* 1. Wallet Balance */}
      <Card className="border border-white/10">
        <Card.Content className="flex flex-col gap-3 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted">
              Wallet Balance
            </span>
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-cyan-500/15 text-cyan-400">
              <Wallet className="h-4 w-4" />
            </div>
          </div>

          <div className="font-mono text-2xl font-bold tracking-tight text-foreground tabular-nums">
            {formatINR(kpis?.wallet_balance ?? 25000)}
          </div>

          <Separator />

          <div className="flex items-center justify-between text-xs">
            <span className="text-muted">
              Free Cash:{' '}
              <strong className="font-mono text-emerald-400 tabular-nums">
                {formatINR(kpis?.free_cash ?? 25000)}
              </strong>
            </span>
            <Chip
              size="sm"
              variant="soft"
              color={mode === 'LIVE' ? 'danger' : 'accent'}
              className="font-mono text-[10px] font-bold"
            >
              {mode}
            </Chip>
          </div>
        </Card.Content>
      </Card>

      {/* 2. Running Trade P&L */}
      <Card className="border border-white/10">
        <Card.Content className="flex flex-col gap-3 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted">
              Running Trade P&amp;L
            </span>
            <div
              className={`flex h-9 w-9 items-center justify-center rounded-xl ${
                !hasActiveTrade
                  ? 'bg-white/5 text-muted'
                  : runningPnl >= 0
                  ? 'bg-emerald-500/15 text-emerald-400'
                  : 'bg-rose-500/15 text-rose-400'
              }`}
            >
              {runningPnl >= 0 ? (
                <TrendingUp className="h-4 w-4" />
              ) : (
                <TrendingDown className="h-4 w-4" />
              )}
            </div>
          </div>

          <div
            className={`font-mono text-2xl font-bold tracking-tight tabular-nums ${
              !hasActiveTrade
                ? 'text-muted'
                : runningPnl >= 0
                ? 'text-emerald-400'
                : 'text-rose-400'
            }`}
          >
            {formatINR(runningPnl, true)}
          </div>

          <Separator />

          <div className="flex items-center justify-between text-xs">
            {hasActiveTrade ? (
              <>
                <span className="text-muted">
                  Capital:{' '}
                  <strong className="font-mono text-foreground tabular-nums">
                    {formatINR(kpis?.capital_in_use ?? 0)}
                  </strong>
                </span>
                <Chip
                  size="sm"
                  variant="soft"
                  color={runningPct >= 0 ? 'success' : 'danger'}
                  className="font-mono text-[11px] font-bold tabular-nums"
                >
                  {runningPct >= 0 ? '+' : ''}
                  {runningPct.toFixed(2)}%
                </Chip>
              </>
            ) : (
              <span className="text-muted">No active position (Max 1 trade)</span>
            )}
          </div>
        </Card.Content>
      </Card>

      {/* 3. Today's P&L */}
      <Card className="border border-white/10">
        <Card.Content className="flex flex-col gap-3 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted">
              Today&apos;s P&amp;L
            </span>
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-500/15 text-amber-400">
              <Flame className="h-4 w-4" />
            </div>
          </div>

          <div
            className={`font-mono text-2xl font-bold tracking-tight tabular-nums ${
              todayPnl > 0
                ? 'text-emerald-400'
                : todayPnl < 0
                ? 'text-rose-400'
                : 'text-foreground'
            }`}
          >
            {formatINR(todayPnl, true)}
          </div>

          <Separator />

          <div className="flex items-center justify-between text-xs">
            <div className="flex items-center gap-1.5">
              <Chip size="sm" variant="soft" color="success" className="font-mono text-[11px] font-bold">
                {kpis?.today_wins ?? 0}W
              </Chip>
              <Chip size="sm" variant="soft" color="danger" className="font-mono text-[11px] font-bold">
                {kpis?.today_losses ?? 0}L
              </Chip>
            </div>
            {kpis?.is_locked_2l ? (
              <Chip size="sm" variant="primary" color="danger" className="font-mono text-[10px] font-bold">
                <AlertTriangle className="h-3 w-3" />
                <span>2L HALTED</span>
              </Chip>
            ) : (
              <span className="text-[11px] text-muted">
                Streak:{' '}
                <strong className="font-mono text-foreground">
                  {kpis?.consecutive_losses ?? 0}/2L
                </strong>
              </span>
            )}
          </div>
        </Card.Content>
      </Card>

      {/* 4. Total Net P&L */}
      <Card className="border border-white/10">
        <Card.Content className="flex flex-col gap-3 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted">
              Total Net P&amp;L
            </span>
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-400">
              <BarChart3 className="h-4 w-4" />
            </div>
          </div>

          <div
            className={`font-mono text-2xl font-bold tracking-tight tabular-nums ${
              totalPnl > 0
                ? 'text-emerald-400'
                : totalPnl < 0
                ? 'text-rose-400'
                : 'text-foreground'
            }`}
          >
            {formatINR(totalPnl, true)}
          </div>

          <Separator />

          <div className="flex items-center justify-between text-xs text-muted">
            <span>
              Closed: <strong className="font-mono text-foreground">{kpis?.total_trades ?? 0}</strong>
            </span>
            <span>
              Win Rate:{' '}
              <strong className="font-mono text-emerald-400 tabular-nums">
                {(kpis?.win_rate_pct ?? 0).toFixed(1)}%
              </strong>
            </span>
          </div>
        </Card.Content>
      </Card>
    </section>
  );
}
