"""SweepMind v5 Arbiter player. Screen pixels + real mouse/keyboard only; no memory access, flags or chords."""
import ctypes,time,json,os,sys,argparse,traceback
from pathlib import Path
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import win32gui,win32con,win32api,win32process
import numpy as np
from arb_vision import capture,classify_grid,X0,Y0,PITCH
from v5_engine import LEVELS,FIRST,choose_guess_v5,order_safe,get_nets
import sweep_solver as ss
from exact_budget import exact_mine_probs
HERE=Path(__file__).resolve().parent
def now(): return time.time()
def iso(t=None): return time.strftime('%Y-%m-%dT%H:%M:%S%z',time.localtime(t if t is not None else now()))
class ArbiterIO:
    def __init__(self):
        ws=[]; win32gui.EnumWindows(lambda w,p: ws.append((w,win32gui.GetClassName(w))) or True,None)
        self.h=next(w for w,c in ws if c=='TMain')
    def front(self):
        win32gui.ShowWindow(self.h,win32con.SW_RESTORE)
        win32gui.SetWindowPos(self.h,win32con.HWND_TOPMOST,0,0,0,0,win32con.SWP_NOMOVE|win32con.SWP_NOSIZE)
        ctypes.windll.user32.SetForegroundWindow(self.h); time.sleep(.035)
        return win32gui.GetWindowRect(self.h)
    def shot(self,path=None): return capture(win32gui.GetWindowRect(self.h),str(path) if path else None)
    def press(self,vk):
        self.front(); win32api.keybd_event(vk,0,0,0); time.sleep(.035); win32api.keybd_event(vk,0,win32con.KEYEVENTF_KEYUP,0); time.sleep(.05)
    def dismiss_popups(self):
        """Close Arbiter's high-score notification (Tlhs_gain) that otherwise blocks real clicks."""
        pid=win32process.GetWindowThreadProcessId(self.h)[1]; pop=[]
        win32gui.EnumWindows(lambda w,p: (pop.append(w) if win32gui.IsWindowVisible(w) and win32process.GetWindowThreadProcessId(w)[1]==pid and win32gui.GetClassName(w)=='Tlhs_gain' else None) or True,None)
        for w in pop:
            kids=[]; win32gui.EnumChildWindows(w,lambda ch,p: kids.append(ch) or True,None)
            btns=[ch for ch in kids if win32gui.GetClassName(ch)=='Button' and win32gui.GetWindowText(ch).replace('&','').strip().upper()=='OK']
            if btns: win32gui.SendMessage(btns[0],0x00F5,0,0)
            else: win32gui.PostMessage(w,0x0010,0,0)
            time.sleep(.05)
        if pop:
            time.sleep(.08); win32gui.EnableWindow(self.h,True); self.front()
        return len(pop)
    def click_cell(self,r,c):
        rect=win32gui.GetWindowRect(self.h); x=rect[0]+30+20*c; y=rect[1]+136+20*r
        win32api.SetCursorPos((x,y)); time.sleep(.012); win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN,0,0,0,0); time.sleep(.012); win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
    def read(self,level,path=None):
        rows,cols,mines=LEVELS[level]; arr=self.shot(path); g,_=classify_grid(arr,rows,cols); return arr,g
    def wait_fresh(self,level,timeout=2.0):
        rows,cols,mines=LEVELS[level]; end=time.monotonic()+timeout; last=None
        while time.monotonic()<end:
            arr=self.shot(); g,_=classify_grid(arr,rows,cols); last=g
            if int((g==-2).sum())==rows*cols and int((g>=0).sum())==0: return arr,g
            time.sleep(.012)
        raise RuntimeError('board not fresh for '+level+' hidden='+str(None if last is None else int((last==-2).sum())))
    def switch(self,level):
        self.dismiss_popups(); code={'beginner':'1','intermediate':'2','expert':'3'}[level]; self.front(); self.press(ord(code)); return self.wait_fresh(level)
    def new(self,level):
        self.dismiss_popups(); self.front(); self.press(win32con.VK_F2); return self.wait_fresh(level)
def exploded(arr,r,c):
    p=arr[Y0+PITCH*r:Y0+PITCH*(r+1),X0+PITCH*c:X0+PITCH*(c+1)].astype(np.int32)
    red=int(((p[:,:,0]>150)&(p[:,:,1]<100)&(p[:,:,2]<100)).sum())
    return red>=150,red
