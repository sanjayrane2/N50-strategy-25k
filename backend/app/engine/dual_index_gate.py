"""Dual-Index Gate evaluator for NIFTY 50 (±50 pts) and BANKNIFTY (±200 pts) + VWAP."""
from __future__ import annotations

from datetime import datetime
from typing import Dict

from app.config import BANKNIFTY_MIN_POINTS, IST, NIFTY_MIN_POINTS
from app.schemas import GateStatusSchema, IndexSnapshot


def evaluate_dual_index_gate(
    index_data: Dict[str, Dict[str, float]],
    now_ist: datetime | None = None,
    nifty_min_points: float = NIFTY_MIN_POINTS,
    banknifty_min_points: float = BANKNIFTY_MIN_POINTS,
    require_vwap: bool = True,
    gate_enabled: bool = True,
    direction_mode: str = "AUTO_GATE",  # AUTO_GATE | CE_ONLY | PE_ONLY
) -> GateStatusSchema:
    """Evaluate NIFTY 50 & BANKNIFTY spot changes and VWAP to produce CE / PE / NO TRADE gate."""
    ts = (now_ist or datetime.now(IST)).strftime("%H:%M:%S IST")

    nifty_raw = index_data["NIFTY"]
    bnf_raw = index_data["BANKNIFTY"]

    nifty_snap = _build_index_snapshot("NIFTY 50", nifty_raw, nifty_min_points, require_vwap)
    bnf_snap = _build_index_snapshot("BANKNIFTY", bnf_raw, banknifty_min_points, require_vwap)

    if not gate_enabled:
        if direction_mode == "CE_ONLY":
            status = "CE"
        elif direction_mode == "PE_ONLY":
            status = "PE"
        else:
            status = "CE" if nifty_snap.change_pts >= 0 else "PE"
        return GateStatusSchema(
            status=status,
            reason=f"Dual-Index Gate bypassed by strategy ({direction_mode}) → {status} active",
            nifty=nifty_snap,
            banknifty=bnf_snap,
            updated_at=ts,
        )

    ce_allowed = nifty_snap.meets_ce and bnf_snap.meets_ce and direction_mode != "PE_ONLY"
    pe_allowed = nifty_snap.meets_pe and bnf_snap.meets_pe and direction_mode != "CE_ONLY"

    if ce_allowed:
        status = "CE"
        vwap_note = ", both above VWAP" if require_vwap else ""
        reason = (
            f"Bullish Gate OPEN: NIFTY {nifty_snap.change_pts:+.1f} pts (>= +{nifty_min_points:.0f}) "
            f"& BANKNIFTY {bnf_snap.change_pts:+.1f} pts (>= +{banknifty_min_points:.0f}){vwap_note}"
        )
    elif pe_allowed:
        status = "PE"
        vwap_note = ", both below VWAP" if require_vwap else ""
        reason = (
            f"Bearish Gate OPEN: NIFTY {nifty_snap.change_pts:+.1f} pts (<= -{nifty_min_points:.0f}) "
            f"& BANKNIFTY {bnf_snap.change_pts:+.1f} pts (<= -{banknifty_min_points:.0f}){vwap_note}"
        )
    else:
        status = "NO TRADE"
        reasons = []
        if abs(nifty_snap.change_pts) < nifty_min_points:
            reasons.append(f"NIFTY {nifty_snap.change_pts:+.1f} inside ±{nifty_min_points:.0f}")
        if abs(bnf_snap.change_pts) < banknifty_min_points:
            reasons.append(f"BNF {bnf_snap.change_pts:+.1f} inside ±{banknifty_min_points:.0f}")
        if not reasons:
            reasons.append("Index direction, leg filter, or VWAP alignment mismatch")
        reason = "NO TRADE: " + " | ".join(reasons)

    return GateStatusSchema(
        status=status,
        reason=reason,
        nifty=nifty_snap,
        banknifty=bnf_snap,
        updated_at=ts,
    )


def _build_index_snapshot(
    label: str, raw: Dict[str, float], threshold: float, require_vwap: bool = True
) -> IndexSnapshot:
    spot = float(raw["spot"])
    prev_close = float(raw["prev_close"])
    vwap = float(raw["vwap"])

    change_pts = round(spot - prev_close, 2)
    change_pct = round((change_pts / prev_close) * 100.0, 2) if prev_close > 0 else 0.0
    above_vwap = spot > vwap
    below_vwap = spot < vwap

    meets_ce = change_pts >= threshold and (above_vwap if require_vwap else True)
    meets_pe = change_pts <= -threshold and (below_vwap if require_vwap else True)

    return IndexSnapshot(
        symbol=label,
        spot=round(spot, 2),
        prev_close=round(prev_close, 2),
        change_pts=change_pts,
        change_pct=change_pct,
        vwap=round(vwap, 2),
        above_vwap=above_vwap,
        threshold_pts=threshold,
        meets_ce=meets_ce,
        meets_pe=meets_pe,
    )
