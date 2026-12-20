"""SweepMind v16 Arbiter player.

V16 adds a conservative terminal-confirmation gate to the v15 player: a transient
explosion-animation frame cannot be accepted as a win.  Everything else (input,
flags/chords, solver and policy) is inherited from v15.
"""
import ctypes,time,json,os,sys,argparse,traceback
from pathlib import Path
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import win32gui,win32con,win32api,win32process
import numpy as np
from PIL import Image
from v6_vision import FastBoard,FastScreen,find_arbiter,classify_board,exploded_board,X0,Y0,PITCH
from v5_engine import LEVELS,FIRST,order_safe
from v11_policy import choose_guess_v11
from v13_policy import choose_guess_v13
from v17_policy import choose_guess_v17 as choose_guess_v15
from v11_belief import ExactBelief
from v12_latent import make_cloud,select_intuition,LatentCloud,cloud_seed
from v12_1_calibrator import calibrated_decision
from v12_4_pace import classify_race,choose_rush_exact
from v9_engine import get_nets
import sweep_solver as ss
from exact_budget import exact_mine_probs
from v16_terminal import TerminalConfirmer, red_metrics
HERE=Path(__file__).resolve().parent
def now(): return time.time()
def iso(t=None): return time.strftime('%Y-%m-%dT%H:%M:%S%z',time.localtime(t if t is not None else now()))

class ArbiterIO:
    def __init__(self):
        self.h=find_arbiter(); self.board=FastBoard(self.h); self.full=FastScreen(self.h)
        rc=win32gui.GetWindowRect(self.h); self.origin=(rc[0]+30,rc[1]+136)
    def front(self):
        win32gui.ShowWindow(self.h,win32con.SW_RESTORE)
        win32gui.SetWindowPos(self.h,win32con.HWND_TOPMOST,0,0,0,0,win32con.SWP_NOMOVE|win32con.SWP_NOSIZE)
        ctypes.windll.user32.SetForegroundWindow(self.h); time.sleep(.06)
        rc=win32gui.GetWindowRect(self.h); self.origin=(rc[0]+30,rc[1]+136); return rc
    def full_img(self):
        a=self.full.grab(); return Image.fromarray(np.ascontiguousarray(a),'RGB')
    def press(self,vk):
        win32api.keybd_event(vk,0,0,0); time.sleep(.012); win32api.keybd_event(vk,0,win32con.KEYEVENTF_KEYUP,0); time.sleep(.02)
    def dismiss_popups(self):
        pid=win32process.GetWindowThreadProcessId(self.h)[1]; pop=[]
        win32gui.EnumWindows(lambda w,p: (pop.append(w) if win32gui.IsWindowVisible(w) and win32process.GetWindowThreadProcessId(w)[1]==pid and win32gui.GetClassName(w)=='Tlhs_gain' else None) or True,None)
        for w in pop:
            kids=[]; win32gui.EnumChildWindows(w,lambda ch,p: kids.append(ch) or True,None)
            btns=[ch for ch in kids if win32gui.GetClassName(ch)=='Button' and win32gui.GetWindowText(ch).replace('&','').strip().upper()=='OK']
            if btns: win32gui.SendMessage(btns[0],0x00F5,0,0)
            else: win32gui.PostMessage(w,0x0010,0,0)
            time.sleep(.01)
        if pop:
            time.sleep(.02); win32gui.EnableWindow(self.h,True); self.front()
        return len(pop)
    def click_cell(self,r,c):
        x=self.origin[0]+20*c; y=self.origin[1]+20*r
        win32api.SetCursorPos((x,y)); win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN,0,0,0,0); win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
    def right_click_cell(self,r,c):
        x=self.origin[0]+20*c; y=self.origin[1]+20*r
        win32api.SetCursorPos((x,y)); win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTDOWN,0,0,0,0); win32api.mouse_event(win32con.MOUSEEVENTF_RIGHTUP,0,0,0,0)
    def chord_cell(self,r,c):
        x=self.origin[0]+20*c; y=self.origin[1]+20*r
        win32api.SetCursorPos((x,y)); win32api.mouse_event(win32con.MOUSEEVENTF_MIDDLEDOWN,0,0,0,0); win32api.mouse_event(win32con.MOUSEEVENTF_MIDDLEUP,0,0,0,0)
    def wait_fresh(self,level,timeout=2.0):
        rows,cols,mines=LEVELS[level]; self.board.set_shape(rows,cols); end=time.monotonic()+timeout; last=None
        while time.monotonic()<end:
            im=self.board.grab(); g=classify_board(im,rows,cols); last=g
            if int((g==-2).sum())==rows*cols and int((g>=0).sum())==0: return im,g
        raise RuntimeError('board not fresh for '+level+' hidden='+str(None if last is None else int((last==-2).sum())))
    def switch(self,level):
        rows,cols,mines=LEVELS[level]; self.board.set_shape(rows,cols); self.dismiss_popups(); self.front(); code={'beginner':'1','intermediate':'2','expert':'3'}[level]; self.press(ord(code)); return self.wait_fresh(level)
    def new(self,level):
        self.dismiss_popups(); self.front(); self.press(win32con.VK_F2); return self.wait_fresh(level)

