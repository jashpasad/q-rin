"""Q-RIN independent checks (December 2026).

Exact mixed-integer benchmark of the four-team schedule, service deadlines,
staffing timing with a present-value example, regret per arrival scenario and
two sets of 120 sensitivity trials. Reads the synthetic model in
harvest_debt_sim.py; no network, customer data or live systems are used.

Run from simulation/:  python independent_checks.py            (about 3 min)
                       python independent_checks.py --trials   (about 6 min)
Tested with Python 3.12, NumPy 2.x and SciPy >= 1.9 (HiGHS MILP).
All scores are relative exposure units. Deadline and staffing choices are
illustrative, not an institution's requirements.
"""
import sys
import random
from copy import deepcopy
from pathlib import Path
from hashlib import sha1
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import lil_matrix
import harvest_debt_sim as m

# Check the model file is the published revision. The checks still run on other versions.
data=Path(m.__file__).read_bytes().replace(b'\r\n',b'\n')
def blob_id(b):
 return sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()
if 'fc7ec6df961332a14bb0cda9463d3ecaddedcfc8' not in (blob_id(data),blob_id(data.rstrip(b'\n')+b'\n'),blob_id(data.rstrip(b'\n'))):
 print('Check model revision before comparing results.')
assert m.N==35 and sum(i['effort'] for i in m.items)==187
# A binary variable chooses one finish month per task. Each occupied month
# uses one team. Predecessors must finish before work starts on a dependent.
def solve(T,H,limits,secs=22):
 p=[i['effort'] for i in m.items]
 opts=[(j,t) for j in range(m.N) for t in range(p[j],min(limits.get(j,H),H)+1)]
 deps=[(m.IDX[d],j) for j,it in enumerate(m.items) for d in it['preds']]
 A=lil_matrix((m.N+H+len(deps),len(opts)))
 b=[1]*m.N+(T if isinstance(T,list) else [T]*H)+[-p[j] for i,j in deps]
 for k,(j,t) in enumerate(opts):
  A[j,k]=1
  A[m.N+t-p[j]:m.N+t,k]=1
  for ii,(i,jj) in enumerate(deps):
   if j==i:A[m.N+H+ii,k]=t
   if j==jj:A[m.N+H+ii,k]=-t
 c=np.array([sum(m.debt_at(j,t,s)*m.SCENARIOS[s]['weight'] for s in m.SCENARIOS) for j,t in opts])
 res=milp(c/1e3,integrality=np.ones(len(opts)),bounds=Bounds(0,1),constraints=LinearConstraint(A.tocsr(),[1]*m.N+[-np.inf]*(H+len(deps)),b),options={'mip_rel_gap':0.000001,'time_limit':secs})

 if res.x is None: return
 f=dict([opts[k] for k,x in enumerate(res.x) if x>0.5])
 assert len(f)==35 and all(f[i]<=f[j]-p[j] for i,j in deps) and all(sum(f[i]-p[i]<=t<f[i] for i in f)<=(T[t] if isinstance(T,list) else T) for t in range(H)) and all(f[j]<=t for j,t in limits.items())

 return {'finish':[f[i] for i in range(35)],'obj':res.fun*1000,'gap':res.mip_gap,'bound':res.mip_dual_bound*1000}

def comparators():
 w=np.array([it['r']*m.mean_F_window(it['L']) for it in m.items])
 def rank(w):
  return sorted(range(m.N),key=lambda j:-w[j]/m.items[j]['effort'])
 def inherit(w):
  for i,it in enumerate(m.items):
   if it['kind']=='prereq':w[i]=sum(w[j] for j,jt in enumerate(m.items) if it['name'] in jt['preds'])
  return w
 r=np.array([it['r'] for it in m.items])
 return {'raw':rank(r),'raw+pre':rank(inherit(r.copy())),'w':rank(w),'w+pre':rank(inherit(w.copy())),'risk':m.order_risk_score(),'mosca':m.order_mosca(),'exposure':m.order_exposure_first(),'quick':m.order_quick_wins()}

def score(f,sc=None):
 if sc is not None:
  return sum(m.debt_at(i,f[i],sc) for i in range(m.N))
 return sum(m.SCENARIOS[k]['weight']*score(f,k) for k in m.SCENARIOS)

