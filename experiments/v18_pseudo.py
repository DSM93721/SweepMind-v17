# -*- coding: utf-8 -*-
"""V18: PseudoHelper port (DavidNHill extended pseudo-50/50 detection).

Finds rooted/pseudo links among witnesses needing one mine, chains them, and joins
two chains with a pseudo witness. Used when LongTermRiskHelper finds no pseudo.
Reference: ref_davidnhill/PseudoHelper.java.
"""
import sweep_solver as ss

def _adj(a, b):
    return max(abs(a[0]-b[0]), abs(a[1]-b[1])) == 1

def _assess(link, grid, proven, extra):
    """assessLink: trouble cells (any adjacent square, revealed included, that is
    adjacent to only one of the pair), open sides, dead flags."""
    t1, t2 = link['t1'], link['t2']
    closed1 = True; closed2 = True
    trouble = set()
    for tile in (t1, t2):
        other = t2 if tile == t1 else t1
        for y in ss.neighbors(*tile):
            if y == t1 or y == t2:
                continue
            if y in proven or y in extra:
                continue
            if not _adj(y, other):
                trouble.add(y)
                if tile == t1:
                    closed1 = False
                else:
                    closed2 = False
    link['closed1'] = closed1
    link['closed2'] = closed2
    link['trouble'] = trouble
    link['unavoidable'] = not trouble

def _no_trouble(trouble, area):
    for t in trouble:
        if t in area:
            continue
        cnt = sum(1 for p in area if _adj(t, p))
        if cnt % 2 != 0:
            return False
    return True

def _prefer_living(tiles, dead):
    living = [t for t in tiles if t not in dead]
    return living if living else list(tiles)