class Runner:
    def __init__(self,run_dir,params,plan):
        self.io=ArbiterIO(); self.dir=Path(run_dir); (self.dir/'games').mkdir(parents=True,exist_ok=True); self.params=params; self.plan=plan
        self.events=open(self.dir/'events.jsonl','a',encoding='utf-8'); self.results=[]; self.run_start=None; self.run_end=None; self.game_seq=0; self.level_seq={}
        self.quiet_s=float(params.get('quiet_s',0.18))
        self.solve_budget=float(params.get('time_budget',1.5))
        self.flag_mode=bool(params.get('flag_mode',False))
        self.efficiency_mode=params.get('efficiency_mode')
        self.chord_enabled=bool(params.get('chord_enabled',True))
        self.flag_settle_s=float(params.get('flag_settle_s',0.012))
    def ev(self,typ,**kw):
        rec={'epoch':now(),'mono':time.perf_counter(),'type':typ}; rec.update(kw); rec['iso']=iso(rec['epoch']); self.events.write(json.dumps(rec,ensure_ascii=False)+'\n'); self.events.flush()
    def write_status(self,state='playing'):
        o={'state':state,'run_start_iso':iso(self.run_start) if self.run_start else None,'run_end_iso':iso(self.run_end) if self.run_end else None,'elapsed_s':round((self.run_end or now())-self.run_start,2) if self.run_start else 0,'params':self.params,'quiet_s':self.quiet_s,'results':self.results}
        tmp=self.dir/'status.tmp'; tmp.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8'); os.replace(tmp,self.dir/'status.json')
    def wait_change(self,prev,timeout):
        """Stable-frame gate; return instantly once the classified board is complete.

        The completion test counts revealed cells from the freshly classified
        board.  Once ``opened >= target_safe`` the game is over, so waiting a
        further quiet period cannot improve correctness and only adds latency to
        the measured win time.  All non-winning states still use the original
        change-then-stable gate.
        """
        rows=self.rows; cols=self.cols; target_safe=self.target_safe; end=time.perf_counter()+timeout
        arr=None; g2=None; first_change=None; last=None; first_target=None; last_raw=None
        while time.perf_counter()<end:
            arr=self.io.board.grab(); raw=arr.tobytes(); t=time.perf_counter()
            if raw!=last_raw:
                last_raw=raw; g2=classify_board(arr,rows,cols)
                if first_change is None:
                    if not np.array_equal(g2,prev):
                        first_change=t; last=g2
                        if int((g2>=0).sum())>=target_safe:
                            return arr,g2,{'first_change':first_change,'accept':t,'first_target':t}
                else:
                    if int((g2>=0).sum())>=target_safe:
                        if first_target is None: first_target=t
                        return arr,g2,{'first_change':first_change,'accept':t,'first_target':first_target}
                    if np.array_equal(g2,last) and t-first_change>=self.quiet_s:
                        return arr,g2,{'first_change':first_change,'accept':t,'first_target':first_target}
                    if not np.array_equal(g2,last): last=g2
            elif first_change is not None and t-first_change>=self.quiet_s and np.array_equal(g2,last):
                return arr,g2,{'first_change':first_change,'accept':t,'first_target':first_target}
            time.sleep(0.0004)
        return arr,g2,{'first_change':first_change,'accept':time.perf_counter(),'first_target':first_target}
    def recover_contradiction(self):
        """A fast capture can land on a repeating transient frame of a victory animation.
        Re-read until the board is logically consistent again or is a completed win."""
        end=time.perf_counter()+3.0; last=None
        while time.perf_counter()<end:
            time.sleep(.05); last=self.io.board.grab(); gg=classify_board(last,self.rows,self.cols)
            if int((gg>=0).sum())>=self.target_safe:
                st,_,gg2=self.confirm_terminal(last,gg,'recover_contradiction')
                if st in ('win','loss'): return st,gg2
            s,p,c=ss.logic_state(gg)
            if not isinstance(c,str): return 'normal',gg
        return None,(last if last is not None else g)
    def confirm_terminal(self, arr, g, cause=''):
        """Confirm a suspected terminal frame; never accept a transient as a win."""
        conf=TerminalConfirmer(self.io,self.rows,self.cols,self.target_safe,
                               settle_s=float(self.params.get('terminal_settle_s',0.25)),
                               timeout_s=float(self.params.get('terminal_timeout_s',1.2)))
        st,arr2,g2=conf.confirm(arr,g)
        self.terminal_confirms+=1
        self.terminal_wait_s+=float(conf.last.get('elapsed_s',0.0))
        info=dict(conf.last); info.pop('result',None)
        self.ev('terminal_confirm',game=self.game_seq,cause=cause,result=st,**info)
        return st,arr2,g2
    def play_level(self,level,target):
        rows,cols,mines=LEVELS[level]; target_safe=rows*cols-mines; ss.set_spec(rows,cols,mines); self.level=level; self.rows=rows; self.cols=cols; self.mines=mines; self.target_safe=target_safe
        self.io.switch(level); self.ev('level_start',level=level,target_games=target,rows=rows,cols=cols,mines=mines)
        for k in range(1,target+1):
            arr,g=self.io.wait_fresh(level); self.level_seq[level]=self.level_seq.get(level,0)+1; self.game_seq+=1; idx=self.level_seq[level]
            self.ev('game_start',game=self.game_seq,level=level,level_index=idx,rows=rows,cols=cols,mines=mines,rect=win32gui.GetWindowRect(self.io.h))
            gs=time.perf_counter(); actions=[]; risky=0; fallback=0; intuition=0; safe_clicks=0; result=None; err=None; first_target_t=None
            self.terminal_confirms=0; self.terminal_wait_s=0.0
            flagged=set(); flags_made=0; chord_actions=0; chord_targets=0
            race_mode=None; race_info={}; race_games=0; rush_guesses=0; rush_intuition=0
            r0,c0=self.params.get('first',FIRST[level]); r0,c0=int(r0),int(c0)
            if self.params.get('opening_front', True):
                self.io.front()
            tk=time.perf_counter(); self.io.click_cell(r0,c0); click_dt=time.perf_counter()-tk
            arr2,g2,wc=self.wait_change(g,timeout=.8)
            act={'kind':'opening','cells':[[r0,c0]],'clicks':1,'click_s':round(click_dt,5),'wait_s':round(wc['accept']-tk,5)}; actions.append(act); self.ev('action',game=self.game_seq,**act)
            if wc.get('first_target') is not None: first_target_t=wc['first_target']
            if (arr2 is None) or np.array_equal(g2,g): result='error'; err='opening no change'; g=g2 if g2 is not None else g
            else: g=g2
            while result is None:
                opened=int((g>=0).sum()); hidden=int((g==-2).sum())
                if opened>=target_safe:
                    st,arrc,gc=self.confirm_terminal(None,g,'loop_top')
                    if st=='win': result='win'; g=gc; break
                    if st=='loss': result='loss'; g=gc; break
                    if st=='continue': g=gc; continue
                    result='error'; err='terminal confirmation unresolved'; g=gc; break
                safe,proven,cons=ss.logic_state(g)
                if isinstance(cons,str):
                    self.ev('transient_recovery',game=self.game_seq,opened=int((g>=0).sum()))
                    st,gg=self.recover_contradiction()
                    if st=='win': result='win'; first_target_t=first_target_t or time.perf_counter(); g=gg; break
                    if st=='loss': result='loss'; g=gg; break
                    if st=='normal': g=gg; continue
                    result='error'; err='logic contradiction'; break
                if self.efficiency_mode=='f_eff':
                    from v17_efficiency import best_chord, order_safe_3bv
                    _best=best_chord(g,proven,flagged)
                    if _best is not None:
                        _net,rr,cc,mf,sh=_best
                        if mf:
                            _tk=time.perf_counter()
                            for _a,_b in mf: self.io.right_click_cell(_a,_b)
                            flagged.update(mf); flags_made+=len(mf); time.sleep(self.flag_settle_s)
                            _act={'kind':'flag_wave','cells':[[int(_a),int(_b)] for _a,_b in mf],'clicks':len(mf),'click_s':round(time.perf_counter()-_tk,5)}
                            actions.append(_act); self.ev('action',game=self.game_seq,**_act)
                        _tk=time.perf_counter(); self.io.chord_cell(rr,cc); chord_actions+=1; chord_targets+=len(sh)
                        arr2,g2,wc=self.wait_change(g,timeout=.8+.02*len(sh)); _click_dt=time.perf_counter()-_tk
                        _act={'kind':'chord_wave','clicks':1,'targets':len(sh),'click_s':round(_click_dt,5),'wait_s':round(wc['accept']-_tk,5)}
                        actions.append(_act); self.ev('action',game=self.game_seq,**_act)
                        if wc.get('first_target') is not None and first_target_t is None: first_target_t=wc['first_target']
                        if arr2 is None or np.array_equal(g2,g): result='error'; err='f_eff chord no change'; g=g2 if g2 is not None else g; break
                        if self.io.dismiss_popups():
                            time.sleep(.02); self.io.front(); arr2=self.io.board.grab(); g2=classify_board(arr2,rows,cols)
                        g=g2; continue
                    if safe:
                        cells=order_safe_3bv(safe,proven,g); _a=len(cells); safe_clicks+=_a; _tk=time.perf_counter()
                        for rr,cc in cells: self.io.click_cell(rr,cc)
                        arr2,g2,wc=self.wait_change(g,timeout=.8+.02*_a); _click_dt=time.perf_counter()-_tk
                        _act={'kind':'logic_wave','clicks':_a,'click_s':round(_click_dt,5),'wait_s':round(wc['accept']-_tk,5)}
                        actions.append(_act); self.ev('action',game=self.game_seq,**_act)
                        if wc.get('first_target') is not None and first_target_t is None: first_target_t=wc['first_target']
                        if arr2 is None or np.array_equal(g2,g): result='error'; err='f_eff logic no change'; g=g2 if g2 is not None else g; break
                        if self.io.dismiss_popups():
                            time.sleep(.02); self.io.front(); arr2=self.io.board.grab(); g2=classify_board(arr2,rows,cols)
                        g=g2; continue
                if self.flag_mode:
                    todo=[q for q in sorted(proven) if q not in flagged]
                    if todo:
                        tk=time.perf_counter()
                        for rr,cc in todo: self.io.right_click_cell(rr,cc)
                        fdur=time.perf_counter()-tk; flagged.update(todo); flags_made+=len(todo)
                        time.sleep(self.flag_settle_s)
                        act={'kind':'flag_wave','cells':[[int(a),int(b)] for a,b in todo],'clicks':len(todo),'click_s':round(fdur,5),'wait_s':round(time.perf_counter()-tk,5)}
                        actions.append(act); self.ev('action',game=self.game_seq,**act)
                chord_cells=[]
                if safe and self.flag_mode and self.chord_enabled:
                    for rr in range(rows):
                        for cc in range(cols):
                            vv=int(g[rr,cc])
                            if vv>0:
                                hid=[(ar,ac) for ar,ac in ss.neighbors(rr,cc) if g[ar,ac]==-2]
                                if hid and sum(1 for q in hid if q in flagged)==vv:
                                    rem=[q for q in hid if q not in flagged]
                                    if rem: chord_cells.append((rr,cc,rem))
                if safe:
                    use_chords=bool(chord_cells); n_chord_targets=0
                    if use_chords:
                        n_click=len(chord_cells); n_chord_targets=sum(len(c[2]) for c in chord_cells); tk=time.perf_counter()
                        for rr,cc,_ in chord_cells: self.io.chord_cell(rr,cc)
                        click_dt=time.perf_counter()-tk
                        arr2,g2,wc=self.wait_change(g,timeout=.8+.02*n_chord_targets)
                        chord_actions+=n_click; chord_targets+=n_chord_targets
                    else:
                        cells=order_safe(safe,g); a=len(cells); safe_clicks+=a; tk=time.perf_counter()
                        for rr,cc in cells: self.io.click_cell(rr,cc)
                        click_dt=time.perf_counter()-tk
                        arr2,g2,wc=self.wait_change(g,timeout=.8+.02*a)
                        n_click=a
                    if wc.get('first_target') is not None and first_target_t is None: first_target_t=wc['first_target']
                    if use_chords: act={'kind':'chord_wave','clicks':n_click,'targets':n_chord_targets,'click_s':round(click_dt,5),'wait_s':round(wc['accept']-tk,5)}
                    else: act={'kind':'logic_wave','clicks':n_click,'click_s':round(click_dt,5),'wait_s':round(wc['accept']-tk,5)}
                    actions.append(act); self.ev('action',game=self.game_seq,**act)
                    if arr2 is None or np.array_equal(g2,g): result='error'; err='logic/chord wave no board change'; g=g2 if g2 is not None else g; break
                    if self.io.dismiss_popups():
                        time.sleep(.02); self.io.front(); arr2=self.io.board.grab(); g2=classify_board(arr2,rows,cols)
                    wt=time.perf_counter()+3.0
                    while int((g2>=0).sum())<target_safe and int((g2>=0).sum())<opened and time.perf_counter()<wt:
                        time.sleep(.02); self.io.dismiss_popups(); arr2=self.io.board.grab(); g2=classify_board(arr2,rows,cols)
                    g=g2; continue
                cs=ss.candidates(g,proven)
                if not cs:
                    if opened>=target_safe: result='win'
                    else: result='error'; err='no candidates and not won'
                    break
                st=time.perf_counter(); nodes=-1; probs=None; belief=None
                try:
                    attempt_budget=float(self.params.get('rush_fast_budget',0.30)) if race_mode else self.solve_budget
                    belief=ExactBelief(g,proven,limit=400000,deadline=time.monotonic()+attempt_budget)
                    probs=belief.probs; nodes=belief.nodes
                except Exception as ex: probs=None; belief=None
                solve_s=time.perf_counter()-st
                # v12.4: at the first risky exact state, estimate 3BV from the posterior cloud and elapsed time.
                if probs is not None and race_mode is None and self.params.get('pace_enabled',False):
                    if min(probs[q] for q in cs)>1e-9:
                        race_mode,race_info=classify_race(level,belief,time.perf_counter()-gs,self.params)
                        if race_mode: race_games+=1
                cloud_n=0; cloud_source=''; eligible=0; forced_mines=0; forced_safe=0; escalated=False
                if probs is None:
                    # System-1 intuition + confidence check; if not confident, escalate to longer exact search.
                    pt=time.perf_counter(); cloud0,q0,cloud_source=make_cloud(g,proven,cs,self.params,belief=None); pcell,pest,neligible,forced_mines,forced_safe,cloud,q_final,p_hat=calibrated_decision(g,proven,cons,cs,q0,cloud0,self.params); policy_s=time.perf_counter()-pt
                    ps=np.sort(p_hat); pbest=float(ps[0]); gap=float(ps[1]-ps[0]) if len(ps)>1 else 1.0
                    confident=(pbest<=float(self.params.get('fast_accept_p',0.10))) or (pbest<=float(self.params.get('fast_accept_high_p',0.25)) and gap>=float(self.params.get('fast_accept_gap',0.10)))
                    ext=float(self.params.get('extended_budget',0.0))
                    if (not race_mode) and ext>self.solve_budget:  # V17 gate-off
                        escalated=True; st2=time.perf_counter()
                        try:
                            belief=ExactBelief(g,proven,limit=400000,deadline=time.monotonic()+ext); probs=belief.probs; nodes=belief.nodes
                        except Exception as ex: probs=None; belief=None
                        solve_s+=time.perf_counter()-st2
                    if probs is None:
                        intuition+=1
                        if race_mode: rush_intuition+=1
                        rr,cc=pcell; pmin=float(pest); pchosen=float(pest); source='latent_intuition'; cells=[(rr,cc)]; zeroflag=False; cloud_n=cloud.n; eligible=int(neligible)
                if probs is not None:
                    if escalated: cloud_n=0; cloud_source=''; eligible=0; forced_mines=0; forced_safe=0
                    pmin=min(probs[q] for q in cs)
                    if pmin<=1e-9:
                        cells=[(a,b) for a,b in cs if probs[a,b]<=1e-9]; rr,cc=cells[0]; source='exact_safe_wave'; zeroflag=True; policy_s=0.0; pchosen=0.0
                    else:
                        pt=time.perf_counter()
                        if race_mode and float(self.params.get('rush_risk_window',0.02))>0:
                            q=choose_rush_exact(g,belief,cs,pmin,self.params); pmin=float(probs[q]); rush_guesses+=1
                        else:
                            q,pmin=choose_guess_v15(g,probs,self.params,belief=belief)
                        policy_s=time.perf_counter()-pt
                        rr,cc=q; source='guess'; cells=[(rr,cc)]; zeroflag=False; pchosen=float(probs[q])
                        # Materialise the Schrodinger cloud from exact posterior particles (audit/diagnostics).
                        if self.params.get('live_cloud_n',0):
                            try:
                                cc2=LatentCloud(g,cs,belief=belief,n=int(self.params.get('live_cloud_n',32)),seed=cloud_seed(g)); cloud_n=cc2.n; cloud_source='exact_posterior_particles'
                            except Exception: cloud_n=0; cloud_source=''
                if not zeroflag: risky+=1
                tk=time.perf_counter()
                for a,b in cells: self.io.click_cell(a,b)
                click_dt=time.perf_counter()-tk
                arr2,g2,wc=self.wait_change(g,timeout=.8+.02*len(cells))
                if wc.get('first_target') is not None and first_target_t is None: first_target_t=wc['first_target']
                pmode='rush' if race_mode else ('safe' if race_mode is not None else 'unclassified')
                act={'kind':source,'cells':[[int(a),int(b)] for a,b in cells],'clicks':len(cells),'chosen':[int(rr),int(cc)],'pmin':float(pmin),'pchosen':float(pchosen),'nodes':int(nodes),'solve_s':round(solve_s,5),'policy_s':round(policy_s,5),'cloud_n':int(cloud_n),'cloud_source':cloud_source,'eligible':int(eligible),'forced_mines':int(forced_mines),'forced_safe':int(forced_safe),'escalated':bool(escalated),'dp_used':bool(getattr(belief,'dp_used',False)),'dp_value':getattr(belief,'dp_value',None),'dp_nodes':getattr(belief,'dp_nodes',None),'pace_mode':pmode,'pace_3bv':race_info.get('bv_median'),'pace_elapsed':round(time.perf_counter()-gs,3),'click_s':round(click_dt,5),'wait_s':round(wc['accept']-tk,5)}; actions.append(act); self.ev('action',game=self.game_seq,**act)
                if arr2 is None: result='error'; err='no frame after action'; break
                if self.io.dismiss_popups():
                    time.sleep(.02); self.io.front(); arr2=self.io.board.grab(); g2=classify_board(arr2,rows,cols)
                exp,redn=exploded_board(arr2,rr,cc)
                if exp: result='loss'; break
                opened2=int((g2>=0).sum())
                if opened2>=target_safe:
                    st,arr2,g2=self.confirm_terminal(arr2,g2,'after_guess')
                    if st=='win': result='win'; g=g2; break
                    if st=='loss': result='loss'; g=g2; break
                    if st=='continue': g=g2; continue
                    result='error'; err='terminal confirmation unresolved after guess'; break
                rec_end=time.perf_counter()+5.0
                while g2[rr,cc]<0 and not exploded_board(arr2,rr,cc)[0] and int((g2>=0).sum())<target_safe and time.perf_counter()<rec_end:
                    time.sleep(.02); self.io.dismiss_popups(); arr2=self.io.board.grab(); g2=classify_board(arr2,rows,cols)
                exp,redn=exploded_board(arr2,rr,cc)
                if exp: result='loss'; break
                if int((g2>=0).sum())>=target_safe:
                    st,arr2,g2=self.confirm_terminal(arr2,g2,'after_guess_settle')
                    if st=='win': result='win'; g=g2; break
                    if st=='loss': result='loss'; g=g2; break
                    if st=='continue': g=g2; continue
                    result='error'; err='terminal confirmation unresolved after guess settle'; break
                if g2[rr,cc]<0:
                    if np.array_equal(g2,g):
                        self.io.click_cell(rr,cc); arr2,g2,wc=self.wait_change(g,timeout=1.2); time.sleep(.03); arr2=self.io.board.grab(); g2=classify_board(arr2,rows,cols)
                        exp,redn=exploded_board(arr2,rr,cc)
                        if exp: result='loss'; break
                        if int((g2>=0).sum())>=target_safe:
                            st,arr2,g2=self.confirm_terminal(arr2,g2,'after_retry')
                            if st=='win': result='win'; g=g2; break
                            if st=='loss': result='loss'; g=g2; break
                            if st=='continue': g=g2; continue
                            result='error'; err='terminal confirmation unresolved after retry'; break
                    if g2[rr,cc]<0: result='error'; err='clicked cell did not open'; break
                g=g2
            dur=time.perf_counter()-gs
            shot=self.dir/'games'/f'{level}_{idx:02d}_{result}.png'
            try: self.io.full_img().save(shot)
            except Exception: self.io.front(); self.io.full_img().save(shot)
            popped=self.io.dismiss_popups()
            if popped:
                time.sleep(.02); self.io.front(); self.io.full_img().save(shot); arrc=self.io.board.grab(); g=classify_board(arrc,rows,cols)
            ft=round(first_target_t-gs,3) if (result=='win' and first_target_t) else None
            rec={'game':self.game_seq,'level':level,'level_index':idx,'result':result,'duration_s':round(dur,3),'duration_first_target_s':ft,'actions':len(actions),'risky':risky,'fallback':fallback,'intuition':intuition,'safe_clicks':safe_clicks,'error':err,'race_mode':race_mode,'race_3bv':race_info.get('bv_median'),'rush_guesses':rush_guesses,'rush_intuition':rush_intuition,'flag_mode':bool(self.flag_mode),'flags':int(flags_made),'chord_actions':int(chord_actions),'chord_targets':int(chord_targets),'screenshot':str(shot.relative_to(self.dir)).replace('\\','/'),'final_opened':int((g>=0).sum()) if g is not None else None,'terminal_confirms':int(self.terminal_confirms),'terminal_wait_s':round(self.terminal_wait_s,3)}; self.results.append(rec); self.ev('game_end',**rec); self.write_status(); print('RESULT',level,idx,result,'dur',round(dur,3),'first',ft,'actions',len(actions),'risky',risky,'intuition',intuition,'err',err,flush=True)
            if result not in ('win','loss'): self.ev('fatal',msg=err); raise RuntimeError(str(err))
            if k<target: self.io.new(level)
        self.ev('level_end',level=level,target_games=target,wins=sum(1 for r in self.results if r['level']==level and r['result']=='win'))
    def run(self):
        self.run_start=now(); self.write_status('starting'); self.ev('run_start',params=self.params,plan=self.plan,start_iso=iso(self.run_start)); print('RUN START',iso(),flush=True)
        try:
            for level,target in self.plan: self.play_level(level,target)
            self.run_end=now(); self.ev('run_end',elapsed_s=round(self.run_end-self.run_start,2)); self.write_status('finished'); print('RUN END',iso(),round(self.run_end-self.run_start,1),flush=True)
        except Exception as ex:
            self.run_end=now(); self.ev('fatal',msg=str(ex),trace=traceback.format_exc()); self.write_status('error'); raise
        finally: self.events.close()

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--run-dir',required=True); ap.add_argument('--config',required=True); ap.add_argument('--plan',default='beginner:10'); a=ap.parse_args()
    params=json.load(open(a.config,encoding='utf-8')); plan=[(p.split(':')[0],int(p.split(':')[1])) for p in a.plan.split(',')]
    r=Runner(a.run_dir,params,plan); r.run()
