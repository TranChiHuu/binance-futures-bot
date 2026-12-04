#!/usr/bin/env python3
"""Offline unit checks for the 2026-12-04 user-approved BTC-led strong-breakout exception. No API calls."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import breakout_rules as B


def check(name, cond, detail=''):
    if not cond:
        raise AssertionError(f'FAIL {name}: {detail}')
    print('OK', name, detail)


def row(sym, port, side, decision, past, vr, score, rr=4.0, sl_atr=5.0, setup='BREAKOUT', atr=1.0):
    """SHORT: level 100, entry = close = 100 - past*atr, sl above."""
    if side == 'SHORT':
        entry = 100 - past * atr; sl = entry + sl_atr * atr
    else:
        entry = 100 + past * atr; sl = entry - sl_atr * atr
    return {'sym': sym, 'port': port, 'setup': setup, 'side': side, 'decision': decision,
            'past_atr': past, 'vr': vr, 'score': score, 'thr': 2.5 if port == 'HIGH' else 3.5,
            'atr': atr, 'rr': rr, 'last_closed': entry,
            'plan': {'side': side, 'entry': entry, 'sl': sl, 'rr': rr, 'atr': atr},
            'note': f'lvl=100 past={past}ATR'}


def scan_0312():
    """03/12 13:19 Asia/Saigon scan (hourly_log): BTC-led crash, 6 shorts skipped chase."""
    return [
        row('BTCUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 3.32, 5.63, 4.45),
        row('ETHUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.93, 5.66, 4.45),
        row('SOLUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.91, 5.05, 4.45),
        row('XRPUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.28, 4.72, 4.45),
        row('LINKUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 1.61, 4.25, 4.45),
        row('DOGEUSDT', 'HIGH', 'SHORT', 'SKIP_chase_atr', 2.52, 4.52, 4.45),
    ]


def run_pipeline(res):
    """Same order as run_hourly.py: chase revival -> (maker/SL) -> cluster -> cluster revival -> tag."""
    led = B.btc_led_sides(res)
    logs = B.apply_btc_led_exception(res, B.BTC_LED_CHASE_SKIPS, led)
    clu = B.breakout_cluster_sides(res)
    for s in res:
        if s['decision'] == 'CANDIDATE' and s.get('setup') == 'BREAKOUT' and s.get('side') in clu:
            s['decision'] = 'SKIP_breakout_cluster'
    logs += B.apply_btc_led_exception(res, B.BTC_LED_CLUSTER_SKIPS, led)
    B.tag_btc_led_setup(res)
    return led, logs


def main():
    # 1) exception triggers on the 03/12 13:19 case
    res = scan_0312()
    led, logs = run_pipeline(res)
    check('03/12 BTC leads SHORT', led == {'SHORT'}, led)
    check('03/12 all 6 chase-skipped shorts revived', all(r['decision'] == 'CANDIDATE' for r in res),
          [r['decision'] for r in res])
    check('03/12 tagged BREAKOUT_BTC_LED', all(r['setup'] == B.BTC_LED_SETUP for r in res))
    check('log lines explain exception', len(logs) == 6 and all('BTC-led exception' in l for l in logs))

    # cluster-only skip (pair not chase) with BTC leading
    res = [row('BTCUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 4.0),
           row('ETHUSDT', 'CORE', 'SHORT', 'CANDIDATE', 1.2, 2.0, 4.0)]
    res += [row(f'X{i}USDT', 'HIGH', 'SHORT', 'SKIP_breakout_shallow', 0.3, 1.0, 2.0) for i in range(4)]
    led, logs = run_pipeline(res)
    eth = res[1]
    check('cluster-skipped ETH revived by BTC-led', eth['decision'] == 'CANDIDATE' and eth.get('setup') == B.BTC_LED_SETUP
          and eth.get('btc_led_from') == 'SKIP_breakout_cluster',
          (eth['decision'], eth.get('setup'), eth.get('btc_led_from')))

    # 2) BTC not leading: 01/12 11:23 PEPE chase (BTC not a breakout), LONG cluster 5
    res = [
        row('ETHUSDT', 'CORE', 'LONG', 'SKIP_breakout_shallow', 0.17, 1.52, 4.45),
        row('1000PEPEUSDT', 'HIGH', 'LONG', 'SKIP_chase_atr', 1.63, 4.29, 4.45),
        row('NEARUSDT', 'HIGH', 'LONG', 'SKIP_breakout_shallow', 0.36, 1.64, 4.45),
    ]
    led, logs = run_pipeline(res)
    check('01/12 PEPE: BTC not a breakout -> no lead', led == set(), led)
    check('01/12 PEPE chase stays skipped', res[1]['decision'] == 'SKIP_chase_atr' and res[1]['setup'] == 'BREAKOUT')

    # BTC breakout but opposite direction
    res = [row('BTCUSDT', 'CORE', 'LONG', 'CANDIDATE', 1.5, 4.0, 4.0),
           row('ETHUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 4.0)]
    led, logs = run_pipeline(res)
    check('BTC LONG does not unlock SHORT chase', res[1]['decision'] == 'SKIP_chase_support')

    # BTC breakout shallow (< 1.0 ATR)
    res = [row('BTCUSDT', 'CORE', 'SHORT', 'SKIP_breakout_shallow', 0.8, 4.0, 4.0),
           row('ETHUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 4.0)]
    check('BTC shallow -> no lead', B.btc_led_sides(res) == set())

    # BTC score < 3.5
    res = [row('BTCUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 3.4),
           row('ETHUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 4.0)]
    led, logs = run_pipeline(res)
    check('BTC score 3.4 -> no lead', led == set() and res[1]['decision'] == 'SKIP_chase_support')

    # 3) BTC low volume ratio
    res = [row('BTCUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 2.99, 4.0),
           row('ETHUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 4.0)]
    led, logs = run_pipeline(res)
    check('BTC vr 2.99 -> no lead', led == set() and all(r['decision'] == 'SKIP_chase_support' for r in res))
    res[0]['vr'] = 3.0
    check('BTC vr exactly 3.0 -> lead', B.btc_led_sides(res) == {'SHORT'})

    # 4) chase > 3.5 ATR still skipped even with BTC leading
    res = [row('BTCUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 4.0),
           row('ETHUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 3.51, 5.0, 4.45),
           row('SOLUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 3.5, 5.0, 4.45)]
    led, logs = run_pipeline(res)
    check('pair chase 3.51 ATR stays skipped', res[1]['decision'] == 'SKIP_chase_support')
    check('pair chase exactly 3.5 ATR revived', res[2]['decision'] == 'CANDIDATE')
    # BTC itself beyond 3.5 ATR: leads for others but is not revived itself
    res = [row('BTCUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 3.8, 5.0, 4.45),
           row('ETHUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 5.0, 4.45)]
    led, logs = run_pipeline(res)
    check('BTC 3.8 ATR leads but itself stays skipped', led == {'SHORT'} and res[0]['decision'] == 'SKIP_chase_support'
          and res[1]['decision'] == 'CANDIDATE')

    # pair quality still required
    res = [row('BTCUSDT', 'CORE', 'SHORT', 'CANDIDATE', 2.0, 4.0, 4.0),
           row('ETHUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 3.2),          # CORE score < 3.5
           row('DOGEUSDT', 'HIGH', 'SHORT', 'SKIP_chase_atr', 2.0, 4.0, 2.6),             # HIGH ok >= 2.5
           row('SOLUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 4.0, rr=1.8),  # R:R < 2
           row('XRPUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.0, 4.0, 4.0, sl_atr=0.9),  # SL < 1 ATR
           row('LINKUSDT', 'CORE', 'SHORT', 'SKIP_breakout_shallow', 0.6, 4.0, 4.0),      # shallow: never revived
           row('BNBUSDT', 'CORE', 'SHORT', 'SKIP_maker_would_cross', 2.0, 4.0, 4.0)]      # other skip: never revived
    led, logs = run_pipeline(res)
    d = {r['sym']: r['decision'] for r in res}
    check('CORE pair score 3.2 stays skipped', d['ETHUSDT'] == 'SKIP_chase_support', d)
    check('HIGH pair score 2.6 revived', d['DOGEUSDT'] == 'CANDIDATE', d)
    check('R:R 1.8 stays skipped', d['SOLUSDT'] == 'SKIP_chase_support', d)
    check('SL 0.9 ATR stays skipped', d['XRPUSDT'] == 'SKIP_chase_support', d)
    check('shallow never revived', d['LINKUSDT'] == 'SKIP_breakout_shallow', d)
    check('maker_would_cross never revived', d['BNBUSDT'] == 'SKIP_maker_would_cross', d)

    # past parsed from note when field missing
    r = row('ETHUSDT', 'CORE', 'SHORT', 'SKIP_chase_support', 2.5, 4.0, 4.0)
    r['past_atr'] = None
    check('past_atr parsed from note', B.past_atr_of(r) == 2.5)

    # 5) risk halved on top of DD tier
    check('risk mult 0.5 for exception', B.btc_led_risk_mult({'setup': B.BTC_LED_SETUP}) == 0.5)
    check('risk mult 0.5 for flag', B.btc_led_risk_mult({'setup': 'BREAKOUT', 'btc_led_exception': True}) == 0.5)
    check('risk mult 1.0 for normal BREAKOUT', B.btc_led_risk_mult({'setup': 'BREAKOUT'}) == 1.0)
    import risk_tier as RT
    rs_path = Path(__file__).resolve().parent / 'risk_state.json'
    # risk_state.json is runtime state (not in git): fall back to the 04/12 values
    rs = json.load(open(rs_path)) if rs_path.exists() else {
        'wallet': 20.33053618, 'risk_usdt_core': 2.541317, 'risk_usdt_high': 2.541317, 'risk_usdt': 2.541317}
    base = RT.book_cap('CORE', float(rs['wallet']), rs=rs)
    half = base * B.btc_led_risk_mult({'setup': B.BTC_LED_SETUP})
    check('halved budget = 0.5 x tier budget', abs(half - base / 2) < 1e-12, f'{base:.4f} -> {half:.4f}')

    # run_hourly wiring (static check only; never execute run_hourly here)
    src = (Path(__file__).resolve().parent / 'run_hourly.py').read_text()
    i_chase = src.index('_br.apply_btc_led_exception(scan_results, _br.BTC_LED_CHASE_SKIPS')
    i_maker = src.index('# --- maker entry (2026-11-11, t50u)')
    i_clu = src.index("_clu = _br.breakout_cluster_sides(scan_results)")
    i_clu_ex = src.index('_br.apply_btc_led_exception(scan_results, _br.BTC_LED_CLUSTER_SKIPS')
    i_tag = src.index('_br.tag_btc_led_setup(scan_results)')
    i_cand = src.index("candidates = [s for s in scan_results if s['decision']=='CANDIDATE']")
    check('chase revival before maker', i_chase < i_maker)
    check('cluster revival after cluster skip, tag before candidates', i_clu < i_clu_ex < i_tag < i_cand)
    i_rb = src.index('risk_budget = _rt.book_cap(port, wallet, rs=RISK_STATE)')
    i_mult = src.index('risk_budget = risk_budget * _bl_mult')
    i_room = src.index('if room < risk_budget:')
    check('risk halved before daily-room check and sizing', i_rb < i_mult < i_room)
    check('US data / daily stop / book guards still present',
          'elif within_30_us:' in src and 'elif blocked_daily:' in src and 'if _book_failed:' in src)
    pm = (Path(__file__).resolve().parent / 'pos_manage.py').read_text()
    check('pos_manage treats BREAKOUT_BTC_LED as BREAKOUT', pm.count('in br.BREAKOUT_SETUPS') == 2)
    print('ALL OK')


if __name__ == '__main__':
    main()
