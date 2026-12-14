import React from 'react';
import { Card, Chip, Separator, Spinner } from '@heroui/react';
import { Radar, ScanSearch } from 'lucide-react';

export default function ScannerActivityBar({ engine, activeStrategy }) {
  const candidates = engine?.candidates || [];
  const stratName = activeStrategy?.name || '24Seven';
  const indicatorLabel = (activeStrategy?.indicator_type || 'VWAP_TOUCH_REVERSE').replace(/_/g, ' ');

  return (
    <Card className="border border-white/10">
      <Card.Content className="flex flex-col gap-3 px-5 py-4">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            {engine?.scanner_enabled ? (
              <Spinner size="sm" color="success" />
            ) : (
              <Radar className="h-4 w-4 text-muted" />
            )}
            <span className="text-xs font-bold uppercase tracking-wider text-foreground/85">
              50-Stock Scanner · <span className="text-emerald-400">{stratName}</span>
            </span>
            <Chip size="sm" variant="soft" color="accent" className="font-mono text-[10px]">
              {indicatorLabel}
            </Chip>
            <Chip size="sm" variant="soft" className="font-mono text-[11px]">
              {engine?.stocks_scanned ?? 0}/50 scanned
            </Chip>
          </div>

          <div className="text-xs text-muted">
            {engine?.status_message || 'Ready to scan NIFTY 50 constituents'}
            {engine?.last_scan_ist && (
              <span className="ml-2 font-mono text-[11px] opacity-75">
                (Last: {engine.last_scan_ist})
              </span>
            )}
          </div>
        </div>

        {candidates.length > 0 && (
          <>
            <Separator />
            <div className="flex flex-wrap items-center gap-2">
              <span className="flex items-center gap-1 text-[11px] font-semibold text-muted">
                <ScanSearch className="h-3.5 w-3.5 text-cyan-400" />
                Qualified Setups:
              </span>
              {candidates.map((c) => (
                <Chip
                  key={c.symbol}
                  size="sm"
                  variant="soft"
                  color={c.signal === 'CE' ? 'success' : 'danger'}
                  className="font-mono text-[11px]"
                >
                  <strong className="text-foreground">{c.symbol}</strong> {c.signal} · T:
                  {c.touch_dist_pct.toFixed(2)}%
                  {c.selected_option ? ` · ${c.selected_option} @ ₹${c.option_ltp?.toFixed(2)}` : ''}
                </Chip>
              ))}
            </div>
          </>
        )}
      </Card.Content>
    </Card>
  );
}
