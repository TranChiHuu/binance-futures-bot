#!/usr/bin/env python3
"""2026-12-12 ARB false close: a just-filled maker entry missing from positionRisk must not be
journaled as closed and its SL/TP must not be deleted. No live API calls."""
import json, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pos_manage as pm


def check(name, cond, detail=''):
    if not cond:
        raise AssertionError(f'FAIL {name}: {detail}')
    print('OK', name, detail)


def setup_tmp():
    tmp = Path(tempfile.mkdtemp(prefix='falseclose_'))
    pm.D = str(tmp); pm.STATE = str(tmp / 'pos_state.json')
    pm.LESSONS = str(tmp / 'lessons.json'); pm.JOURNAL = str(tmp / 'trade_journal.jsonl')
    pm.tg = lambda *a, **k: 'dry'
    pm.excursions = lambda *a, **k: (None, None)
    pm.last_closed_1h = lambda sym: 0.0979   # below lvl 0.09936: invalid-level path active
    pm.pub = lambda *a, **k: {}
    return tmp


ARB = {'symbol': 'ARBUSDT', 'book': 'HIGH', 'setup': 'BREAKOUT', 'side': 'LONG', 'entry': 0.10124,
       'sl': 0.09673, 'tp1': 0.108, 'tp2': 0.11926, 'qty': 271.7, 'opened_ms': 1797050073635 - 900000,
       'pending_limit': True, 'maker': True, 'note': 'lvl=0.09936 past=1.13ATR'}
ENTRY_FILL = [{'side': 'BUY', 'qty': '271.7', 'price': '0.10124', 'realizedPnl': '0', 'commission': '0.0055',
               'time': 1797050073635}]
EXIT_FILL = [{'side': 'SELL', 'qty': '271.7', 'price': '0.09673', 'realizedPnl': '-1.2253', 'commission': '0.0145',
              'time': 1797060000000}]
ALGOS = [{'symbol': 'ARBUSDT', 'algoId': 1, 'orderType': 'STOP_MARKET', 'triggerPrice': '0.09673'},
         {'symbol': 'ARBUSDT', 'algoId': 2, 'orderType': 'TAKE_PROFIT_MARKET', 'triggerPrice': '0.108'},
         {'symbol': 'ARBUSDT', 'algoId': 3, 'orderType': 'TAKE_PROFIT_MARKET', 'triggerPrice': '0.11926'}]


def test_helper():
    check('entry only -> still open', pm.still_open_by_fills(ARB, ENTRY_FILL))
    check('entry+exit -> flat', not pm.still_open_by_fills(ARB, ENTRY_FILL + EXIT_FILL))
    check('adopted (exit only) -> not blocked', not pm.still_open_by_fills(ARB, EXIT_FILL))
    half = [dict(EXIT_FILL[0], qty='135.8')]
    check('partial exit -> still open', pm.still_open_by_fills(ARB, ENTRY_FILL + half))


def run_manage(fills):
    tmp = setup_tmp()
    Path(pm.STATE).write_text(json.dumps({'ARBUSDT': dict(ARB)}))
    deletes = []

    def sc(path, params=None, method='GET'):
        if 'positionRisk' in path: return []          # transient: position not visible
        if 'openAlgoOrders' in path: return ALGOS
        if 'openOrders' in path: return []            # maker limit already filled
        if 'userTrades' in path: return fills
        if method == 'DELETE': deletes.append(dict(params or {})); return {'code': 200}
        return {}
    ev = pm.manage_positions(sc, dry=False, log=lambda *a: None)
    jp = Path(pm.JOURNAL)
    lines = jp.read_text().splitlines() if jp.exists() else []
    st = json.loads(Path(pm.STATE).read_text())
    return ev, deletes, lines, st


def test_manage_false_close():
    ev, deletes, lines, st = run_manage(ENTRY_FILL)
    check('no CLOSED event', not any(e.get('event') == 'CLOSED' for e in ev), ev)
    check('no algo deleted', not deletes, deletes)
    check('journal untouched', not lines, lines)
    check('state kept with SL meta', st.get('ARBUSDT', {}).get('sl') == 0.09673, st)


def test_manage_real_close():
    ev, deletes, lines, st = run_manage(ENTRY_FILL + EXIT_FILL)
    check('real close journaled', len(lines) == 1 and json.loads(lines[0])['exit_reason'] == 'SL', lines)
    check('leftover algos cleaned', len(deletes) == 3, deletes)
    check('state dropped', 'ARBUSDT' not in st, st)


def test_invalid_level_unfilled_still_cancels():
    setup_tmp()
    Path(pm.STATE).write_text(json.dumps({'ARBUSDT': dict(ARB)}))
    dels = []
    def sc(path, params=None, method='GET'):
        if 'positionRisk' in path: return []
        if 'openAlgoOrders' in path: return ALGOS
        if 'openOrders' in path: return [{'type': 'LIMIT', 'orderId': 77, 'reduceOnly': False}]
        if 'userTrades' in path: return []
        if method == 'DELETE': dels.append(dict(params or {})); return {'code': 200}
        return {}
    ev = pm.manage_positions(sc, dry=False, log=lambda *a: None)
    check('unfilled maker cancelled on invalid level',
          any(e.get('event') == 'MAKER_CANCELLED_invalid_level' for e in ev) and len(dels) == 4, (ev, dels))


if __name__ == '__main__':
    test_helper(); test_manage_false_close(); test_manage_real_close(); test_invalid_level_unfilled_still_cancels()
    print('ALL OK')