def main():
 random.seed(7)
 q=m.order_qrin()
 f=m.schedule(q)
 target=score(f)
 print('Rule, exposure units, finish month, reduction from rule to Q-RIN')
 for name,o in {'Q-RIN':q,**comparators()}.items():
  g=m.schedule(o)
  print(name,round(score(g),2),max(g.values()),round(100*(1-target/score(g)),3))
 g=m.schedule(m.order_mosca())
 print('12 months later',score({i:v+12 for i,v in f.items()}))
 print('Two workstreams, share of net gap',sum(m.SCENARIOS[sc]['weight']*(m.debt_at(j,g[j],sc)-m.debt_at(j,f[j],sc)) for j in [2,3] for sc in m.SCENARIOS)/(score(g)-target))
 early=[6]*24+[4]*12
 late=[4]*12+[6]*24
 plans={}
 deadlines={7:24,8:24,12:24}
 for key,cap,H,limits in [('reference',4,48,{}),('protected',4,48,deadlines),('early',early,36,deadlines),('late',late,36,deadlines),('six',6,36,deadlines)]:
  z=solve(cap,H,limits,60)
  if z is None: raise RuntimeError('No feasible result returned for '+key)
  plans[key]=z['finish']
  assert abs(score(z['finish'])-z['obj'])<0.01
  print(key,round(z['obj'],2),'finish',max(z['finish']),'relative solver gap',z['gap'])
 print('Task | original | protected | early | late | six')
 for i,it in enumerate(m.items):
  print(it['name'],int(f[i]),*[plans[k][i] for k in ('protected','early','late','six')],sep=' | ')
 for sc in [None,*m.SCENARIOS]:
  print(sc or 'weighted','earlier staffing advantage',1-score(plans['early'],sc)/score(plans['late'],sc))
 for cost in (3,5,8):
  d=1.1**(1/12)-1
  print('Illustrative lakh per team-month',cost,'PV difference in lakh',sum(2*cost*((1+d)**(-j)-(1+d)**(-j-12)) for j in range(1,25)))
 scenarios=m.SCENARIOS
 for sc in scenarios:
  m.SCENARIOS={sc:dict(scenarios[sc],weight=1)}
  z=solve(4,60,{},60)
  print(sc,'regret',score(f,sc)/z['obj']-1,'gap',z['gap'])
 m.SCENARIOS=scenarios
 if '--trials' in sys.argv:
  trials(f,target)

def trials(f,target):
 # Same draw sequence and search budget as the repository's robustness.py.
 orig=deepcopy(m.items)
 orig_table=m.TABLE
 random.seed(11)
 np.random.seed(11)
 rows=[]
 for b in range(120):
  for i,it in enumerate(m.items):
   o=orig[i]
   it['effort']=max(1,round(o['effort']*np.random.uniform(.5,1.5)))
   if o['kind']!='prereq':
    vol=np.exp(np.random.uniform(np.log(1/3),np.log(3)))
    val=np.exp(np.random.uniform(np.log(.5),np.log(2)))
    h=min(.95,max(.001,o['h']*np.random.uniform(.5,1.5)))
    it.update(h=h,v=o['v']*val,r=o['r']/o['h']*h*vol*val)
  m.TABLE={s:np.array([m.cum_debt_table(i,s) for i in m.items]) for s in m.SCENARIOS}
  q=m.expected_debt(m.order_qrin(iters=2500))
  c={k:m.expected_debt(o) for k,o in comparators().items()}
  best=min(c[k] for k in ('risk','mosca','quick','exposure'))
  rows.append([1-q/x for x in (best,c['raw+pre'],c['w+pre'])])
 print('Reduction percent vs original four, raw with prerequisites, weighted seed')
 print(np.percentile(rows,[0,25,50,75,100],axis=0)*100)
 m.items=deepcopy(orig)
 m.TABLE=orig_table
 # Perturb rate estimates only and score fixed plans on the unchanged bank.
 rng=np.random.default_rng(20261219)
 tests=[]
 for k in range(120):
  random.seed(900+k)
  ratios=np.exp(rng.uniform(-np.log(2),np.log(2),m.N))
  for i,it in enumerate(m.items):it['r']=orig[i]['r']*ratios[i]
  m.TABLE={s:a*ratios[:,None] for s,a in orig_table.items()}
  c=comparators()
  q=m.order_qrin(iters=2500)
  m.items=deepcopy(orig)
  m.TABLE=orig_table
  j=m.expected_debt(q)
  tests.append([j/target-1,j>m.expected_debt(c['w+pre']),set(list(m.schedule(q))[:4])==set(list(f)[:4])])
 print('Rate noise, median increase, losses to seed, same first four',np.median(np.array(tests)[:,0]),np.sum(tests,axis=0)[1:])

if __name__=='__main__':
 main()
