import React from 'react';
import { Card, Chip } from '@heroui/react';
import { ArrowDownRight, ArrowUpRight, Ban, ShieldCheck } from 'lucide-react';

function IndexTile({ idx }) {
  if (!idx) return null;
  const positive = idx.change_pts >= 0;
  const ptsMet = Math.abs(idx.change_pts) >= idx.threshold_pts;

  return (
    <Card variant="secondary" className="border border-white/10">
      <Card.Content className="flex flex-col gap-2 px-4 py-3">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-bold tracking-wider text-muted">{idx.symbol}</span>
          <Chip
            size="sm"
            variant="soft"
            color={idx.above_vwap ? 'success' : 'danger'}
            className="text-[10px] font-bold uppercase"
          >
            {idx.above_vwap ? 'Above VWAP' : 'Below VWAP'}
          </Chip>
        </div>

        <div className="flex items-baseline justify-between gap-3">
          <span className="font-mono text-lg font-bold text-foreground tabular-nums">
            {idx.spot.toLocaleString('en-IN', {
              minimumFractionDigits: 2,
              maximumFractionDigits: 2,
            })}
          </span>
          <span
            className={`flex items-center gap-0.5 font-mono text-sm font-bold tabular-nums ${
              positive ? 'text-emerald-400' : 'text-rose-400'
            }`}
          >
            {positive ? (
              <ArrowUpRight className="h-4 w-4" />
            ) : (
              <ArrowDownRight className="h-4 w-4" />
            )}
            {positive ? '+' : ''}
            {idx.change_pts.toFixed(1)} pts
          </span>
        </div>

        <div className="flex items-center justify-between text-[11px] text-muted">
          <span className="font-mono tabular-nums">
            VWAP:{' '}
            <strong className="text-foreground/85">
              {idx.vwap.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
            </strong>
          </span>
          <span className={ptsMet ? 'font-semibold text-cyan-400' : 'text-muted'}>
            Gate: ±{idx.threshold_pts} pts {ptsMet ? '✓' : '·'}
          </span>
        </div>
      </Card.Content>
    </Card>
  );
}

export default function StrategyGateBanner({ gate, marketPhase }) {
  const status = gate?.status || 'NO TRADE';

  const theme =
    status === 'CE'
      ? {
          cardClass: 'border-emerald-500/40 bg-gradient-to-r from-emerald-950/55 via-surface to-surface',
          chipColor: 'success',
          chipVariant: 'primary',
          icon: <ShieldCheck className="h-4 w-4" />,
          label: 'CE ALLOWED',
          subtitle: 'Bullish Dual-Index Gate Open · Scanning Green-Day CE Setups',
        }
      : status === 'PE'
      ? {
          cardClass: 'border-rose-500/40 bg-gradient-to-r from-rose-950/55 via-surface to-surface',
          chipColor: 'danger',
          chipVariant: 'primary',
          icon: <ShieldCheck className="h-4 w-4" />,
          label: 'PE ALLOWED',
          subtitle: 'Bearish Dual-Index Gate Open · Scanning Red-Day PE Setups',
        }
      : {
          cardClass: 'border-amber-500/30 bg-gradient-to-r from-amber-950/30 via-surface to-surface',
          chipColor: 'warning',
          chipVariant: 'soft',
          icon: <Ban className="h-4 w-4" />,
          label: 'NO TRADE',
          subtitle: 'Dual-Index Gate Closed · Waiting for NIFTY & BANKNIFTY + VWAP Sync',
        };

  return (
    <Card className={`border ${theme.cardClass}`}>
      <Card.Content className="p-4 sm:p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-col gap-2.5 lg:max-w-md">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-widest text-muted">
                Dual-Index Strategy Gate
              </span>
              <Chip size="sm" variant="soft" color="accent" className="font-mono text-[10px]">
                {marketPhase || 'IDLE'}
              </Chip>
            </div>

            <div>
              <Chip
                size="lg"
                color={theme.chipColor}
                variant={theme.chipVariant}
                className="px-3.5 font-extrabold tracking-wide"
              >
                {theme.icon}
                <span>{theme.label}</span>
              </Chip>
            </div>

            <p className="text-xs leading-relaxed text-muted">
              {gate?.reason || theme.subtitle}
            </p>
          </div>

          <div className="grid flex-1 grid-cols-1 gap-3 sm:grid-cols-2 lg:max-w-2xl">
            <IndexTile idx={gate?.nifty} />
            <IndexTile idx={gate?.banknifty} />
          </div>
        </div>
      </Card.Content>
    </Card>
  );
}
