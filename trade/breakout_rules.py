"""Breakout quality and invalidation rules.

Tightened 2026-11-12 after two HIGH BREAKOUT stop-outs:
- AVAX LONG past=0.38 ATR, held ~29h, MFE 0.79R, never TP1
- TIA SHORT past=0.64 ATR, held ~6.7h, MFE 0.36R, never TP1
The prior winning ARB SHORT breakout had past=0.99 ATR.
Lessons may only tighten, never loosen.
"""
import re

# Skip a fresh BREAKOUT if the break candle is shallower than this (x ATR(14,1h)).
# 2026-11-19 (user approved): 0.75 -> 1.0 together with the 4R fallback TP2 in run_hourly.py (quant/loosen/).
MIN_BREAKOUT_PAST_ATR = 1.0
# 1h close must travel this far through the level (x ATR) before we flatten.
INVALID_CLOSE_ATR = 0.05
# Fallback when ATR is missing: 0.05% of the level.
INVALID_CLOSE_PCT = 0.0005
# 2026-11-28 (tighten, daily review): when this many pairs show a same-side BREAKOUT in one scan,
# skip new BREAKOUT entries on that side. 25/11 21:20 six shorts -> all SL; 27/11 10:22 six longs -> all SL.
CLUSTER_MIN_SAME_SIDE = 5

_LVL_RE = re.compile(r'lvl=([0-9]+(?:\.[0-9]+)?)')


def parse_level(note):
    if not note:
        return None
    m = _LVL_RE.search(str(note))
    return float(m.group(1)) if m else None


def is_shallow_breakout(past, atr, min_mult=MIN_BREAKOUT_PAST_ATR):
    """True when the break is too shallow to take. If ATR is missing, do not skip."""
    try:
        past = float(past)
        atr = float(atr)
    except (TypeError, ValueError):
        return False
    if atr <= 0:
        return False
    return past < min_mult * atr


def breakout_cluster_sides(results, min_n=CLUSTER_MIN_SAME_SIDE):
    """Return {side: count} for sides with >= min_n BREAKOUT setups in one scan (any decision)."""
    counts = {}
    for r in results or []:
        if not isinstance(r, dict) or r.get('setup') != 'BREAKOUT':
            continue
        side = r.get('side')
        if side in ('LONG', 'SHORT'):
            counts[side] = counts.get(side, 0) + 1
    return {k: v for k, v in counts.items() if v >= min_n}


def _tol(level, atr):
    try:
        if atr is not None and float(atr) > 0:
            return INVALID_CLOSE_ATR * float(atr)
    except (TypeError, ValueError):
        pass
    try:
        return abs(float(level)) * INVALID_CLOSE_PCT
    except (TypeError, ValueError):
        return 0.0


def level_invalidated(side, last_close, level, atr=None):
    """True when a *closed* candle has closed back through the breakout level.

    Wicks that tag the level do not count; only the close. A small ATR buffer
    avoids flattening on a hairline close.
    """
    if side not in ('LONG', 'SHORT') or last_close is None or level is None:
        return False
    try:
        last_close = float(last_close)
        level = float(level)
    except (TypeError, ValueError):
        return False
    tol = _tol(level, atr)
    if side == 'LONG':
        return last_close < level - tol
    return last_close > level + tol


# --- 2026-12-04 (user approved "co", 04/12 12:02): BTC-led strong-breakout exception ---
# 03/12 13:19: 6 same-side BREAKOUT shorts (BTC, ETH, SOL, XRP, LINK, DOGE; score 4.45, vr 4-5.6) were skipped by
# the anti-chase rule (1.6-3.3 ATR past the level) and the >=5 cluster rule; all ran ~+1R, BTC hit TP1 (+1.78R).
# Counter-evidence: chase-skipped PEPE 01/12 (1.63 ATR) hit SL, and BTC was NOT a breakout in that scan.
# Exception: only when BTCUSDT itself is a same-direction BREAKOUT with depth >= 1.0 ATR, vr >= 3.0, score >= 3.5,
# a pair skipped ONLY by chase (SKIP_chase_support / SKIP_chase_resist / SKIP_chase_atr) or by the cluster rule may
# become a CANDIDATE, if the pair itself still meets every normal BREAKOUT requirement and its chase distance
# (closed break candle past the level, x ATR) is <= 3.5 ATR. Risk = 0.5x the current tier risk. Nothing else loosens.
BTC_LED_SETUP = 'BREAKOUT_BTC_LED'
BREAKOUT_SETUPS = ('BREAKOUT', BTC_LED_SETUP)   # pos_manage treats both the same
BTC_LED_SYMBOL = 'BTCUSDT'
BTC_LED_MIN_BTC_PAST_ATR = 1.0
BTC_LED_MIN_BTC_VR = 3.0
BTC_LED_MIN_BTC_SCORE = 3.5
BTC_LED_MIN_PAIR_PAST_ATR = 1.0
BTC_LED_MAX_CHASE_ATR = 3.5
BTC_LED_MIN_SL_ATR = 1.0
BTC_LED_MIN_RR = 2.0
BTC_LED_RISK_MULT = 0.5
BTC_LED_CHASE_SKIPS = ('SKIP_chase_support', 'SKIP_chase_resist', 'SKIP_chase_atr')
BTC_LED_CLUSTER_SKIPS = ('SKIP_breakout_cluster',)

