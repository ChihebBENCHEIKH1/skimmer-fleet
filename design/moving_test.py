"""Rough check: does moving slow, energy-limited collectors help? Toy lake, invented weather."""
import sys, numpy as np
from multiprocessing import Pool
R=400.; DT=60.; DAY=1440; N=8; REACH=1.0; SPEED=.3; WH_PER_M=14/.3/3600; SPARE_WH=10.; BANK_WH=30.
INLETS=R*np.array([[np.cos(a),np.sin(a)] for a in (0.4,2.3,4.4)])*.97
def wind(rng,days,keep_h):
    n=days*DAY; mean=np.array([1.5,.8]); w=np.zeros((n,2)); x=np.zeros(2); k=DT/(keep_h*3600)
    g=rng.normal(size=(n,2))*np.sqrt(2*k)*2.5
    for i in range(n): x=x-k*x+g[i]; w[i]=mean+x
    return w
def even(n):
    i=np.arange(n)+.5; r=.9*R*np.sqrt(i/n); a=np.arange(n)*2.39996
    return np.c_[r*np.cos(a),r*np.sin(a)]
def arc(d,n):   # spread along the shore the wind blows to
    a=np.arctan2(d[1],d[0])+np.linspace(-.35,.35,n); return .985*R*np.c_[np.cos(a),np.sin(a)]
def run(a):
    seed,policy,keep,beach,spare=a; days=30
    rng=np.random.default_rng(seed); w=wind(rng,days+1,keep); rng=np.random.default_rng(seed+999)
    pos=even(N) if policy!='best_fixed' else arc(np.array([1.5,.8]),N)
    goal=pos.copy(); bank=np.full(N,spare); T=np.zeros((0,2)); caught=came=beached=0; moved=0.
    for t in range(days*DAY):
        k=rng.poisson(120/DAY); came+=k
        if k: T=np.r_[T,INLETS[rng.integers(0,3,k)]+rng.normal(size=(k,2))*3]
        if t%360==0 and policy.startswith('move'):
            if t%DAY==0: bank=np.minimum(BANK_WH,bank+spare)
            d=w[t:t+720].mean(0) if policy=='move_forecast' else w[max(0,t-360):t+1].mean(0)
            g=arc(d,N); free=list(range(N)); goal=pos.copy()
            for j in range(N):
                i=min(free,key=lambda i:np.hypot(*(g[j]-pos[i]))); free.remove(i); goal[i]=g[j]
        v=goal-pos; L=np.hypot(v[:,0],v[:,1]); s=np.minimum(np.minimum(L,SPEED*DT),bank/WH_PER_M); go=L>1
        if go.any() and policy.startswith('move'):
            s=np.where(go,s,0); pos=pos+v/np.maximum(L,1e-9)[:,None]*s[:,None]; bank-=s*WH_PER_M; moved+=s.sum()
        else: s=np.zeros(N)
        if len(T):
            step=.025*w[t]*DT+rng.normal(size=T.shape)*1.5; old=T; T=T+step
            r=np.hypot(T[:,0],T[:,1]); out=r>.99*R; T[out]*=(.99*R/r[out])[:,None]
            if beach: 
                b=out&(rng.random(len(T))<beach*DT/3600); beached+=b.sum()
            else: b=np.zeros(len(T),bool)
            seg=T-old; ll=(seg**2).sum(1)+1e-9
            rel=pos[None]-old[:,None]; u=np.clip((rel*seg[:,None]).sum(2)/ll[:,None],0,1)
            dist=np.sqrt(((rel-u[...,None]*seg[:,None])**2).sum(2)); hit=(dist<REACH)&(s==0)[None]
            c=hit.any(1)&~b; caught+=c.sum(); T=T[~(c|b)]
    return policy,keep,beach,spare,caught/came,moved/N/days
if __name__=='__main__':
    P=['even','best_fixed','move_now','move_forecast']; jobs=[(s,p,k,b,10.) for k,b in ((24,.0),(24,.2),(6,.2),(72,.2)) for p in P for s in range(6)]
    jobs+=[(s,'move_forecast',24,.2,e) for e in (3.,30.) for s in range(6)]
    with Pool(8) as pool: out=pool.map(run,jobs,chunksize=1)
    seen={}
    for p,k,b,e,c,m in out: seen.setdefault((k,b,e,p),[]).append((c,m))
    for key,v in seen.items():
        v=np.array(v); print('wind keeps %2d h, beaching %.1f/h, spare %4.0f Wh  %-14s caught %5.1f %% (+-%.1f)  moved %4.0f m/day'%(*key,100*v[:,0].mean(),100*v[:,0].std(ddof=1)/len(v)**.5,v[:,1].mean()))
