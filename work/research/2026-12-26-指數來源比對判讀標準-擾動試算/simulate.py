"""Sensitivity of 5-day 80% interval edges to artificial errors in the TWSE closes.

No Yahoo data is read. Usage: python3 -I simulate.py <taiex_close_20170703_20261215.csv>
Prints differences and counts only, never index values, returns or interval edges.
"""
import csv, math, pathlib, sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'2026-12-26-區間預測'))
sys.dont_write_bytecode=True
import numpy as np
from range_lib import forecast_at, ewma_sigma, targets
rows=list(csv.DictReader(open(sys.argv[1])))
D=[r['date'] for r in rows]; C=np.array([float(r['close']) for r in rows])
P=np.array([.1,.9]); H=5
def run(d,c):
    r=np.full(len(c),np.nan); r[1:]=np.diff(np.log(c)); s=ewma_sigma(r); y=targets(r,H); o={}
    for t in range(len(c)-H):
        f=forecast_at(r,t,H,P,s)
        if all(v is not None for v in f.values()):
            o[d[t]]=(d[t+H],y[t]*100,{m:v*100 for m,v in f.items()})
    return o
base=run(D,C)
def cmp(name,d,c):
    o=run(d,c); k=[x for x in base if x in o]
    out=[]
    cd=dict(zip(d,c)); bp=np.array([abs(math.log(cd[x]/y))*1e4 for x,y in zip(D,C) if x in cd])
    same=[x for x in k if base[x][0]==o[x][0]]
    for m in 'CAB':
        e=np.array([np.abs(base[x][2][m]-o[x][2][m]).max() for x in k])
        ins=lambda q:(q[2][m][0]<=q[1]<=q[2][m][1])
        fl=sum(ins(base[x])!=ins(o[x]) for x in k); fs=sum(ins(base[x])!=ins(o[x]) for x in same)
        out.append(f"{m}:max{e.max():.4f} p99{np.quantile(e,.99):.4f} n>{(e>.01).sum()}/{(e>.05).sum()}/{(e>.1).sum()} flip{fl}(same-due {fs})")
    print(f"{name:26s} days{len(k)} bpmax{bp.max():.3f} p99 {np.quantile(bp,.99):.3f} due{len(k)-len(same)} | "+" | ".join(out),flush=True)
rng=np.random.default_rng(20261226); n=len(C)
print(n,len(base), 'min close bp of .005:',.005/C.min()*1e4)
for u in (.005,.05,.5): cmp(f"abs noise +-{u}",D,C+rng.uniform(-u,u,n))
for b in (.1,.5,1,2,5,10):
    for k in range(2): cmp(f"noise +-{b}bp",D,C*np.exp(rng.uniform(-b,b,n)/1e4))
for b in (10,50,100):
    for k in range(4):
        c=C.copy(); i=rng.integers(400,n-20); c[i]*=math.exp(b/1e4); cmp(f"one bad day {b}bp @{i}",D,c)
for K in (1,3,5,10,23):
    for k in range(3):
        z=set(rng.choice(np.arange(1,n-1),K,replace=False)); I=[i for i in range(n) if i not in z]
        cmp(f"drop {K}",[D[i] for i in I],C[I])
# flat stale close: day repeats previous close
for K in (1,5):
    c=C.copy()
    for i in rng.choice(np.arange(300,n-1),K,replace=False): c[i]=C[i-1]
    cmp(f"stale {K}",D,c)
a=np.abs(np.log(C[1:]/C[:-1]))*1e4
print('one-day shift: median bp',np.median(a),'share<=1bp',(a<=1).mean(),'share>10bp',(a>10).mean())
near=[min(abs(v[1]-v[2][m][0]),abs(v[1]-v[2][m][1])) for v in base.values() for m in 'B']
near=np.array(near); print('B days with outcome within x pp of edge',{x:int((near<x).sum()) for x in (.001,.01,.02,.05,.1)})