_PAST_RE = re.compile(r'past=([0-9]+(?:\.[0-9]+)?)ATR')


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v else None  # NaN -> None


def past_atr_of(r):
    """Closed break-candle distance past the breakout level, in ATR (field, else parsed from note)."""
    if not isinstance(r, dict):
        return None
    v = _num(r.get('past_atr'))
    if v is not None:
        return v
    m = _PAST_RE.search(str(r.get('note') or ''))
    return float(m.group(1)) if m else None


def btc_led_sides(results):
    """Sides on which BTCUSDT itself is a qualifying leading BREAKOUT in this scan."""
    sides = set()
    for r in results or []:
        if not isinstance(r, dict) or r.get('sym') != BTC_LED_SYMBOL:
            continue
        if r.get('setup') not in BREAKOUT_SETUPS or r.get('side') not in ('LONG', 'SHORT'):
            continue
        past, vr, score = past_atr_of(r), _num(r.get('vr')), _num(r.get('score'))
        if past is None or vr is None or score is None:
            continue
        if past >= BTC_LED_MIN_BTC_PAST_ATR and vr >= BTC_LED_MIN_BTC_VR and score >= BTC_LED_MIN_BTC_SCORE:
            sides.add(r['side'])
    return sides


def btc_led_pair_ok(r, led_sides):
    """(ok, reason). Pair-level requirements for the exception; missing data -> not ok (conservative)."""
    if not isinstance(r, dict) or r.get('setup') not in BREAKOUT_SETUPS:
        return False, 'not_breakout'
    if r.get('side') not in ('LONG', 'SHORT') or r.get('side') not in (led_sides or ()):
        return False, 'btc_not_leading_side'
    plan = r.get('plan')
    if not isinstance(plan, dict):
        return False, 'no_plan'
    past = past_atr_of(r)
    if past is None or past < BTC_LED_MIN_PAIR_PAST_ATR:
        return False, 'break_lt_1atr'
    if past > BTC_LED_MAX_CHASE_ATR:
        return False, 'chase_gt_3.5atr'
    thr = _num(r.get('thr'))
    if thr is None:
        thr = 2.5 if r.get('port') == 'HIGH' else 3.5
    score = _num(r.get('score'))
    if score is None or score < thr:
        return False, 'score_low'
    atr = _num(r.get('atr')) or _num(plan.get('atr'))
    # SL distance from the maker entry (breakout candle close) when known, else from the plan entry
    entry = _num(r.get('last_closed'))
    if entry is None:
        entry = _num(plan.get('entry'))
    sl = _num(plan.get('sl'))
    if not atr or atr <= 0 or entry is None or sl is None:
        return False, 'sl_unknown'
    if abs(entry - sl) / atr < BTC_LED_MIN_SL_ATR:
        return False, 'sl_lt_1atr'
    rr = _num(plan.get('rr_net'))
    if rr is None:
        rr = _num(plan.get('rr'))
    if rr is None:
        rr = _num(r.get('rr'))
    if rr is None or rr < BTC_LED_MIN_RR:
        return False, 'rr_lt_2'
    return True, 'ok'


def apply_btc_led_exception(results, allowed_decisions, led_sides=None):
    """Revive BREAKOUTs skipped only by `allowed_decisions` (chase and/or cluster) when BTC leads.
    Marks btc_led_exception=True; does NOT rename setup (maker/cluster steps still key on 'BREAKOUT').
    Returns log lines."""
    if led_sides is None:
        led_sides = btc_led_sides(results)
    logs = []
    if not led_sides:
        return logs
    for r in results or []:
        if not isinstance(r, dict) or r.get('decision') not in allowed_decisions:
            continue
        ok, _why = btc_led_pair_ok(r, led_sides)
        if not ok:
            continue
        frm = r['decision']
        already = bool(r.get('btc_led_exception'))
        if not already:
            r['btc_led_from'] = frm          # keep the original skip reason (chase) if re-blocked by cluster
        r['btc_led_exception'] = True
        r['decision'] = 'CANDIDATE'
        r['note'] = (r.get('note') or '') + f' BTC_LED_EXCEPTION(from {frm})'
        if not already:
            logs.append(f"{r.get('sym')} {r.get('side')} BTC-led exception: {frm} -> CANDIDATE "
                        f"(BTC same-side BREAKOUT >=1.0ATR, vr>=3, score>=3.5; pair chase<=3.5ATR); "
                        f"risk x{BTC_LED_RISK_MULT} if entered")
    return logs


def tag_btc_led_setup(results):
    """Rename setup to BREAKOUT_BTC_LED for revived pairs that are still CANDIDATE (after maker/SL/cluster)."""
    for r in results or []:
        if isinstance(r, dict) and r.get('btc_led_exception') and r.get('decision') == 'CANDIDATE' \
                and r.get('setup') == 'BREAKOUT':
            r['setup'] = BTC_LED_SETUP


def btc_led_risk_mult(cand):
    if isinstance(cand, dict) and (cand.get('btc_led_exception') or cand.get('setup') == BTC_LED_SETUP):
        return BTC_LED_RISK_MULT
    return 1.0
