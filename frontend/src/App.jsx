import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Alert } from '@heroui/react';
import { api, createLiveSocket } from './services/api';
import TopControlBar from './components/TopControlBar';
import KpiCards from './components/KpiCards';
import StrategyGateBanner from './components/StrategyGateBanner';
import RunningTradePanel from './components/RunningTradePanel';
import ScannerActivityBar from './components/ScannerActivityBar';
import TradeHistoryTable from './components/TradeHistoryTable';
import LiveModeModal from './components/LiveModeModal';
import StrategyConfigModal from './components/StrategyConfigModal';

export default function App() {
  const [state, setState] = useState(null);
  const [selectedBroker, setSelectedBroker] = useState('DHAN');
  const brokerSwitchPendingRef = useRef(false);
  const [strategyModalOpen, setStrategyModalOpen] = useState(false);
  const [wsStatus, setWsStatus] = useState('connecting');
  const [tradeFilter, setTradeFilter] = useState('all');
  const [liveModalOpen, setLiveModalOpen] = useState(false);
  const [savingToken, setSavingToken] = useState(false);
  const [syncingAngel, setSyncingAngel] = useState(false);
  const [squaringOff, setSquaringOff] = useState(false);
  const [toast, setToast] = useState(null);

  const showToast = useCallback((type, message) => {
    setToast({ type, message });
    setTimeout(() => {
      setToast((prev) => (prev?.message === message ? null : prev));
    }, 4500);
  }, []);

  // Initial REST snapshot + live WebSocket subscription
  useEffect(() => {
    let active = true;
    api
      .getState('all')
      .then((data) => {
        if (active) {
          setState(data);
          if (data?.connection?.active_broker) {
            setSelectedBroker(data.connection.active_broker);
          }
        }
      })
      .catch((err) => {
        if (active) showToast('error', `Backend unreachable: ${err.message}`);
      });

    const disconnect = createLiveSocket({
      onMessage: (data) => {
        if (active) {
          setState(data);
          if (!brokerSwitchPendingRef.current && data?.connection?.active_broker) {
            setSelectedBroker(data.connection.active_broker);
          }
        }
      },
      onStatus: (status) => {
        if (active) setWsStatus(status);
      },
    });

    return () => {
      active = false;
      disconnect();
    };
  }, [showToast]);

  const filteredTrades = useMemo(() => {
    const all = state?.trades || [];
    if (tradeFilter === 'all') return all;
    if (tradeFilter === 'live') return all.filter((t) => t.mode === 'LIVE');
    if (tradeFilter === 'paper') return all.filter((t) => t.mode === 'PAPER');
    if (tradeFilter === 'today') {
      // Compare with IST date (YYYY-MM-DD)
      const istToday = new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
      return all.filter((t) => t.trade_date === istToday);
    }
    return all;
  }, [state?.trades, tradeFilter]);

  const handleRequestModeChange = (targetMode) => {
    if (targetMode === 'LIVE') {
      if (!state?.connection?.broker_connected) {
        const bName =
          state?.connection?.active_broker === 'ANGELONE'
            ? 'Angel One SmartAPI'
            : 'DhanHQ';
        showToast('error', `Connect and verify ${bName} credentials before enabling LIVE mode.`);
        return;
      }
      setLiveModalOpen(true);
      return;
    }
    executeModeChange('PAPER');
  };

  const handleSelectBroker = async (broker) => {
    brokerSwitchPendingRef.current = true;
    setSelectedBroker(broker);
    try {
      const res = await api.selectBroker(broker);
      if (res.state) setState(res.state);
      showToast('success', res.message || `Switched broker to ${broker}`);
    } catch (err) {
      const msg =
        err.message?.includes('Not Found') || err.message?.includes('404')
          ? 'Please restart the backend server (./start.sh) so the Angel One routes load.'
          : err.message;
      showToast('error', msg);
    } finally {
      brokerSwitchPendingRef.current = false;
    }
  };

  const executeModeChange = async (targetMode) => {
    setLiveModalOpen(false);
    try {
      const res = await api.setMode(targetMode);
      if (res.state) setState(res.state);
      showToast('success', res.message || `Switched to ${targetMode} mode`);
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleSaveToken = async (accessToken, clientId) => {
    setSavingToken(true);
    try {
      const res = await api.saveToken(accessToken, clientId);
      if (res.state) setState(res.state);
      showToast(res.connected ? 'success' : 'warning', res.message);
      return true;
    } catch (err) {
      showToast('error', err.message);
      return false;
    } finally {
      setSavingToken(false);
    }
  };

  const handleSaveAngelOne = async (creds) => {
    setSavingToken(true);
    try {
      const res = await api.saveAngelOne(creds);
      if (res.state) setState(res.state);
      showToast(res.connected ? 'success' : 'warning', res.message);
      return Boolean(res.connected);
    } catch (err) {
      showToast('error', err.message);
      return false;
    } finally {
      setSavingToken(false);
    }
  };

  const handleSyncAngelOne = async () => {
    setSyncingAngel(true);
    try {
      const res = await api.syncAngelOne();
      if (res.state) setState(res.state);
      showToast('success', res.message || 'Angel One SmartAPI synced');
    } catch (err) {
      showToast('error', err.message);
    } finally {
      setSyncingAngel(false);
    }
  };

  const handleToggleScanner = async (enabled) => {
    try {
      const res = await api.toggleEngine({ scanner_enabled: enabled });
      if (res.state) setState(res.state);
      showToast('success', enabled ? 'Market scanner resumed' : 'Market scanner paused');
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleTogglePaperSim = async (enabled) => {
    try {
      const res = await api.toggleEngine({ paper_sim_override: enabled });
      if (res.state) setState(res.state);
      showToast(
        'success',
        enabled
          ? 'Paper Sim 24/7 enabled — scanning simulated NIFTY 50 feed now'
          : 'Paper Sim 24/7 disabled — strict 09:30–14:55 IST schedule active'
      );
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleSquareOff = async () => {
    setSquaringOff(true);
    try {
      const res = await api.manualSquareOff();
      if (res.state) setState(res.state);
      showToast('success', res.message);
    } catch (err) {
      showToast('error', err.message);
    } finally {
      setSquaringOff(false);
    }
  };

  const handleResetPaper = async () => {
    try {
      const res = await api.resetPaperWallet();
      if (res.state) setState(res.state);
      showToast('success', res.message);
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleSelectStrategy = async (strategyId) => {
    if (!strategyId) return;
    try {
      const res = await api.selectStrategy(strategyId);
      if (res.state) setState(res.state);
      showToast('success', res.message || 'Active strategy updated');
    } catch (err) {
      showToast('error', err.message);
    }
  };

  const handleSaveStrategy = async (id, payload, activateAfter = false) => {
    try {
      const res = id
        ? await api.updateStrategy(id, payload)
        : await api.createStrategy(payload);
      if (res.state) setState(res.state);
      const saved = res.strategy;
      if (activateAfter && saved?.id) {
        const sel = await api.selectStrategy(saved.id);
        if (sel.state) setState(sel.state);
        showToast('success', `Saved & activated strategy '${saved.name}'`);
      } else {
        showToast('success', res.message || 'Strategy saved');
      }
      return { strategy: saved, error: null };
    } catch (err) {
      const msg =
        err.message?.includes('Not Found') || err.message?.includes('404')
          ? 'Please restart the backend server (./start.sh) so the new Strategy Config API routes load.'
          : err.message;
      showToast('error', msg);
      return { strategy: null, error: msg };
    }
  };

  const handleDeleteStrategy = async (id) => {
    try {
      const res = await api.deleteStrategy(id);
      if (res.state) setState(res.state);
      showToast('success', res.message || 'Strategy deleted');
      return true;
    } catch (err) {
      showToast('error', err.message);
      return false;
    }
  };

  return (
    <div className="min-h-screen text-slate-100">
      <TopControlBar
        mode={state?.mode || 'PAPER'}
        selectedBroker={selectedBroker}
        activeStrategy={state?.active_strategy}
        strategies={state?.strategies || []}
        connection={state?.connection}
        engine={state?.engine}
        wsStatus={wsStatus}
        onRequestModeChange={handleRequestModeChange}
        onSelectBroker={handleSelectBroker}
        onSelectStrategy={handleSelectStrategy}
        onOpenStrategyConfig={() => setStrategyModalOpen(true)}
        onSaveToken={handleSaveToken}
        onSaveAngelOne={handleSaveAngelOne}
        onSyncAngelOne={handleSyncAngelOne}
        onToggleScanner={handleToggleScanner}
        onTogglePaperSim={handleTogglePaperSim}
        savingToken={savingToken}
        syncingAngel={syncingAngel}
      />

      {toast && (
        <div className="fixed bottom-5 right-5 z-[60] max-w-md">
          <Alert
            status={
              toast.type === 'success'
                ? 'success'
                : toast.type === 'warning'
                ? 'warning'
                : 'danger'
            }
            className="shadow-2xl backdrop-blur-md"
          >
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Description className="text-xs font-semibold">
                {toast.message}
              </Alert.Description>
            </Alert.Content>
          </Alert>
        </div>
      )}

      <main className="mx-auto flex max-w-[1440px] flex-col gap-5 px-4 py-5 sm:px-6">
        <KpiCards
          kpis={state?.kpis}
          mode={state?.mode || 'PAPER'}
          hasActiveTrade={Boolean(state?.active_trade)}
        />

        <StrategyGateBanner
          gate={state?.gate}
          marketPhase={state?.engine?.market_phase}
        />

        <RunningTradePanel
          activeTrade={state?.active_trade}
          activeStrategy={state?.active_strategy}
          mode={state?.mode || 'PAPER'}
          onSquareOff={handleSquareOff}
          onResetPaper={handleResetPaper}
          squaringOff={squaringOff}
        />

        <ScannerActivityBar
          engine={state?.engine}
          activeStrategy={state?.active_strategy}
        />

        <TradeHistoryTable
          trades={filteredTrades}
          activeFilter={tradeFilter}
          onFilterChange={setTradeFilter}
        />
      </main>

      <LiveModeModal
        open={liveModalOpen}
        activeBroker={state?.connection?.active_broker || 'DHAN'}
        onClose={() => setLiveModalOpen(false)}
        onConfirm={() => executeModeChange('LIVE')}
      />

      <StrategyConfigModal
        open={strategyModalOpen}
        strategies={state?.strategies || []}
        activeStrategyId={state?.active_strategy?.id}
        onClose={() => setStrategyModalOpen(false)}
        onSaveStrategy={handleSaveStrategy}
        onDeleteStrategy={handleDeleteStrategy}
        onSelectStrategy={handleSelectStrategy}
      />
    </div>
  );
}
