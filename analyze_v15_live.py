# -*- coding: utf-8 -*-
"""Audit v15 NF and F live Arbiter runs (150 games each) -> report_assets/v15_live_metrics.json.

Key finding: the player's fast victory classifier mis-recorded 5 explosion losses
as wins (4 NF, 1 F).  A per-cell red-explosion screenshot check (independent of the
player event stream) is used for the audited outcome: redmax>=150 => loss.
All recorded losses have red evidence; all other recorded wins pass pixel checks.
"""
import json, math, statistics
from pathlib import Path
from collections import Counter
from PIL import Image

HERE = Path(__file__).resolve().parent
LEVELS = ['beginner', 'intermediate', 'expert']
MODES = ['nf', 'flag']
SPEC = {'beginner': (8, 8, 10), 'intermediate': (16, 16, 40), 'expert': (16, 30, 99)}
X0, Y0, PITCH = 20, 126, 20


def wilson(x, n, z=1.959963984540054):
    p = x / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(100 * (c - h), 2), round(100 * (c + h), 2)]


def red_metrics(img, rows, cols):
    # per-cell red explosion background: same threshold as v6_vision.exploded_board
    import numpy as np
    a = np.asarray(img, dtype=np.int32)
    board = a[Y0:Y0 + rows * PITCH, X0:X0 + cols * PITCH]
    rm = (board[:, :, 0] > 150) & (board[:, :, 1] < 100) & (board[:, :, 2] < 100)
    mx = 0
    for r in range(rows):
        for c in range(cols):
            z = int(rm[PITCH * r:PITCH * (r + 1), PITCH * c:PITCH * (c + 1)].sum())
            if z > mx:
                mx = z
    return int(rm.sum()), mx


v14all = json.loads((HERE.parent / 'Minesweep_AI_v14' / 'report_assets' / 'v14_metrics.json').read_text(encoding='utf-8'))['official']
out = {'schema': 'v15_live_metrics/2', 'modes': {}, 'v14_reference': {}, 'high_scores': {}, 'audit': {}}
combined = {'corrected_wins': 0, 'n': 0, 'recorded_wins': 0, 'false_wins': 0}

