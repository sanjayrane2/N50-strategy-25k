import React, { useEffect, useRef, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Chip,
  Input,
  Label,
  ListBox,
  Modal,
  Select,
  Switch,
} from '@heroui/react';
import {
  Check,
  Copy,
  Layers,
  Plus,
  Shield,
  SlidersHorizontal,
  Trash2,
  TrendingUp,
} from 'lucide-react';

const INDICATOR_OPTIONS = [
  { value: 'VWAP_TOUCH_REVERSE', label: 'VWAP Touch & Reverse (Default 24Seven)' },
  { value: 'EMA_CROSSOVER', label: 'Fast / Slow EMA Crossover' },
  { value: 'RSI_MOMENTUM', label: 'RSI Momentum Breakout' },
  { value: 'SUPERTREND_VWAP', label: 'Supertrend + VWAP Trend' },
  { value: 'ORB_BREAKOUT', label: 'Opening Range Breakout (ORB)' },
];

const BLANK_STRATEGY = {
  id: null,
  is_default: false,
  name: '',
  description: '',
  scan_start_time: '09:30',
  scan_end_time: '14:55',
  auto_squareoff_time: '15:12',
  use_dual_index_gate: true,
  nifty_min_points: 50,
  banknifty_min_points: 200,
  require_index_vwap: true,
  indicator_type: 'EMA_CROSSOVER',
  use_vwap: true,
  vwap_touch_pct: 0.25,
  vwap_close_max_pct: 0.7,
  use_ma: true,
  ma_type: 'EMA',
  ma_period: 20,
  use_htf_alignment: true,
  use_day_bias: true,
  use_rsi: true,
  rsi_period: 14,
  rsi_ce_min: 55,
  rsi_pe_max: 45,
  fast_ema_period: 9,
  slow_ema_period: 21,
  use_supertrend: false,
  supertrend_period: 10,
  supertrend_multiplier: 3.0,
  leg_action: 'BUY',
  leg_direction_mode: 'AUTO_GATE',
  strike_selection: 'ATM_OTM',
  option_min_premium: 15,
  option_max_premium: 35,
  legs: [
    {
      leg_no: 1,
      action: 'BUY',
      option_type: 'AUTO_GATE',
      strike_selection: 'ATM_OTM',
      min_premium: 15,
      max_premium: 35,
      allocation_pct: 100,
    },
  ],
  min_capital: 15000,
  max_capital: 24500,
  stop_loss_pct: 10,
  target_trail_pct: 10,
  target_hard_pct: 15,
  max_consecutive_losses: 2,
};

function cloneStrategyToForm(strat) {
  const legs =
    strat.legs && strat.legs.length > 0
      ? strat.legs.map((l, idx) => ({ ...l, leg_no: idx + 1 }))
      : [
          {
            leg_no: 1,
            action: strat.leg_action || 'BUY',
            option_type:
              strat.leg_direction_mode === 'CE_ONLY'
                ? 'CE'
                : strat.leg_direction_mode === 'PE_ONLY'
                ? 'PE'
                : 'AUTO_GATE',
            strike_selection: strat.strike_selection || 'ATM_OTM',
            min_premium: strat.option_min_premium ?? 15,
            max_premium: strat.option_max_premium ?? 35,
            allocation_pct: 100,
          },
        ];
  return { ...BLANK_STRATEGY, ...strat, legs };
}

function FieldWrap({ label, children, className = '' }) {
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      <Label className="text-[11px] font-medium text-muted">{label}</Label>
      {children}
    </div>
  );
}

function V3Select({ ariaLabel, value, onChange, options, className = '' }) {
  return (
    <Select
      aria-label={ariaLabel}
      value={String(value)}
      onChange={(val) => val && onChange(String(val))}
      className={className}
    >
      <Select.Trigger className="h-9 min-h-9 text-xs">
        <Select.Value />
        <Select.Indicator />
      </Select.Trigger>
      <Select.Popover>
        <ListBox>
          {options.map((opt) => (
            <ListBox.Item key={opt.value} id={opt.value} textValue={opt.label}>
              <span className="text-xs">{opt.label}</span>
              <ListBox.ItemIndicator />
            </ListBox.Item>
          ))}
        </ListBox>
      </Select.Popover>
    </Select>
  );
}