class Runner:
    def __init__(self,run_dir,params,plan):
        self.io=ArbiterIO(); self.dir=Path(run_dir); (self.dir/'games').mkdir(parents=True,exist_ok=True); self.params=params; self.plan=plan; self.events=open(self.dir/'events.jsonl','a',encoding='utf-8'); self.results=[]; self.run_start=None; self.run_end=None; self.game_seq=0; self.level_seq={}
    def ev(self,typ,**kw):
        rec={'ts':iso(),'epoch':now(),'type':typ}; rec.update(kw); self.events.write(json.dumps(rec,ensure_ascii=False)+'\n'); self.events.flush()
    def wait_change(self,prev,level,timeout=.8):
        rows,cols,mines=LEVELS[level]; end=time.monotonic()+timeout; g2=None; arr=None; first_change=None; last=None
        while time.monotonic()<end:
            arr=self.io.shot(); g2,_=classify_grid(arr,rows,cols)
            if first_change is None:
                if not np.array_equal(g2,prev): first_change=time.monotonic(); last=g2
            else:
                # A loss can repaint tiles over several frames. Require a stable frame after the
                # first changed frame, otherwise a partially redrawn board can hide the red mine.
                # Win/loss reveals and auto-flagging animate in more than one paint pass. 45 ms
                # was still inside a transient board (opened count briefly fell 52 -> 3); 180 ms
                # requires the final stable board before any terminal decision.
                if np.array_equal(g2,last) and time.monotonic()-first_change>=0.18: return arr,g2
                if not np.array_equal(g2,last): last=g2
            time.sleep(.006)
        return arr,g2
    def write_status(self,state='playing'):
        o={'state':state,'run_start_iso':iso(self.run_start) if self.run_start else None,'run_end_iso':iso(self.run_end) if self.run_end else None,'elapsed_s':round((self.run_end or now())-self.run_start,2) if self.run_start else 0,'params':self.params,'results':self.results}
        tmp=self.dir/'status.tmp'; tmp.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8'); os.replace(tmp,self.dir/'status.json')
    def play_level(self,level,target):
        rows,cols,mines=LEVELS[level]; target_safe=rows*cols-mines; ss.set_spec(rows,cols,mines); self.io.switch(level); self.ev('level_start',level=level,target_games=target,rows=rows,cols=cols,mines=mines)
        for k in range(1,target+1):
            arr,g=self.io.wait_fresh(level); self.level_seq[level]=self.level_seq.get(level,0)+1; self.game_seq+=1; idx=self.level_seq[level]; self.ev('game_start',game=self.game_seq,level=level,level_index=idx,rows=rows,cols=cols,mines=mines,rect=win32gui.GetWindowRect(self.io.h))
            gs=now(); actions=[]; risky=0; fallback=0; safe_clicks=0; result=None; err=None
            r0,c0=self.params.get('first',FIRST[level]); r0,c0=int(r0),int(c0); self.io.front(); self.io.click_cell(r0,c0); arr2,g2=self.wait_change(g,level); actions.append({'kind':'opening','cells':[[r0,c0]],'clicks':1})
            if (arr2 is None) or np.array_equal(g2,g): result='error'; err='opening no change'; g=g2
            else: g=g2
            while result is None:
                opened=int((g>=0).sum()); hidden=int((g==-2).sum())
                if opened>=target_safe: result='win'; break
                safe,proven,cons=ss.logic_state(g)
                if isinstance(cons,str): result='error'; err='logic contradiction'; break
                if safe:
                    cells=order_safe(safe,g); self.io.front()
                    for rr,cc in cells: self.io.click_cell(rr,cc); time.sleep(.006)
                    a=len(cells); safe_clicks+=a; actions.append({'kind':'logic_wave','cells':[[int(r),int(c)] for r,c in cells],'clicks':a})
                    arr2,g2=self.wait_change(g,level,timeout=.8+.03*a)
                    if arr2 is None or np.array_equal(g2,g): result='error'; err='logic wave no board change'; g=g2; break
                    if self.io.dismiss_popups():
                        time.sleep(.06); self.io.front(); arr2=self.io.shot(); g2,_=classify_grid(arr2,rows,cols)
                    # A win can auto-flag tiles over a longer animation. Never accept a backwards
                    # opened count as final; poll until the reveal has caught up or reached target.
                    wt=time.monotonic()+5.0
                    while int((g2>=0).sum())<target_safe and int((g2>=0).sum())<opened:
                        if time.monotonic()>wt: break
                        time.sleep(.035); self.io.dismiss_popups(); arr2=self.io.shot(); g2,_=classify_grid(arr2,rows,cols)
                    g=g2; self.ev('wave',game=self.game_seq,kind='logic',clicks=a,opened=int((g>=0).sum())); continue
                cs=ss.candidates(g,proven)
                if not cs:
                    if opened>=target_safe: result='win'
                    else: result='error'; err='no candidates and not won'
                    break
                st=time.perf_counter(); nodes=-1; probs=None
                try: probs,nodes=exact_mine_probs(g,proven,limit=400000,time_budget=float(self.params.get('time_budget',1.5)))
                except Exception as ex: probs=None; err_solve=type(ex).__name__
                solve_s=time.perf_counter()-st
                if probs is None:
                    fallback+=1; nets=get_nets(); pr=.5*(nets[0].predict_proba(g,cs)+nets[1].predict_proba(g,cs)); kk=int(np.argmax(1-pr)); rr,cc=cs[kk]; pmin=float(pr[kk]); source='fallback_guess'; cells=[(rr,cc)]; zeroflag=False
                else:
                    q,pmin=choose_guess_v5(g,probs,self.params); rr,cc=q; source='guess'; cells=[(rr,cc)]; zeroflag=float(pmin)<=1e-9
                    if zeroflag:
                        cells=[(a,b) for a,b in cs if probs[a,b]<=1e-9]; source='exact_safe_wave'
                if not zeroflag: risky+=1
                self.io.front()
                for a,b in cells: self.io.click_cell(a,b); time.sleep(.006)
                act={'kind':source,'cells':[[int(a),int(b)] for a,b in cells],'clicks':len(cells),'pmin':float(pmin),'nodes':int(nodes),'solve_s':round(solve_s,4)}; actions.append(act)
                arr2,g2=self.wait_change(g,level,timeout=.8+.03*len(cells))
                if arr2 is None: result='error'; err='no frame after action'; break
                if self.io.dismiss_popups():
                    time.sleep(.06); self.io.front(); arr2=self.io.shot(); g2,_=classify_grid(arr2,rows,cols)
                # Explosion is checked BEFORE win count: in late game revealed mine icons could inflate opened count.
                exp,redn=exploded(arr2,rr,cc)
                if exp: result='loss'; break
                opened2=int((g2>=0).sum())
                if opened2>=target_safe: result='win'; break
                rec_end=time.monotonic()+5.0
                while g2[rr,cc]<0 and not exploded(arr2,rr,cc)[0] and int((g2>=0).sum())<target_safe and time.monotonic()<rec_end:
                    # Terminal animations can take longer than the normal 180 ms stable window.
                    time.sleep(.03); self.io.dismiss_popups(); arr2=self.io.shot(); g2,_=classify_grid(arr2,rows,cols)
                exp,redn=exploded(arr2,rr,cc)
                if exp: result='loss'; break
                if int((g2>=0).sum())>=target_safe: result='win'; break
                if g2[rr,cc]<0:
                    # Last-resort single retry only if nothing at all changed (lost click).
                    if np.array_equal(g2,g):
                        self.io.click_cell(rr,cc); arr2,g2=self.wait_change(g,level,timeout=1.2); time.sleep(.05); arr2=self.io.shot(); g2,_=classify_grid(arr2,rows,cols)
                        exp,redn=exploded(arr2,rr,cc)
                        if exp: result='loss'; break
                        if int((g2>=0).sum())>=target_safe: result='win'; break
                    if g2[rr,cc]<0: result='error'; err='clicked cell did not open'; break
                g=g2; self.ev('action',game=self.game_seq,kind=source,clicks=len(cells),chosen=[int(rr),int(cc)],pmin=float(pmin),opened=int((g>=0).sum()))
            dur=round(now()-gs,2); shot=self.dir/'games'/f'{level}_{idx:02d}_{result}.png'; self.io.shot(shot)
            popped=self.io.dismiss_popups()
            if popped:
                time.sleep(.08); self.io.front(); arrc=self.io.shot(shot); gc,_=classify_grid(arrc,rows,cols); g=gc
            rec={'game':self.game_seq,'level':level,'level_index':idx,'result':result,'duration_s':dur,'actions':len(actions),'risky':risky,'fallback':fallback,'safe_clicks':safe_clicks,'error':err,'screenshot':str(shot.relative_to(self.dir)).replace('\\','/'),'final_opened':int((g>=0).sum()) if g is not None else None}; self.results.append(rec); self.ev('game_end',**rec); self.write_status(); print('RESULT',level,idx,result,'dur',dur,'actions',len(actions),'risky',risky,'fallback',fallback,'err',err,flush=True)
            if result not in ('win','loss'): self.ev('fatal',msg=err); raise RuntimeError(str(err))
            # next iteration wait_fresh; F2 triggers a genuinely new random board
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
    ap=argparse.ArgumentParser(); ap.add_argument('--run-dir',required=True); ap.add_argument('--config',default=str(HERE/'cfg_v5_baseline_expert.json')); ap.add_argument('--plan',default='beginner:10,intermediate:10,expert:10'); a=ap.parse_args(); params=json.load(open(a.config,encoding='utf-8')); plan=[(p.split(':')[0],int(p.split(':')[1])) for p in a.plan.split(',')]; r=Runner(a.run_dir,params,plan); r.run()