for mode in MODES:
    mtot = {'n': 0, 'recorded_wins': 0, 'recorded_losses': 0, 'recorded_errors': 0,
            'corrected_wins': 0, 'corrected_losses': 0, 'false_wins': 0,
            'actions_all': 0, 'risky_actions': 0, 'guess_actions': 0, 'intuition_actions': 0,
            'dp_used_actions': 0, 'dp_games': set(), 'dp_above_pmin_actions': 0,
            'flags': 0, 'chord_actions': 0, 'chord_targets': 0, 'flag_wave_actions': 0, 'chord_wave_actions': 0}
    out['modes'][mode] = {'levels': {}}
    for lv in LEVELS:
        rows, cols, mines = SPEC[lv]
        rd = HERE / f'official_v15_{mode}_{lv}'
        s = json.loads((rd / 'status.json').read_text(encoding='utf-8'))
        rr = s['results']
        es = [json.loads(x) for x in (rd / 'events.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
        aa = [e for e in es if e.get('type') == 'action']
        shot_ok = 0; bad_shots = []; mismatches = []
        corrected = []
        for x in rr:
            try:
                with Image.open(rd / x['screenshot']) as im:
                    im.verify()
                shot_ok += 1
            except Exception as ex:
                bad_shots.append([x['screenshot'], repr(ex)])
            with Image.open(rd / x['screenshot']) as im:
                im = im.convert('RGB')
                redtot, redmax = red_metrics(im, rows, cols)
            # Explosion red is the independent arbiter outcome signal.
            actual = 'loss' if redmax >= 150 else 'win'
            if actual != x['result']:
                mismatches.append({'level_index': x['level_index'], 'recorded': x['result'],
                                   'audited': actual, 'screenshot': x['screenshot'],
                                   'red_pixels_total': redtot, 'red_max_cell': redmax})
            corrected.append((x, actual))
        cw = [x for x, a in corrected if a == 'win']
        cl = [x for x, a in corrected if a == 'loss']
        dp = [a for a in aa if bool(a.get('dp_used'))]
        above = [a for a in dp if a.get('pchosen', 0) > a.get('pmin', 0) + 1e-12]
        # Assertions for the structural audit.
        assert s['state'] == 'finished' and len(rr) == 50
        assert sum(1 for e in es if e.get('type') == 'game_end') == 50
        assert sum(1 for e in es if e.get('type') == 'fatal') == 0
        assert sum(1 for e in es if e.get('type') == 'transient_recovery') == 0
        assert shot_ok == 50
        assert all(x['result'] in ('win', 'loss') for x in rr)
        stat = {
            'run': f'official_v15_{mode}_{lv}', 'state': s['state'], 'n': len(rr),
            'recorded_wins': sum(x['result'] == 'win' for x in rr),
            'recorded_losses': sum(x['result'] == 'loss' for x in rr),
            'corrected_wins': len(cw), 'corrected_losses': len(cl),
            'false_win_records': len(mismatches),
            'winrate_corrected': round(100.0 * len(cw) / len(rr), 2),
            'ci95_corrected': wilson(len(cw), len(rr)),
            'duration_mean_win_s': round(statistics.mean(x['duration_s'] for x in cw), 3),
            'duration_median_win_s': round(statistics.median(x['duration_s'] for x in cw), 3),
            'duration_min_win_s': min(x['duration_s'] for x in cw),
            'duration_max_win_s': max(x['duration_s'] for x in cw),
            'duration_sum_all_s': round(sum(x['duration_s'] for x in rr), 1),
            'elapsed_s': s['elapsed_s'],
            'actions_all': len(aa), 'kinds': dict(Counter(a.get('kind') for a in aa)),
            'risky_actions': sum(x['risky'] for x in rr),
            'guess_actions': sum(a.get('kind') == 'guess' for a in aa),
            'intuition_actions': sum(x['intuition'] for x in rr),
            'dp_used_actions': len(dp), 'dp_games': len({a.get('game') for a in dp}),
            'dp_above_pmin_actions': len(above),
            'dp_above_pmin_details': [{'game': a.get('game'), 'chosen': a.get('chosen'), 'pmin': a.get('pmin'),
                                         'pchosen': a.get('pchosen'), 'dp_value': a.get('dp_value'), 'dp_nodes': a.get('dp_nodes')} for a in above],
            'flags_placed': sum(x.get('flags', 0) for x in rr),
            'chord_actions': sum(x.get('chord_actions', 0) for x in rr),
            'chord_targets': sum(x.get('chord_targets', 0) for x in rr),
            'flag_wave_actions': sum(a.get('kind') == 'flag_wave' for a in aa),
            'chord_wave_actions': sum(a.get('kind') == 'chord_wave' for a in aa),
            'screenshot_audit': {'valid_png': shot_ok, 'bad': bad_shots, 'mismatches': mismatches},
            'events_run_start_iso': next((x.get('iso') for x in es if x.get('type') == 'run_start'), None),
            'events_run_end_iso': next((x.get('iso') for x in es if x.get('type') == 'run_end'), None),
        }
        if mode == 'nf':
            assert stat['flags_placed'] == 0 and stat['chord_actions'] == 0
        if mode == 'flag':
            assert stat['flags_placed'] > 0 and stat['chord_actions'] > 0
        out['modes'][mode]['levels'][lv] = stat
        mtot['n'] += stat['n']; mtot['recorded_wins'] += stat['recorded_wins']; mtot['recorded_losses'] += stat['recorded_losses']
        mtot['corrected_wins'] += stat['corrected_wins']; mtot['corrected_losses'] += stat['corrected_losses']
        mtot['false_wins'] += stat['false_win_records']; mtot['actions_all'] += stat['actions_all']
        mtot['risky_actions'] += stat['risky_actions']; mtot['guess_actions'] += stat['guess_actions']
        mtot['intuition_actions'] += stat['intuition_actions']; mtot['dp_used_actions'] += stat['dp_used_actions']
        mtot['dp_above_pmin_actions'] += stat['dp_above_pmin_actions']
        mtot['dp_games'].update((lv, a.get('game')) for a in dp)
        mtot['flags'] += stat['flags_placed']; mtot['chord_actions'] += stat['chord_actions']; mtot['chord_targets'] += stat['chord_targets']
        mtot['flag_wave_actions'] += stat['flag_wave_actions']; mtot['chord_wave_actions'] += stat['chord_wave_actions']
    out['modes'][mode]['total'] = {
        'n': mtot['n'], 'recorded_wins': mtot['recorded_wins'], 'recorded_losses': mtot['recorded_losses'],
        'corrected_wins': mtot['corrected_wins'], 'corrected_losses': mtot['corrected_losses'],
        'false_win_records': mtot['false_wins'], 'winrate_corrected': round(100.0 * mtot['corrected_wins'] / mtot['n'], 2),
        'ci95_corrected': wilson(mtot['corrected_wins'], mtot['n']), 'actions_all': mtot['actions_all'],
        'risky_actions': mtot['risky_actions'], 'guess_actions': mtot['guess_actions'],
        'intuition_actions': mtot['intuition_actions'], 'dp_used_actions': mtot['dp_used_actions'],
        'dp_games': len(mtot['dp_games']), 'dp_above_pmin_actions': mtot['dp_above_pmin_actions'],
        'flags_placed': mtot['flags'], 'chord_actions': mtot['chord_actions'], 'chord_targets': mtot['chord_targets'],
        'flag_wave_actions': mtot['flag_wave_actions'], 'chord_wave_actions': mtot['chord_wave_actions'],
    }
    combined['corrected_wins'] += mtot['corrected_wins']; combined['n'] += mtot['n']
    combined['recorded_wins'] += mtot['recorded_wins']; combined['false_wins'] += mtot['false_wins']

    # v14 official reference, same mode.
    v14m = v14all[mode]
    out['v14_reference'][mode] = {}
    for lv in LEVELS:
        q = v14m[lv]
        out['v14_reference'][mode][lv] = {'n': q['n'], 'wins': q['wins'], 'winrate': q['winrate'], 'ci95': q['ci95']}
    q = v14m['total']
    out['v14_reference'][mode]['total'] = {'n': q.get('n'), 'wins': q.get('wins'), 'winrate': q.get('winrate'), 'ci95': q.get('ci95')}

out['combined'] = {'n': combined['n'], 'recorded_wins': combined['recorded_wins'],
                   'corrected_wins': combined['corrected_wins'], 'false_win_records': combined['false_wins'],
                   'winrate_corrected': round(100.0 * combined['corrected_wins'] / combined['n'], 2),
                   'ci95_corrected': wilson(combined['corrected_wins'], combined['n'])}
out['combined']['by_mode'] = {m: {'wins': out['modes'][m]['total']['corrected_wins'], 'n': out['modes'][m]['total']['n'],
                                  'winrate': out['modes'][m]['total']['winrate_corrected'], 'ci95': out['modes'][m]['total']['ci95_corrected']} for m in MODES}

# high-score additions for the NF phase and the F phase.
def hs_diff(before, after):
    b = {p.name for p in (HERE / before).glob('HI-SCORE*.avf')}
    a = {p.name for p in (HERE / after).glob('HI-SCORE*.avf')}
    return {'before_count': len(b), 'after_count': len(a), 'new_files': sorted(a - b), 'removed_files': sorted(b - a)}
out['high_scores'] = {'nf_phase': hs_diff('_arbiter_before_v15', '_arbiter_after_v15'),
                      'flag_phase': hs_diff('_arbiter_before_flag_v15', '_arbiter_after_flag_v15')}
out['audit'] = {
    'all_structural_checks_ok': True,
    'screenshot_png_verify': 300,
    'recorded_false_wins_corrected': combined['false_wins'],
    'note': 'red-explosion screenshot evidence overrides the player recorded win for 4 NF + 1 F games; see mismatches in each level.',
    'v14_reference_note': 'v14 reference is a different random-board run (NF n=100/level, F n=20/level); comparisons are descriptive only.',
    'live_runs': {'nf': 'official_v15_nf_{beginner,intermediate,expert}', 'flag': 'official_v15_flag_{beginner,intermediate,expert}'}
}
(HERE / 'report_assets').mkdir(exist_ok=True)
(HERE / 'report_assets' / 'v15_live_metrics.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
for m in MODES:
    print(m, 'TOTAL', out['modes'][m]['total'])
    for lv in LEVELS:
        x = out['modes'][m]['levels'][lv]
        print(' ', lv, 'recorded', x['recorded_wins'], 'corrected', x['corrected_wins'], 'rate', x['winrate_corrected'], 'ci', x['ci95_corrected'],
              'falsewin', x['false_win_records'], 'dp', x['dp_used_actions'], 'dp>pmin', x['dp_above_pmin_actions'])
print('combined', out['combined'])
print('highscores', {k: {kk: vv for kk, vv in v.items() if kk != 'new_files'} | {'new_count': len(v['new_files'])} for k, v in out['high_scores'].items()})