export default function StrategyConfigModal({
  open,
  strategies,
  activeStrategyId,
  onClose,
  onSaveStrategy,
  onDeleteStrategy,
}) {
  const [form, setForm] = useState(BLANK_STRATEGY);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState('');
  const wasOpenRef = useRef(false);

  // Only initialize when modal opens (never reset edits on live WebSocket ticks)
  useEffect(() => {
    if (open && !wasOpenRef.current) {
      const initial =
        strategies.find((s) => s.id === activeStrategyId) || strategies[0] || BLANK_STRATEGY;
      setForm(cloneStrategyToForm(initial));
      setFormError('');
    }
    wasOpenRef.current = open;
  }, [open, activeStrategyId, strategies]);

  const setField = (key, value) => setForm((prev) => ({ ...prev, [key]: value }));

  const updateLeg = (idx, key, value) => {
    setForm((prev) => {
      const nextLegs = prev.legs.map((leg, i) => (i === idx ? { ...leg, [key]: value } : leg));
      const first = nextLegs[0];
      return {
        ...prev,
        legs: nextLegs,
        leg_action: first?.action || prev.leg_action,
        strike_selection: first?.strike_selection || prev.strike_selection,
        option_min_premium: first?.min_premium ?? prev.option_min_premium,
        option_max_premium: first?.max_premium ?? prev.option_max_premium,
      };
    });
  };

  const addLeg = () => {
    setForm((prev) => ({
      ...prev,
      legs: [
        ...prev.legs,
        {
          leg_no: prev.legs.length + 1,
          action: prev.legs.length === 1 ? 'SELL' : 'BUY',
          option_type: 'AUTO_GATE',
          strike_selection: 'OTM_2',
          min_premium: 5,
          max_premium: 15,
          allocation_pct: 50,
        },
      ],
    }));
  };

  const removeLeg = (idx) => {
    setForm((prev) => {
      if (prev.legs.length <= 1) return prev;
      const nextLegs = prev.legs
        .filter((_, i) => i !== idx)
        .map((l, i) => ({ ...l, leg_no: i + 1 }));
      return { ...prev, legs: nextLegs };
    });
  };

  const handleCreateNew = () => {
    setFormError('');
    const existingNames = new Set(strategies.map((s) => s.name.toLowerCase()));
    let n = strategies.length + 1;
    let candidate = `Strategy ${n}`;
    while (existingNames.has(candidate.toLowerCase())) {
      n += 1;
      candidate = `Strategy ${n}`;
    }
    setForm({
      ...BLANK_STRATEGY,
      name: candidate,
      description: 'Custom NIFTY 50 options strategy',
    });
  };

  const handleDuplicate = () => {
    setFormError('');
    setForm((prev) => ({
      ...prev,
      id: null,
      is_default: false,
      name: `${prev.name || 'Custom'} Copy`,
    }));
  };

  const buildPayload = () => {
    const legs = form.legs.map((l, idx) => ({
      leg_no: idx + 1,
      action: l.action,
      option_type: l.option_type,
      strike_selection: l.strike_selection,
      min_premium: Math.max(1, Number(l.min_premium) || 15),
      max_premium: Math.max(1, Number(l.max_premium) || 35),
      allocation_pct: Math.min(100, Math.max(10, Number(l.allocation_pct) || 100)),
    }));
    const firstLeg = legs[0];
    return {
      name: form.name.trim(),
      description: (form.description || '').trim(),
      scan_start_time: String(form.scan_start_time || '09:30').slice(0, 5),
      scan_end_time: String(form.scan_end_time || '14:55').slice(0, 5),
      auto_squareoff_time: String(form.auto_squareoff_time || '15:12').slice(0, 5),
      use_dual_index_gate: Boolean(form.use_dual_index_gate),
      nifty_min_points: Math.max(0, Number(form.nifty_min_points) || 0),
      banknifty_min_points: Math.max(0, Number(form.banknifty_min_points) || 0),
      require_index_vwap: Boolean(form.require_index_vwap),
      indicator_type: form.indicator_type,
      use_vwap: Boolean(form.use_vwap),
      vwap_touch_pct: Math.max(0.05, Number(form.vwap_touch_pct) || 0.25),
      vwap_close_max_pct: Math.max(0.1, Number(form.vwap_close_max_pct) || 0.7),
      use_ma: Boolean(form.use_ma),
      ma_type: form.ma_type,
      ma_period: Math.max(5, Number(form.ma_period) || 20),
      use_htf_alignment: Boolean(form.use_htf_alignment),
      use_day_bias: Boolean(form.use_day_bias),
      use_rsi: Boolean(form.use_rsi),
      rsi_period: Math.max(5, Number(form.rsi_period) || 14),
      rsi_ce_min: Number(form.rsi_ce_min) || 55,
      rsi_pe_max: Number(form.rsi_pe_max) || 45,
      fast_ema_period: Math.max(3, Number(form.fast_ema_period) || 9),
      slow_ema_period: Math.max(5, Number(form.slow_ema_period) || 21),
      use_supertrend: Boolean(form.use_supertrend),
      supertrend_period: Math.max(5, Number(form.supertrend_period) || 10),
      supertrend_multiplier: Math.max(1, Number(form.supertrend_multiplier) || 3),
      leg_action: firstLeg.action,
      leg_direction_mode: form.leg_direction_mode,
      strike_selection: firstLeg.strike_selection,
      option_min_premium: firstLeg.min_premium,
      option_max_premium: firstLeg.max_premium,
      legs,
      min_capital: Math.max(1000, Number(form.min_capital) || 15000),
      max_capital: Math.max(1000, Number(form.max_capital) || 24500),
      stop_loss_pct: Math.max(1, Number(form.stop_loss_pct) || 10),
      target_trail_pct: Math.max(1, Number(form.target_trail_pct) || 10),
      target_hard_pct: Math.max(2, Number(form.target_hard_pct) || 15),
      max_consecutive_losses: Math.max(1, Number(form.max_consecutive_losses) || 2),
    };
  };

  const handleSave = async (activateAfter = false) => {
    setFormError('');
    if (form.name.trim().length < 2) {
      setFormError('Strategy name must be at least 2 characters.');
      return;
    }
    setSaving(true);
    try {
      const result = await onSaveStrategy(form.id, buildPayload(), activateAfter);
      if (result?.error) {
        setFormError(result.error);
      } else if (result?.strategy) {
        setForm(cloneStrategyToForm(result.strategy));
        if (activateAfter) {
          onClose();
        }
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!form.id || form.is_default) return;
    setSaving(true);
    try {
      const ok = await onDeleteStrategy(form.id);
      if (ok) {
        const fallback = strategies.find((s) => s.id !== form.id) || BLANK_STRATEGY;
        setForm(cloneStrategyToForm(fallback));
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal.Backdrop
      isOpen={open}
      onOpenChange={(isOpen) => !isOpen && onClose()}
      variant="blur"
    >
      <Modal.Container size="cover" scroll="inside" className="p-3 sm:p-6">
        <Modal.Dialog className="mx-auto max-h-[92vh] w-full max-w-6xl border border-white/15">
          <Modal.CloseTrigger />

          <Modal.Header className="border-b border-white/10 pb-3">
            <div className="flex items-center gap-3">
              <Modal.Icon className="bg-emerald-500/15 text-emerald-400">
                <SlidersHorizontal className="h-4 w-4" />
              </Modal.Icon>
              <div>
                <Modal.Heading>Strategy Configuration Studio</Modal.Heading>
                <p className="text-xs text-muted">
                  Configure indicators, option legs, Dual-Index Gate, and risk rules — selectable
                  from the main page dropdown
                </p>
              </div>
            </div>
          </Modal.Header>

          <Modal.Body className="p-0">
            <div className="flex flex-col md:flex-row">
              {/* Left Sidebar */}
              <aside className="flex w-full flex-col gap-3 border-b border-white/10 bg-black/20 p-3 md:w-64 md:border-b-0 md:border-r">
                <Button
                  variant="primary"
                  size="sm"
                  onPress={handleCreateNew}
                  className="w-full font-extrabold"
                >
                  <Plus className="h-4 w-4" />
                  New Strategy
                </Button>

                <div className="flex flex-col gap-2">
                  {strategies.map((s) => {
                    const selected = form.id === s.id;
                    const isActive = activeStrategyId === s.id;
                    return (
                      <button
                        key={s.id}
                        type="button"
                        onClick={() => {
                          setFormError('');
                          setForm(cloneStrategyToForm(s));
                        }}
                        className={`w-full rounded-xl border p-2.5 text-left transition ${
                          selected
                            ? 'border-emerald-500/60 bg-emerald-500/10'
                            : 'border-white/10 bg-white/[0.02] hover:border-white/25'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="truncate text-xs font-bold text-foreground">
                            {s.name}
                          </span>
                          <div className="flex items-center gap-1">
                            {s.is_default && (
                              <Chip size="sm" variant="soft" color="accent" className="text-[9px]">
                                DEFAULT
                              </Chip>
                            )}
                            {isActive && (
                              <Chip size="sm" variant="soft" color="success" className="text-[9px]">
                                ACTIVE
                              </Chip>
                            )}
                          </div>
                        </div>
                        <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-muted">
                          <span className="truncate">{s.indicator_type.replace(/_/g, ' ')}</span>
                          <span>{(s.legs || []).length || 1} leg</span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </aside>

              {/* Right Editor */}
              <div className="flex-1 space-y-4 p-5">
                {formError && (
                  <Alert status="danger">
                    <Alert.Indicator />
                    <Alert.Content>
                      <Alert.Description className="text-xs font-semibold">
                        {formError}
                      </Alert.Description>
                    </Alert.Content>
                  </Alert>
                )}

                {!form.id && (
                  <Alert status="success">
                    <Alert.Indicator />
                    <Alert.Content>
                      <Alert.Description className="text-xs font-semibold">
                        Creating New Strategy — customize indicators, legs &amp; risk below, then
                        click Save Strategy.
                      </Alert.Description>
                    </Alert.Content>
                  </Alert>
                )}

                {/* Section 1: Identity, Timings & Dual-Index Gate */}
                <Card variant="secondary" className="border border-white/10">
                  <Card.Content className="flex flex-col gap-3 p-4">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-400">
                      1. Strategy Identity, Timings &amp; Dual-Index Gate
                    </h3>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <FieldWrap label="Strategy Name">
                        <Input
                          value={form.name}
                          disabled={form.is_default}
                          onChange={(e) => setField('name', e.target.value)}
                          placeholder="e.g. Momentum Scalper"
                          className="text-xs font-bold"
                        />
                      </FieldWrap>
                      <FieldWrap label="Description" className="sm:col-span-2">
                        <Input
                          value={form.description}
                          onChange={(e) => setField('description', e.target.value)}
                          placeholder="Short strategy summary"
                          className="text-xs"
                        />
                      </FieldWrap>
                    </div>

                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
                      <FieldWrap label="Scan Start">
                        <Input
                          type="time"
                          value={form.scan_start_time}
                          onChange={(e) => setField('scan_start_time', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <FieldWrap label="Scan End">
                        <Input
                          type="time"
                          value={form.scan_end_time}
                          onChange={(e) => setField('scan_end_time', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <FieldWrap label="Auto Sq-Off">
                        <Input
                          type="time"
                          value={form.auto_squareoff_time}
                          onChange={(e) => setField('auto_squareoff_time', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <FieldWrap label="NIFTY ±Pts">
                        <Input
                          type="number"
                          disabled={!form.use_dual_index_gate}
                          value={String(form.nifty_min_points)}
                          onChange={(e) => setField('nifty_min_points', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <FieldWrap label="BNF ±Pts">
                        <Input
                          type="number"
                          disabled={!form.use_dual_index_gate}
                          value={String(form.banknifty_min_points)}
                          onChange={(e) => setField('banknifty_min_points', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <div className="flex flex-col justify-end gap-2">
                        <Switch
                          size="sm"
                          isSelected={form.use_dual_index_gate}
                          onChange={(v) => setField('use_dual_index_gate', v)}
                        >
                          <Switch.Control>
                            <Switch.Thumb />
                          </Switch.Control>
                          <Switch.Content>
                            <Label className="text-[11px] font-semibold">Index Gate</Label>
                          </Switch.Content>
                        </Switch>
                        <Switch
                          size="sm"
                          isDisabled={!form.use_dual_index_gate}
                          isSelected={form.require_index_vwap}
                          onChange={(v) => setField('require_index_vwap', v)}
                        >
                          <Switch.Control>
                            <Switch.Thumb />
                          </Switch.Control>
                          <Switch.Content>
                            <Label className="text-[11px]">Index VWAP</Label>
                          </Switch.Content>
                        </Switch>
                      </div>
                    </div>
                  </Card.Content>
                </Card>

                {/* Section 2: Indicators */}
                <Card variant="secondary" className="border border-white/10">
                  <Card.Content className="flex flex-col gap-3 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-cyan-400">
                        <TrendingUp className="h-3.5 w-3.5" />
                        2. Indicator Configuration
                      </h3>
                      <V3Select
                        ariaLabel="Primary Signal Indicator"
                        value={form.indicator_type}
                        onChange={(v) => setField('indicator_type', v)}
                        options={INDICATOR_OPTIONS}
                        className="w-72"
                      />
                    </div>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      {/* VWAP */}
                      <Card className="border border-white/10">
                        <Card.Content className="flex flex-col gap-2.5 p-3">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold">VWAP Filter</span>
                            <Switch
                              size="sm"
                              isSelected={form.use_vwap}
                              onChange={(v) => setField('use_vwap', v)}
                            >
                              <Switch.Control>
                                <Switch.Thumb />
                              </Switch.Control>
                            </Switch>
                          </div>
                          <div className="grid grid-cols-2 gap-2">
                            <FieldWrap label="Touch %">
                              <Input
                                type="number"
                                step="0.05"
                                value={String(form.vwap_touch_pct)}
                                onChange={(e) => setField('vwap_touch_pct', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                            <FieldWrap label="Close Max %">
                              <Input
                                type="number"
                                step="0.05"
                                value={String(form.vwap_close_max_pct)}
                                onChange={(e) => setField('vwap_close_max_pct', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                          </div>
                        </Card.Content>
                      </Card>

                      {/* Moving Average */}
                      <Card className="border border-white/10">
                        <Card.Content className="flex flex-col gap-2.5 p-3">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold">Moving Average</span>
                            <Switch
                              size="sm"
                              isSelected={form.use_ma}
                              onChange={(v) => setField('use_ma', v)}
                            >
                              <Switch.Control>
                                <Switch.Thumb />
                              </Switch.Control>
                            </Switch>
                          </div>
                          <div className="grid grid-cols-2 gap-2">
                            <FieldWrap label="Type">
                              <V3Select
                                ariaLabel="MA Type"
                                value={form.ma_type}
                                onChange={(v) => setField('ma_type', v)}
                                options={[
                                  { value: 'SMA', label: 'SMA' },
                                  { value: 'EMA', label: 'EMA' },
                                ]}
                              />
                            </FieldWrap>
                            <FieldWrap label="Period">
                              <Input
                                type="number"
                                value={String(form.ma_period)}
                                onChange={(e) => setField('ma_period', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                          </div>
                        </Card.Content>
                      </Card>

                      {/* Trend Confirmation */}
                      <Card className="border border-white/10">
                        <Card.Content className="flex flex-col justify-between gap-2.5 p-3">
                          <span className="text-xs font-bold">Trend Confirmation</span>
                          <Switch
                            size="sm"
                            isSelected={form.use_htf_alignment}
                            onChange={(v) => setField('use_htf_alignment', v)}
                          >
                            <Switch.Control>
                              <Switch.Thumb />
                            </Switch.Control>
                            <Switch.Content>
                              <Label className="text-xs">1H + 5m MTF Alignment</Label>
                            </Switch.Content>
                          </Switch>
                          <Switch
                            size="sm"
                            isSelected={form.use_day_bias}
                            onChange={(v) => setField('use_day_bias', v)}
                          >
                            <Switch.Control>
                              <Switch.Thumb />
                            </Switch.Control>
                            <Switch.Content>
                              <Label className="text-xs">Matching Green/Red Day</Label>
                            </Switch.Content>
                          </Switch>
                        </Card.Content>
                      </Card>

                      {/* RSI */}
                      <Card className="border border-white/10">
                        <Card.Content className="flex flex-col gap-2.5 p-3">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold">RSI Filter</span>
                            <Switch
                              size="sm"
                              isSelected={form.use_rsi || form.indicator_type === 'RSI_MOMENTUM'}
                              onChange={(v) => setField('use_rsi', v)}
                            >
                              <Switch.Control>
                                <Switch.Thumb />
                              </Switch.Control>
                            </Switch>
                          </div>
                          <div className="grid grid-cols-3 gap-1.5">
                            <FieldWrap label="Len">
                              <Input
                                type="number"
                                value={String(form.rsi_period)}
                                onChange={(e) => setField('rsi_period', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                            <FieldWrap label="CE ≥">
                              <Input
                                type="number"
                                value={String(form.rsi_ce_min)}
                                onChange={(e) => setField('rsi_ce_min', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                            <FieldWrap label="PE ≤">
                              <Input
                                type="number"
                                value={String(form.rsi_pe_max)}
                                onChange={(e) => setField('rsi_pe_max', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                          </div>
                        </Card.Content>
                      </Card>

                      {/* EMA Crossover */}
                      <Card className="border border-white/10">
                        <Card.Content className="flex flex-col gap-2.5 p-3">
                          <span className="text-xs font-bold">EMA Crossover Periods</span>
                          <div className="grid grid-cols-2 gap-2">
                            <FieldWrap label="Fast EMA">
                              <Input
                                type="number"
                                value={String(form.fast_ema_period)}
                                onChange={(e) => setField('fast_ema_period', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                            <FieldWrap label="Slow EMA">
                              <Input
                                type="number"
                                value={String(form.slow_ema_period)}
                                onChange={(e) => setField('slow_ema_period', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                          </div>
                        </Card.Content>
                      </Card>

                      {/* Supertrend */}
                      <Card className="border border-white/10">
                        <Card.Content className="flex flex-col gap-2.5 p-3">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold">Supertrend</span>
                            <Switch
                              size="sm"
                              isSelected={
                                form.use_supertrend || form.indicator_type === 'SUPERTREND_VWAP'
                              }
                              onChange={(v) => setField('use_supertrend', v)}
                            >
                              <Switch.Control>
                                <Switch.Thumb />
                              </Switch.Control>
                            </Switch>
                          </div>
                          <div className="grid grid-cols-2 gap-2">
                            <FieldWrap label="ATR Len">
                              <Input
                                type="number"
                                value={String(form.supertrend_period)}
                                onChange={(e) => setField('supertrend_period', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                            <FieldWrap label="Multiplier">
                              <Input
                                type="number"
                                step="0.5"
                                value={String(form.supertrend_multiplier)}
                                onChange={(e) => setField('supertrend_multiplier', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>
                          </div>
                        </Card.Content>
                      </Card>
                    </div>
                  </Card.Content>
                </Card>

                {/* Section 3: Option Leg Builder */}
                <Card variant="secondary" className="border border-white/10">
                  <Card.Content className="flex flex-col gap-3 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-amber-400">
                        <Layers className="h-3.5 w-3.5" />
                        3. Option Leg Builder
                      </h3>
                      <div className="flex items-center gap-2">
                        <V3Select
                          ariaLabel="Direction Mode"
                          value={form.leg_direction_mode}
                          onChange={(v) => setField('leg_direction_mode', v)}
                          options={[
                            { value: 'AUTO_GATE', label: 'Direction: Auto (Gate CE/PE)' },
                            { value: 'CE_ONLY', label: 'Direction: CE Only' },
                            { value: 'PE_ONLY', label: 'Direction: PE Only' },
                          ]}
                          className="w-56"
                        />
                        <Button size="sm" variant="secondary" onPress={addLeg} className="font-bold">
                          <Plus className="h-3.5 w-3.5" />
                          Add Leg
                        </Button>
                      </div>
                    </div>

                    <div className="space-y-2">
                      {form.legs.map((leg, idx) => (
                        <Card key={idx} className="border border-white/10">
                          <Card.Content className="grid grid-cols-2 items-end gap-2 p-3 sm:grid-cols-7">
                            <FieldWrap label={`Leg #${idx + 1} Side`}>
                              <V3Select
                                ariaLabel={`Leg ${idx + 1} Action`}
                                value={leg.action}
                                onChange={(v) => updateLeg(idx, 'action', v)}
                                options={[
                                  { value: 'BUY', label: 'BUY' },
                                  { value: 'SELL', label: 'SELL' },
                                ]}
                              />
                            </FieldWrap>

                            <FieldWrap label="Option Type">
                              <V3Select
                                ariaLabel={`Leg ${idx + 1} Option Type`}
                                value={leg.option_type}
                                onChange={(v) => updateLeg(idx, 'option_type', v)}
                                options={[
                                  { value: 'AUTO_GATE', label: 'AUTO (CE/PE)' },
                                  { value: 'CE', label: 'CE' },
                                  { value: 'PE', label: 'PE' },
                                ]}
                              />
                            </FieldWrap>

                            <FieldWrap label="Strike">
                              <V3Select
                                ariaLabel={`Leg ${idx + 1} Strike`}
                                value={leg.strike_selection}
                                onChange={(v) => updateLeg(idx, 'strike_selection', v)}
                                options={[
                                  { value: 'ATM_OTM', label: 'ATM / OTM' },
                                  { value: 'ATM', label: 'ATM' },
                                  { value: 'OTM_1', label: 'OTM +1' },
                                  { value: 'OTM_2', label: 'OTM +2' },
                                  { value: 'ITM_1', label: 'ITM -1' },
                                ]}
                              />
                            </FieldWrap>

                            <FieldWrap label="Min ₹">
                              <Input
                                type="number"
                                value={String(leg.min_premium)}
                                onChange={(e) => updateLeg(idx, 'min_premium', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>

                            <FieldWrap label="Max ₹">
                              <Input
                                type="number"
                                value={String(leg.max_premium)}
                                onChange={(e) => updateLeg(idx, 'max_premium', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>

                            <FieldWrap label="Alloc %">
                              <Input
                                type="number"
                                value={String(leg.allocation_pct)}
                                onChange={(e) => updateLeg(idx, 'allocation_pct', e.target.value)}
                                className="font-mono text-xs"
                              />
                            </FieldWrap>

                            <div className="flex justify-end">
                              <Button
                                isIconOnly
                                size="sm"
                                variant="danger-soft"
                                isDisabled={form.legs.length <= 1}
                                onPress={() => removeLeg(idx)}
                                aria-label="Remove leg"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </Button>
                            </div>
                          </Card.Content>
                        </Card>
                      ))}
                    </div>
                  </Card.Content>
                </Card>

                {/* Section 4: Risk & Capital */}
                <Card variant="secondary" className="border border-white/10">
                  <Card.Content className="flex flex-col gap-3 p-4">
                    <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-rose-400">
                      <Shield className="h-3.5 w-3.5" />
                      4. Risk &amp; Capital Sizing
                    </h3>
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
                      <FieldWrap label="Min Capital ₹">
                        <Input
                          type="number"
                          value={String(form.min_capital)}
                          onChange={(e) => setField('min_capital', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <FieldWrap label="Max Capital ₹">
                        <Input
                          type="number"
                          value={String(form.max_capital)}
                          onChange={(e) => setField('max_capital', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <FieldWrap label="Hard SL (%)">
                        <Input
                          type="number"
                          step="0.5"
                          value={String(form.stop_loss_pct)}
                          onChange={(e) => setField('stop_loss_pct', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <FieldWrap label="Trail Lock (%)">
                        <Input
                          type="number"
                          step="0.5"
                          value={String(form.target_trail_pct)}
                          onChange={(e) => setField('target_trail_pct', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <FieldWrap label="Hard Target (%)">
                        <Input
                          type="number"
                          step="0.5"
                          value={String(form.target_hard_pct)}
                          onChange={(e) => setField('target_hard_pct', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                      <FieldWrap label="Daily Halt (L)">
                        <Input
                          type="number"
                          value={String(form.max_consecutive_losses)}
                          onChange={(e) => setField('max_consecutive_losses', e.target.value)}
                          className="font-mono text-xs"
                        />
                      </FieldWrap>
                    </div>
                  </Card.Content>
                </Card>
              </div>
            </div>
          </Modal.Body>

          <Modal.Footer className="flex flex-wrap items-center justify-between gap-2 border-t border-white/10 pt-3">
            <div className="flex items-center gap-2">
              {form.id && !form.is_default && (
                <Button
                  size="sm"
                  variant="danger-soft"
                  isDisabled={saving}
                  onPress={handleDelete}
                  className="font-bold"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete
                </Button>
              )}
              <Button size="sm" variant="outline" onPress={handleDuplicate} className="font-semibold">
                <Copy className="h-3.5 w-3.5" />
                Duplicate
              </Button>
            </div>

            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                isPending={saving}
                isDisabled={!form.name.trim()}
                onPress={() => handleSave(false)}
                className="font-bold"
              >
                Save Strategy
              </Button>
              <Button
                size="sm"
                variant="primary"
                isPending={saving}
                isDisabled={!form.name.trim()}
                onPress={() => handleSave(true)}
                className="font-extrabold"
              >
                <Check className="h-4 w-4" />
                Save &amp; Use on Dashboard
              </Button>
            </div>
          </Modal.Footer>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}
