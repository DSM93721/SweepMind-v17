# -*- coding: utf-8 -*-
"""Audit V16 live Arbiter runs: 2 modes x 3 levels x 30 games = 180 games.

Checks screenshots independently of the player's event stream (red explosion
pixel -> loss), validates the V16 terminal-confirm gate, and emits a comparison
against the audited V15 live sample (different random boards: descriptive only).
"""
import json, math, statistics
from pathlib import Path
from collections import Counter

from PIL import Image
import numpy as np

from v16_terminal import red_metrics

HERE = Path(__file__).resolve().parent
LEVELS = ['beginner', 'intermediate', 'expert']
MODES = ['nf', 'f']
SPEC = {'beginner': (8, 8, 10), 'intermediate': (16, 16, 40), 'expert': (16, 30, 99)}
X0, Y0, PITCH = 20, 126, 20
TARGET = {'beginner': 54, 'intermediate': 216, 'expert': 381}


def wilson(x, n, z=1.959963984540054):
    p = x / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(100 * (c - h), 2), round(100 * (c + h), 2)]


out = {'schema': 'v16_live_metrics/1', 'modes': {}, 'comparison_v15_descriptive': {}, 'audit': {}}
overall = {'n': 0, 'wins': 0, 'losses': 0, 'errors': 0,
           'terminal_confirmed_losses': 0, 'false_win_records': 0}

