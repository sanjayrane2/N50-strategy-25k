import React from 'react';
import { Button, Card, Chip, ProgressBar, Separator } from '@heroui/react';
import { Crosshair, LogOut, RotateCcw, Shield, Target, Zap } from 'lucide-react';
import { formatINR } from '../services/api';

export default function RunningTradePanel({
  activeTrade,
  activeStrategy,
  mode,
  onSquareOff,
  onResetPaper,
  squaringOff,
}) {
  if (!activeTrade) {
    const minCap = activeStrategy?.min_capital ?? 15000;
    const maxCap = activeStrategy?.max_capital ?? 24500;
    const minPrem = activeStrategy?.option_min_premium ?? 15;
    const maxPrem = activeStrategy?.option_max_premium ?? 35;
    const slPct = activeStrategy?.stop_loss_pct ?? 10;
    const trailPct = activeStrategy?.target_trail_pct ?? 10;
    const hardPct = activeStrategy?.target_hard_pct ?? 15;
    const sqTime = activeStrategy?.auto_squareoff_time ?? '15:12';
    const stratName = activeStrategy?.name || '24Seven';
    const strikeLabel = (activeStrategy?.strike_selection || 'ATM_OTM').replace('_', '/');

    return (
      <Card className="border border-white/10">
        <Card.Header className="flex flex-row flex-wrap items-center justify-between gap-3 px-5 pt-5 pb-2">
          <div>
            <div className="flex items-center gap-2">
              <Zap className="h-4 w-4 text-cyan-400" />
              <Card.Title className="text-sm font-bold uppercase tracking-wider">
                Running Trade Panel
              </Card.Title>
              <Chip size="sm" variant="soft" color="success" className="font-mono text-[11px] font-bold">
                {stratName}
              </Chip>
            </div>
            <Card.Description className="mt-1 text-xs">
              No active option position. Engine enforces max 1 active trade at a time.
            </Card.Description>
          </div>

          {mode === 'PAPER' && (
            <Button
              size="sm"
              variant="outline"
              onPress={onResetPaper}
              className="font-semibold"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Paper ₹25K
            </Button>
          )}
        </Card.Header>

        <Card.Content className="px-5 pb-5 pt-2">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Card variant="secondary" className="border border-white/10">
              <Card.Content className="p-3">
                <span className="text-[11px] text-muted">Capital Allocation</span>
                <p className="mt-1 font-mono text-xs font-bold text-foreground">
                  ₹{Number(minCap).toLocaleString('en-IN')} – ₹{Number(maxCap).toLocaleString('en-IN')}
                </p>
              </Card.Content>
            </Card>
            <Card variant="secondary" className="border border-white/10">
              <Card.Content className="p-3">
                <span className="text-[11px] text-muted">Option Leg Band</span>
                <p className="mt-1 font-mono text-xs font-bold text-cyan-400">
                  {activeStrategy?.leg_action || 'BUY'} ₹{minPrem} – ₹{maxPrem} ({strikeLabel})
                </p>
              </Card.Content>
            </Card>
            <Card variant="secondary" className="border border-white/10">
              <Card.Content className="p-3">
                <span className="text-[11px] text-muted">Hard Stop-Loss</span>
                <p className="mt-1 font-mono text-xs font-bold text-rose-400">-{slPct}% Hard SL</p>
              </Card.Content>
            </Card>
            <Card variant="secondary" className="border border-white/10">
              <Card.Content className="p-3">
                <span className="text-[11px] text-muted">Target / Auto Exit</span>
                <p className="mt-1 font-mono text-xs font-bold text-emerald-400">
                  +{trailPct}% to +{hardPct}% · {sqTime} IST
                </p>
              </Card.Content>
            </Card>
          </div>
        </Card.Content>
      </Card>
    );
  }

  const pnl = activeTrade.unrealized_pnl;
  const pnlPct = activeTrade.unrealized_pnl_pct;
  const positive = pnl >= 0;

  const minP = activeTrade.stop_loss_price;
  const maxP = activeTrade.target_hard_price;
  const range = Math.max(0.01, maxP - minP);
  const progressPct = Math.min(100, Math.max(0, ((activeTrade.current_ltp - minP) / range) * 100));

  return (
    <Card
      className={`border ${
        positive
          ? 'border-emerald-500/40 bg-gradient-to-br from-emerald-950/35 via-surface to-surface'
          : 'border-rose-500/40 bg-gradient-to-br from-rose-950/35 via-surface to-surface'
      }`}
    >
      <Card.Header className="flex flex-col items-start justify-between gap-3 px-5 pt-5 pb-3 sm:flex-row sm:items-center">
        <div className="flex flex-wrap items-center gap-2">
          <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-emerald-400 shadow-[0_0_10px_#10b981]" />
          <Card.Title className="font-mono text-lg font-extrabold tracking-tight">
            {activeTrade.option_symbol}
          </Card.Title>
          <Chip
            size="sm"
            variant="soft"
            color={activeTrade.option_type === 'CE' ? 'success' : 'danger'}
            className="font-mono font-bold"
          >
            {activeTrade.option_type}
          </Chip>
          <Chip
            size="sm"
            variant="soft"
            color={activeTrade.mode === 'LIVE' ? 'danger' : 'accent'}
            className="font-mono font-bold"
          >
            {activeTrade.mode}
          </Chip>
          <Chip size="sm" variant="tertiary" color="success" className="font-mono text-[11px]">
            {activeTrade.strategy_name || '24Seven'}
          </Chip>
          {activeTrade.trailing_active && (
            <Chip size="sm" variant="primary" color="success" className="font-bold">
              +10% Trail Locked
            </Chip>
          )}
        </div>

        <Button
          variant="danger"
          size="sm"
          isPending={squaringOff}
          onPress={onSquareOff}
          className="font-extrabold uppercase tracking-wider"
        >
          <LogOut className="h-4 w-4" />
          {squaringOff ? 'Squaring Off...' : 'Manual Square-Off'}
        </Button>
      </Card.Header>

      <Separator />

      <Card.Content className="flex flex-col gap-4 px-5 py-4">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <Card variant="secondary" className="border border-white/10">
            <Card.Content className="p-3">
              <span className="text-[11px] text-muted">Entry Price</span>
              <p className="mt-1 font-mono text-base font-bold text-foreground tabular-nums">
                ₹{activeTrade.entry_price.toFixed(2)}
              </p>
              <span className="text-[10px] text-muted">Exp: {activeTrade.expiry}</span>
            </Card.Content>
          </Card>

          <Card variant="secondary" className="border border-cyan-500/35 bg-cyan-500/10">
            <Card.Content className="p-3">
              <span className="text-[11px] text-cyan-400">Live LTP</span>
              <p className="mt-1 font-mono text-base font-extrabold text-foreground tabular-nums">
                ₹{activeTrade.current_ltp.toFixed(2)}
              </p>
              <span className="text-[10px] text-muted">
                Peak: ₹{activeTrade.peak_price.toFixed(2)}
              </span>
            </Card.Content>
          </Card>

          <Card variant="secondary" className="border border-white/10">
            <Card.Content className="p-3">
              <span className="text-[11px] text-muted">Lots &amp; Capital</span>
              <p className="mt-1 font-mono text-base font-bold text-foreground tabular-nums">
                {activeTrade.lots}L ({activeTrade.quantity} qty)
              </p>
              <span className="font-mono text-[10px] text-muted">
                {formatINR(activeTrade.capital_deployed)}
              </span>
            </Card.Content>
          </Card>

          <Card variant="secondary" className="border border-white/10">
            <Card.Content className="p-3">
              <span className="flex items-center gap-1 text-[11px] text-muted">
                <Shield className="h-3 w-3 text-rose-400" /> SL /{' '}
                <Target className="h-3 w-3 text-emerald-400" /> Target
              </span>
              <p className="mt-1 font-mono text-xs font-bold tabular-nums">
                <span className="text-rose-400">₹{activeTrade.stop_loss_price.toFixed(2)}</span>
                <span className="mx-1.5 text-muted">→</span>
                <span className="text-emerald-400">₹{activeTrade.target_hard_price.toFixed(2)}</span>
              </p>
              <span className="font-mono text-[10px] text-muted">
                Trail @ ₹{activeTrade.target_trail_price.toFixed(2)}
              </span>
            </Card.Content>
          </Card>

          <Card
            variant="secondary"
            className={`col-span-2 border md:col-span-1 ${
              positive
                ? 'border-emerald-500/40 bg-emerald-500/10'
                : 'border-rose-500/40 bg-rose-500/10'
            }`}
          >
            <Card.Content className="p-3">
              <span className="text-[11px] text-muted">Real-Time P&amp;L</span>
              <p
                className={`mt-1 font-mono text-lg font-extrabold tabular-nums ${
                  positive ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {formatINR(pnl, true)}
              </p>
              <span
                className={`font-mono text-xs font-bold tabular-nums ${
                  positive ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {pnlPct >= 0 ? '+' : ''}
                {pnlPct.toFixed(2)}%
              </span>
            </Card.Content>
          </Card>
        </div>

        {/* HeroUI v3 Compound ProgressBar */}
        <ProgressBar
          aria-label="Trade Stop-Loss to Target progress"
          value={progressPct}
          color={positive ? 'success' : 'danger'}
          size="md"
          className="w-full"
        >
          <div className="mb-1.5 flex items-center justify-between font-mono text-[11px]">
            <span className="text-rose-400">SL: ₹{activeTrade.stop_loss_price.toFixed(2)}</span>
            <span className="text-muted">Entry: ₹{activeTrade.entry_price.toFixed(2)}</span>
            <span className="text-emerald-400">
              Target: ₹{activeTrade.target_hard_price.toFixed(2)}
            </span>
          </div>
          <ProgressBar.Track>
            <ProgressBar.Fill />
          </ProgressBar.Track>
        </ProgressBar>

        {activeTrade.setup_notes && (
          <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted">
            <Crosshair className="h-3.5 w-3.5 text-cyan-400" />
            <span>{activeTrade.setup_notes}</span>
            <span className="ml-auto font-mono text-muted">Entered {activeTrade.entry_time}</span>
          </div>
        )}
      </Card.Content>
    </Card>
  );
}
