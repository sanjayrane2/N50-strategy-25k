import React, { useState } from 'react';
import {
  Button,
  Chip,
  Input,
  InputGroup,
  ListBox,
  Select,
  Separator,
  Tabs,
  Tooltip,
} from '@heroui/react';
import {
  Activity,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Pause,
  Play,
  Radio,
  RefreshCw,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  Wifi,
  WifiOff,
} from 'lucide-react';

export default function TopControlBar({
  mode,
  selectedBroker,
  activeStrategy,
  strategies = [],
  connection,
  engine,
  wsStatus,
  onRequestModeChange,
  onSelectBroker,
  onSelectStrategy,
  onOpenStrategyConfig,
  onSaveToken,
  onSaveAngelOne,
  onSyncAngelOne,
  onToggleScanner,
  onTogglePaperSim,
  savingToken,
  syncingAngel,
}) {
  // DhanHQ state
  const [tokenInput, setTokenInput] = useState('');
  const [clientIdInput, setClientIdInput] = useState('');
  const [showToken, setShowToken] = useState(false);
  const [showClientId, setShowClientId] = useState(false);

  // Angel One SmartAPI state
  const [angelApiKey, setAngelApiKey] = useState('');
  const [angelClientId, setAngelClientId] = useState('');
  const [angelPin, setAngelPin] = useState('');
  const [angelTotpSecret, setAngelTotpSecret] = useState('');
  const [showAngelSecrets, setShowAngelSecrets] = useState(false);
  const [editingAngel, setEditingAngel] = useState(false);

  const activeBroker = selectedBroker || connection?.active_broker || 'DHAN';
  const isAngel = activeBroker === 'ANGELONE';
  const isLive = mode === 'LIVE';
  const brokerConnected = connection?.broker_connected;

  const handleDhanSubmit = async (e) => {
    e.preventDefault();
    if (!tokenInput.trim()) return;
    const ok = await onSaveToken(tokenInput.trim(), clientIdInput.trim());
    if (ok) {
      setTokenInput('');
    }
  };

  const handleAngelSubmit = async (e) => {
    e.preventDefault();
    if (
      !angelApiKey.trim() ||
      !angelClientId.trim() ||
      !angelPin.trim() ||
      !angelTotpSecret.trim()
    ) {
      return;
    }
    const ok = await onSaveAngelOne({
      apiKey: angelApiKey.trim(),
      clientId: angelClientId.trim(),
      pin: angelPin.trim(),
      totpSecret: angelTotpSecret.trim(),
    });
    if (ok) {
      setAngelPin('');
      setAngelTotpSecret('');
      setEditingAngel(false);
    }
  };

  const showAngelForm = isAngel && (!connection?.angel_saved || editingAngel);

  const statusBadgeText = brokerConnected
    ? isAngel
      ? 'Angel One Live'
      : 'Dhan Connected'
    : 'Paper Sim Feed';

  const stratList =
    strategies.length > 0 ? strategies : [{ id: 1, name: '24Seven', is_default: true }];
  const currentStratId = String(activeStrategy?.id || stratList[0]?.id || 1);

  return (
    <header className="sticky top-0 z-30 border-b border-white/10 bg-surface/85 backdrop-blur-xl">
      <div className="mx-auto max-w-[1440px] px-4 py-3 sm:px-6">
        <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
          {/* Brand + HeroUI v3 Compound Tabs for Mode & Broker */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/40">
                <Activity className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-base font-extrabold tracking-tight text-foreground sm:text-lg">
                  NIFTY 50 <span className="text-emerald-400">Strategy 25K</span>
                </h1>
                <p className="text-[11px] font-medium text-muted">
                  Algorithmic Options Engine · {isAngel ? 'Angel One SmartAPI' : 'DhanHQ'}
                </p>
              </div>
            </div>

            {/* LIVE / PAPER Tabs */}
            <Tabs
              selectedKey={mode}
              onSelectionChange={(key) => {
                const target = String(key);
                if (target !== mode) onRequestModeChange(target);
              }}
            >
              <Tabs.ListContainer>
                <Tabs.List aria-label="Execution Mode" className="text-xs font-bold">
                  <Tabs.Tab id="PAPER">
                    PAPER (₹25K)
                    <Tabs.Indicator />
                  </Tabs.Tab>
                  <Tabs.Tab id="LIVE">
                    <span className="flex items-center gap-1.5">
                      {isLive && (
                        <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-rose-400" />
                      )}
                      LIVE
                    </span>
                    <Tabs.Indicator />
                  </Tabs.Tab>
                </Tabs.List>
              </Tabs.ListContainer>
            </Tabs>

            {/* DhanHQ | Angel One Tabs */}
            <Tabs
              selectedKey={activeBroker}
              onSelectionChange={(key) => {
                const target = String(key);
                if (target !== activeBroker) onSelectBroker(target);
              }}
            >
              <Tabs.ListContainer>
                <Tabs.List aria-label="Broker Selector" className="text-xs font-bold">
                  <Tabs.Tab id="DHAN">
                    <span className="flex items-center gap-1.5">
                      {connection?.dhan_connected && (
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                      )}
                      DhanHQ
                    </span>
                    <Tabs.Indicator />
                  </Tabs.Tab>
                  <Tabs.Tab id="ANGELONE">
                    <span className="flex items-center gap-1.5">
                      {connection?.angel_connected && (
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                      )}
                      Angel One
                    </span>
                    <Tabs.Indicator />
                  </Tabs.Tab>
                </Tabs.List>
              </Tabs.ListContainer>
            </Tabs>
          </div>

          {/* DhanHQ Token InputGroup OR Angel One Quick Controls */}
          {!isAngel ? (
            <form
              onSubmit={handleDhanSubmit}
              className="flex flex-1 flex-wrap items-center gap-2 xl:max-w-lg"
            >
              <InputGroup className="min-w-[200px] flex-1">
                <InputGroup.Prefix>
                  <KeyRound className="h-3.5 w-3.5 text-muted" />
                </InputGroup.Prefix>
                <InputGroup.Input
                  type={showToken ? 'text' : 'password'}
                  value={tokenInput}
                  onChange={(e) => setTokenInput(e.target.value)}
                  placeholder={
                    connection?.dhan_token_saved
                      ? 'Dhan Access Token saved (paste new)'
                      : 'Paste Dhan Access Token (JWT)'
                  }
                  className="text-xs"
                />
                <InputGroup.Suffix>
                  <button
                    type="button"
                    onClick={() => setShowToken((v) => !v)}
                    className="text-muted hover:text-foreground"
                    aria-label={showToken ? 'Hide token' : 'Show token'}
                  >
                    {showToken ? (
                      <EyeOff className="h-3.5 w-3.5" />
                    ) : (
                      <Eye className="h-3.5 w-3.5" />
                    )}
                  </button>
                </InputGroup.Suffix>
              </InputGroup>

              {showClientId && (
                <Input
                  value={clientIdInput}
                  onChange={(e) => setClientIdInput(e.target.value)}
                  placeholder="Client ID"
                  className="w-28 text-xs"
                />
              )}

              <Button
                size="sm"
                variant="outline"
                onPress={() => setShowClientId((v) => !v)}
                className="font-semibold"
              >
                {showClientId ? 'Hide ID' : '+ ID'}
              </Button>

              <Button
                type="submit"
                size="sm"
                variant="primary"
                isPending={savingToken}
                isDisabled={!tokenInput.trim()}
                className="font-bold"
              >
                Save Token
              </Button>
            </form>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              {connection?.angel_saved && !editingAngel ? (
                <>
                  <Chip variant="soft" color="warning" className="font-mono text-xs">
                    Angel ID: <strong>{connection.angel_client_id_masked}</strong>
                    {connection.scrip_master_loaded && ` · ${connection.scrip_master_count} scrips`}
                  </Chip>
                  <Button
                    size="sm"
                    variant="primary"
                    isPending={syncingAngel}
                    onPress={onSyncAngelOne}
                    className="font-bold"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${syncingAngel ? 'animate-spin' : ''}`} />
                    Sync Now
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onPress={() => setEditingAngel(true)}
                    className="font-semibold"
                  >
                    Edit Creds
                  </Button>
                </>
              ) : (
                <Chip variant="soft" color="warning" size="sm">
                  Enter Angel One SmartAPI credentials below to sync live data
                </Chip>
              )}
            </div>
          )}

          {/* Live Sync Status & Engine Buttons */}
          <div className="flex flex-wrap items-center gap-2">
            <Tooltip delay={200}>
              <Tooltip.Trigger>
                <Chip
                  variant="soft"
                  color={brokerConnected ? 'success' : 'warning'}
                  className="h-8 cursor-default px-2.5 text-xs font-semibold"
                >
                  {brokerConnected ? (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  ) : (
                    <ShieldAlert className="h-3.5 w-3.5" />
                  )}
                  <span>{statusBadgeText}</span>
                  <span className="mx-0.5 h-3 w-px bg-current opacity-25" />
                  <span className="flex items-center gap-1 font-mono text-[11px]">
                    {wsStatus === 'connected' ? (
                      <>
                        <Wifi className="h-3 w-3 text-emerald-400" />
                        <span className="text-emerald-400">SYNC</span>
                      </>
                    ) : (
                      <>
                        <WifiOff className="h-3 w-3 text-rose-400" />
                        <span className="text-rose-400">RETRY</span>
                      </>
                    )}
                  </span>
                </Chip>
              </Tooltip.Trigger>
              <Tooltip.Content>
                <Tooltip.Arrow />
                <span className="text-xs">{connection?.broker_message || 'Connection status'}</span>
              </Tooltip.Content>
            </Tooltip>

            <Button
              size="sm"
              variant={engine?.scanner_enabled ? 'secondary' : 'outline'}
              onPress={() => onToggleScanner(!engine?.scanner_enabled)}
              className="font-semibold"
            >
              {engine?.scanner_enabled ? (
                <>
                  <Pause className="h-3.5 w-3.5 text-emerald-400" />
                  <span>Scanner ON</span>
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  <span>Paused</span>
                </>
              )}
            </Button>

            {!isLive && (
              <Tooltip delay={200}>
                <Tooltip.Trigger>
                  <Button
                    size="sm"
                    variant={engine?.paper_sim_override ? 'primary' : 'outline'}
                    onPress={() => onTogglePaperSim(!engine?.paper_sim_override)}
                    className="font-semibold"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>{engine?.paper_sim_override ? 'Sim 24/7 ON' : 'Sim 24/7'}</span>
                  </Button>
                </Tooltip.Trigger>
                <Tooltip.Content>
                  <Tooltip.Arrow />
                  <span className="text-xs">
                    Override 09:30–14:55 IST window in PAPER mode to test live scanning anytime
                  </span>
                </Tooltip.Content>
              </Tooltip>
            )}
          </div>
        </div>

        {/* Angel One SmartAPI Auto-TOTP Credentials Form Row */}
        {showAngelForm && (
          <form
            onSubmit={handleAngelSubmit}
            className="mt-3 grid grid-cols-1 gap-2.5 rounded-xl border border-amber-500/30 bg-black/25 p-3 sm:grid-cols-2 lg:grid-cols-6"
          >
            <Input
              value={angelApiKey}
              onChange={(e) => setAngelApiKey(e.target.value)}
              placeholder="SmartAPI Key"
              required
              className="text-xs"
            />
            <Input
              value={angelClientId}
              onChange={(e) => setAngelClientId(e.target.value.toUpperCase())}
              placeholder="Client Code (e.g. A123456)"
              required
              className="text-xs uppercase"
            />
            <Input
              type={showAngelSecrets ? 'text' : 'password'}
              value={angelPin}
              onChange={(e) => setAngelPin(e.target.value)}
              placeholder="MPIN / Password"
              required
              className="text-xs"
            />
            <InputGroup className="lg:col-span-2">
              <InputGroup.Input
                type={showAngelSecrets ? 'text' : 'password'}
                value={angelTotpSecret}
                onChange={(e) => setAngelTotpSecret(e.target.value)}
                placeholder="TOTP Secret Key (Base32 QR Key)"
                required
                className="text-xs"
              />
              <InputGroup.Suffix>
                <button
                  type="button"
                  onClick={() => setShowAngelSecrets((v) => !v)}
                  className="text-muted hover:text-foreground"
                >
                  {showAngelSecrets ? (
                    <EyeOff className="h-3.5 w-3.5" />
                  ) : (
                    <Eye className="h-3.5 w-3.5" />
                  )}
                </button>
              </InputGroup.Suffix>
            </InputGroup>
            <div className="flex items-center gap-2">
              <Button
                type="submit"
                size="sm"
                variant="primary"
                isPending={savingToken}
                className="flex-1 font-extrabold"
              >
                Connect &amp; Sync
              </Button>
              {connection?.angel_saved && (
                <Button size="sm" variant="outline" onPress={() => setEditingAngel(false)}>
                  Cancel
                </Button>
              )}
            </div>
          </form>
        )}

        <Separator className="my-2.5" />

        {/* Sub-bar: HeroUI v3 Compound Select Strategy Dropdown + Strategy Config Button + IST Clock */}
        <div className="flex flex-wrap items-center justify-between gap-3 text-[11px] text-muted">
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-2">
              <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-400">
                Strategy
              </span>
              <Select
                aria-label="Active Strategy"
                value={currentStratId}
                onChange={(val) => {
                  if (val) onSelectStrategy(Number(val));
                }}
                className="w-48"
              >
                <Select.Trigger className="h-8 min-h-8 border border-emerald-500/40 bg-emerald-500/5 px-2.5 font-mono text-xs font-bold">
                  <Select.Value />
                  <Select.Indicator />
                </Select.Trigger>
                <Select.Popover>
                  <ListBox>
                    {stratList.map((s) => (
                      <ListBox.Item key={String(s.id)} id={String(s.id)} textValue={s.name}>
                        <div className="flex w-full items-center justify-between gap-2">
                          <span className="font-mono text-xs font-bold">{s.name}</span>
                          {s.is_default && (
                            <Chip size="sm" variant="soft" color="success" className="text-[9px]">
                              Default
                            </Chip>
                          )}
                        </div>
                        <ListBox.ItemIndicator />
                      </ListBox.Item>
                    ))}
                  </ListBox>
                </Select.Popover>
              </Select>
            </div>

            <Button
              size="sm"
              variant="secondary"
              onPress={onOpenStrategyConfig}
              className="h-8 font-bold"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-cyan-400" />
              Strategy Config
            </Button>

            <span className="hidden h-4 w-px bg-white/10 sm:inline-block" />

            <span className="flex items-center gap-1.5 font-mono text-foreground/85">
              <Radio className="h-3 w-3 text-cyan-400" />
              {engine?.ist_time || '--'}
            </span>
            <span>
              Window:{' '}
              <strong className="text-foreground/85">
                {activeStrategy?.scan_start_time || '09:30'}–
                {activeStrategy?.scan_end_time || '14:55'} IST
              </strong>{' '}
              · Auto Square-Off:{' '}
              <strong className="text-amber-400">
                {activeStrategy?.auto_squareoff_time || '15:12'} IST
              </strong>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <span>
              Feed:{' '}
              <strong className="font-mono text-cyan-400">
                {connection?.data_source || 'PAPER_SIM'}
              </strong>
            </span>
            <span>
              Client:{' '}
              <span className="font-mono text-foreground/85">
                {connection?.client_id_masked || '--'}
              </span>
            </span>
            <span>
              Last Sync:{' '}
              <span className="font-mono text-foreground/85">
                {connection?.last_sync_ist || '--'}
              </span>
            </span>
          </div>
        </div>
      </div>
    </header>
  );
}