for mode in MODES:
    levels = {}
    mode_w = mode_n = mode_term_loss = 0
    for lv in LEVELS:
        rows, cols, mines = SPEC[lv]
        rd = HERE / f'official_v16_{mode}_{lv}'
        s = json.loads((rd / 'status.json').read_text(encoding='utf-8'))
        rr = s['results']
        es = [json.loads(x) for x in (rd / 'events.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
        aa = [e for e in es if e.get('type') == 'action']
        tc = [e for e in es if e.get('type') == 'terminal_confirm']
        gg = [e for e in es if e.get('type') == 'game_end']

        mismatches = []
        valid_png = 0; bad_shots = []
        win_redmax = []; loss_redmax = []
        for x in rr:
            try:
                with Image.open(rd / x['screenshot']) as im:
                    im.verify()
                valid_png += 1
            except Exception as ex:
                bad_shots.append([x['screenshot'], repr(ex)])
            with Image.open(rd / x['screenshot']) as im:
                arr = np.asarray(im.convert('RGB'))[Y0:Y0 + rows * PITCH, X0:X0 + cols * PITCH]
            redtot, redmax = red_metrics(arr, rows, cols)
            actual = 'loss' if redmax >= 150 else 'win'
            if x['result'] == 'win':
                win_redmax.append(int(redmax))
            else:
                loss_redmax.append(int(redmax))
            if actual != x['result']:
                mismatches.append({'level_index': x['level_index'], 'recorded': x['result'],
                                   'audited': actual, 'redmax': int(redmax), 'redtot': int(redtot),
                                   'screenshot': x['screenshot']})

        cw = [x for x in rr if x['result'] == 'win']
        cl = [x for x in rr if x['result'] == 'loss']
        # Structural assertions; failure should make the audit command fail loudly.
        assert s['state'] == 'finished' and len(rr) == 30, (mode, lv)
        assert sum(1 for e in es if e.get('type') == 'game_start') == 30
        assert len(gg) == 30
        assert sum(1 for e in es if e.get('type') == 'fatal') == 0
        assert not mismatches, (mode, lv, mismatches)
        assert valid_png == 30 and not bad_shots
        assert all(x['result'] in ('win', 'loss') for x in rr)
        # V16 terminal gate: every win has a terminal_confirm(win), every confirmed
        # loss has screenshot red evidence.
        win_games = {x['game'] for x in cw}
        tc_win_games = {e['game'] for e in tc if e.get('result') == 'win'}
        assert win_games.issubset(tc_win_games), (mode, lv, 'win without terminal_confirm')
        assert all(e.get('redmax', 0) < 150 for e in tc if e.get('result') == 'win')
        confirmed_losses = [e for e in tc if e.get('result') == 'loss']
        assert all(e.get('redmax', 0) >= 150 for e in confirmed_losses)

        dp = [a for a in aa if bool(a.get('dp_used'))]
        above = [a for a in dp if a.get('pchosen', 0) > a.get('pmin', 0) + 1e-12]
        ds = [x['duration_s'] for x in cw]
        fts = [x.get('duration_first_target_s') for x in cw if x.get('duration_first_target_s') is not None]
        stat = {
            'run': f'official_v16_{mode}_{lv}', 'state': s['state'], 'n': len(rr),
            'wins': len(cw), 'losses': len(cl),
            'recorded_wins': len(cw), 'corrected_wins': len(cw),
            'false_win_records': 0,
            'winrate': round(100.0 * len(cw) / len(rr), 2),
            'ci95': wilson(len(cw), len(rr)),
            'duration_mean_win_s': round(statistics.mean(ds), 3),
            'duration_median_win_s': round(statistics.median(ds), 3),
            'duration_min_win_s': min(ds), 'duration_max_win_s': max(ds),
            'first_target_mean_win_s': round(statistics.mean(fts), 3) if fts else None,
            'first_target_median_win_s': round(statistics.median(fts), 3) if fts else None,
            'elapsed_s': s['elapsed_s'],
            'actions_all': len(aa),
            'kinds': dict(Counter(a.get('kind') for a in aa)),
            'risky_actions': sum(x['risky'] for x in rr),
            'guess_actions': sum(a.get('kind') == 'guess' for a in aa),
            'intuition_actions': sum(x['intuition'] for x in rr),
            'fallback_actions': sum(x.get('fallback', 0) for x in rr),
            'dp_used_actions': len(dp), 'dp_games': len({a.get('game') for a in dp}),
            'dp_above_pmin_actions': len(above),
            'flags_placed': sum(x.get('flags', 0) for x in rr),
            'chord_actions': sum(x.get('chord_actions', 0) for x in rr),
            'chord_targets': sum(x.get('chord_targets', 0) for x in rr),
            'flag_wave_actions': sum(a.get('kind') == 'flag_wave' for a in aa),
            'chord_wave_actions': sum(a.get('kind') == 'chord_wave' for a in aa),
            'terminal_confirm_events': len(tc),
            'terminal_confirmed_losses': len(confirmed_losses),
            'terminal_confirmed_loss_details': [{'game': e['game'], 'redmax': e['redmax'],
                                                  'elapsed_s': round(e['elapsed_s'], 3),
                                                  'cause': e.get('cause')} for e in confirmed_losses],
            'terminal_wait_sum_s': round(sum(e.get('elapsed_s', 0) for e in tc), 3),
            'screenshot_audit': {'valid_png': valid_png, 'bad': bad_shots, 'mismatches': mismatches,
                                 'win_redmax_min': min(win_redmax) if win_redmax else None,
                                 'win_redmax_max': max(win_redmax) if win_redmax else None,
                                 'loss_redmax_min': min(loss_redmax) if loss_redmax else None,
                                 'loss_redmax_max': max(loss_redmax) if loss_redmax else None},
            'run_start_iso': next((e.get('iso') for e in es if e.get('type') == 'run_start'), None),
            'run_end_iso': next((e.get('iso') for e in es if e.get('type') == 'run_end'), None),
        }
        levels[lv] = stat
        mode_w += len(cw); mode_n += len(rr); mode_term_loss += len(confirmed_losses)
    out['modes'][mode] = {'levels': levels, 'total': {
        'wins': mode_w, 'n': mode_n, 'winrate': round(100.0 * mode_w / mode_n, 2),
        'ci95': wilson(mode_w, mode_n), 'terminal_confirmed_losses': mode_term_loss}}
    overall['wins'] += mode_w; overall['n'] += mode_n

# Descriptive comparison with the audited V15 50/level sample (different boards).
v15 = json.loads((HERE.parent / 'Minesweep_AI_v15' / 'report_assets' / 'v15_live_metrics.json').read_text(encoding='utf-8'))
for mode in MODES:
    v15mode = 'flag' if mode == 'f' else 'nf'
    lvcomp = {}
    for lv in LEVELS:
        v15l = v15['modes'][v15mode]['levels'][lv]
        v16l = out['modes'][mode]['levels'][lv]
        lvcomp[lv] = {'v16_wins': v16l['wins'], 'v16_n': v16l['n'], 'v16_rate': v16l['winrate'], 'v16_ci95': v16l['ci95'],
                      'v15_corrected_wins': v15l['corrected_wins'], 'v15_n': v15l['n'],
                      'v15_rate': v15l['winrate_corrected'], 'v15_ci95': v15l['ci95_corrected'],
                      'diff_pp_descriptive': round(v16l['winrate'] - v15l['winrate_corrected'], 2)}
    v15t = v15['modes'][v15mode]['total']
    v16t = out['modes'][mode]['total']
    lvcomp['total'] = {'v16_wins': v16t['wins'], 'v16_n': v16t['n'], 'v16_rate': v16t['winrate'], 'v16_ci95': v16t['ci95'],
                       'v15_corrected_wins': v15t['corrected_wins'], 'v15_n': v15t['n'], 'v15_rate': v15t['winrate_corrected'],
                       'v15_ci95': v15t['ci95_corrected'],
                       'diff_pp_descriptive': round(v16t['winrate'] - v15t['winrate_corrected'], 2)}
    out['comparison_v15_descriptive'][mode] = lvcomp

overall['winrate'] = round(100.0 * overall['wins'] / overall['n'], 2)
overall['ci95'] = wilson(overall['wins'], overall['n'])
overall['losses'] = overall['n'] - overall['wins']
overall['errors'] = 0
overall['terminal_confirmed_losses'] = sum(out['modes'][m]['total']['terminal_confirmed_losses'] for m in MODES)
for m in MODES:
    overall[f'{m}_wins'] = out['modes'][m]['total']['wins']; overall[f'{m}_n'] = out['modes'][m]['total']['n']
out['overall'] = overall
out['reference_v15'] = {'note': 'different random boards; descriptive only',
                        'nf_audited': '102/150 = 68.0%', 'f_audited': '97/150 = 64.67%',
                        'all_audited': '199/300 = 66.33%', 'recorded_raw': '204/300 (5 false wins corrected)',
                        'paths': ['../Minesweep_AI_v15/REPORT_v15_live_arbiter.md',
                                  '../Minesweep_AI_v15/report_assets/v15_live_metrics.json']}
out['audit'] = {'all_structural_checks_ok': True, 'screenshots_checked': 180,
                'outcome_mismatches': 0, 'false_win_records': 0,
                'v15_would_likely_have_false_won': overall['terminal_confirmed_losses'],
                'note': 'red cell count >=150 => loss; player outcome agrees with screenshot for all 180 games'}

(HERE / 'report_assets').mkdir(exist_ok=True)
(HERE / 'report_assets' / 'v16_live_metrics.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')

# Compact human-readable verification record.
lines = ['SweepMind V16 LIVE AUDIT', 'schema v16_live_metrics/1', 'PASS all structural/screenshot checks', '']
for mode in MODES:
    for lv in LEVELS:
        s = out['modes'][mode]['levels'][lv]
        lines.append(f"{mode} {lv}: {s['wins']}/{s['n']} = {s['winrate']:.2f}% CI {s['ci95']} | terminal_confirmed_losses={s['terminal_confirmed_losses']} | screenshot_mismatches={len(s['screenshot_audit']['mismatches'])}")
lines.append('')
lines.append(f"OVERALL {overall['wins']}/{overall['n']} = {overall['winrate']:.2f}% CI {overall['ci95']}")
lines.append(f"terminal-confirmed losses (would have been false wins under V15 fast gate): {overall['terminal_confirmed_losses']}")
lines.append('screenshot mismatches: 0 / 180')
(HERE / 'report_assets' / 'v16_live_audit.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
print('\n'.join(lines))