def find_pseudo_5050(grid, cons, proven, dead, pe=None, extra=()):
    """Port of PseudoHelper.findPseudo5050. Returns a list of cells to consider
    (living preferred) or None. pe: BoxBelief-like with .tally per cell (box tallies)."""
    proven = set(proven); extra = set(extra)
    links = []
    pseudo_witnesses = []
    for U, n in cons:
        if n != 1:
            continue
        U = list(U)
        if len(U) == 2:
            link = {'t1': U[0], 't2': U[1], 'pseudo': False, 'wsize': 2, 'dead1': False, 'dead2': False}
            _assess(link, grid, proven, extra)
            link['dead1'] = link['t1'] in dead
            link['dead2'] = link['t2'] in dead
            links.append(link)
        else:
            rooted = _find_rooted(U, grid, proven, extra, dead)
            if rooted:
                links.extend(rooted)
            else:
                pseudo_witnesses.append(U)
    # sort: non-pseudo first, then by witness size ascending
    links.sort(key=lambda l: (1 if l['pseudo'] else 0, l['wsize']))
    # unavoidable link: prefer real over pseudo
    for link in links:
        if link['unavoidable'] and not link['pseudo']:
            return _prefer_living([link['t1'], link['t2']], dead)
    for link in links:
        if link['unavoidable']:
            return _prefer_living([link['t1'], link['t2']], dead)
    # chains
    chains = []
    for link in links:
        if link.get('processed') or not (link['closed1'] != link['closed2']):
            continue
        chain = {'whole': [link['t1'], link['t2']], 'living': [], 'pseudo_tiles': [],
                 'trouble': set(link['trouble']), 'pseudo': link['pseudo']}
        open_tile = link['t1'] if not link['closed1'] else link['t2']
        if not link['dead1']:
            chain['living'].append(link['t1'])
            if link['pseudo']:
                chain['pseudo_tiles'].append(link['t1'])
        if not link['dead2']:
            chain['living'].append(link['t2'])
            if link['pseudo']:
                chain['pseudo_tiles'].append(link['t2'])
        link['processed'] = True
        extensions = 0
        no_match = False
        while open_tile is not None and not no_match:
            no_match = True
            for ext in links:
                if ext.get('processed') or (chain['pseudo'] and ext['pseudo']):
                    continue
                if ext['t1'] == open_tile:
                    extensions += 1
                    ext['processed'] = True
                    no_match = False
                    if ext['pseudo']:
                        chain['pseudo'] = True
                        if not ext['dead1']:
                            chain['pseudo_tiles'].append(ext['t1'])
                        if not ext['dead2']:
                            chain['pseudo_tiles'].append(ext['t2'])
                    chain['trouble'] |= ext['trouble']
                    chain['whole'].append(ext['t2'])
                    if not ext['dead2']:
                        chain['living'].append(ext['t2'])
                    if ext['closed2']:
                        if extensions % 2 == 0 and _no_trouble(chain['trouble'], chain['whole']):
                            if ext['pseudo']:
                                return _prefer_living([ext['t1'], ext['t2']], dead)
                            return chain['living']
                        open_tile = None
                    else:
                        open_tile = ext['t2']
                    break
                if ext['t2'] == open_tile:
                    extensions += 1
                    ext['processed'] = True
                    no_match = False
                    if ext['pseudo']:
                        chain['pseudo'] = True
                        if not ext['dead1']:
                            chain['pseudo_tiles'].append(ext['t1'])
                        if not ext['dead2']:
                            chain['pseudo_tiles'].append(ext['t2'])
                    chain['trouble'] |= ext['trouble']
                    chain['whole'].append(ext['t1'])
                    if not ext['dead1']:
                        chain['living'].append(ext['t1'])
                    if ext['closed1']:
                        if extensions % 2 == 0 and _no_trouble(chain['trouble'], chain['whole']):
                            if ext['pseudo']:
                                return _prefer_living([ext['t1'], ext['t2']], dead)
                            return chain['living']
                        open_tile = None
                    else:
                        open_tile = ext['t1']
                    break
        if no_match:
            chain['open'] = open_tile
            chains.append(chain)
    if pe is None:
        return None
    chains.sort(key=lambda ch: 1 if ch['pseudo'] else 0)
    for U in pseudo_witnesses:
        c1 = c2 = None
        tally1 = tally2 = None
        for tile in U:
            for ch in chains:
                if ch.get('open') == tile:
                    if c1 is None:
                        c1 = ch
                        tally1 = pe.tally.get(tile)
                        break
                    else:
                        c2 = ch
                        tally2 = pe.tally.get(tile)
                        break
            if c2 is not None:
                break
        if c1 is None or c2 is None or tally1 is None or tally2 is None:
            continue
        linker = {'t1': c1['open'], 't2': c2['open'], 'trouble': set(), 'closed1': True, 'closed2': True}
        _assess(linker, grid, proven, extra)
        whole = list(c1['whole']) + list(c2['whole'])
        trouble = set(linker['trouble']) | c1['trouble'] | c2['trouble']
        if len(whole) % 2 == 0 and _no_trouble(trouble, whole):
            if c1['pseudo'] and c2['pseudo']:
                lowest = min(tally1, tally2)
                if any((pe.tally.get(t) or 10**30) < lowest for t in whole):
                    continue
            if tally1 == tally2:
                return _prefer_living([c1['open'], c2['open']], dead)
            if tally1 < tally2:
                return [c1['open']]
            return [c2['open']]
    return None

def _find_rooted(U, grid, proven, extra, dead):
    """findRootedLinks: adjacent pairs within the witness (above / right), pseudo links
    with at least one closed end and at least one living tile."""
    out = []
    cells = set(U)
    for t1 in U:
        for t2 in U:
            if t1 == t2:
                continue
            if t2 == (t1[0], t1[1] - 1) or t2 == (t1[0] + 1, t1[1]):
                link = {'t1': t1, 't2': t2, 'pseudo': True, 'wsize': len(U),
                        'dead1': t1 in dead, 'dead2': t2 in dead}
                _assess(link, grid, proven, extra)
                if (link['closed1'] or link['closed2']) and (not link['dead1'] or not link['dead2']):
                    out.append(link)
    return out
