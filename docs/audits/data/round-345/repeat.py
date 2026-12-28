"""How often the class gate fails a build: +X% change, first run and later runs of the same change; window 10; N=4000."""
import random, sys
from bga.compare import compute_band, classify_against_band, widen_band
R=random.Random(1); N=4000
def draw(sd, tail):  # one build of a 600 s class; `tail` of builds are 1.1-1.5x from the machine
    x=600e6*(1+R.gauss(0,sd))
    return x*R.uniform(1.1,1.5) if R.random()<tail else x
def verdict(c, w, rule):
    b=widen_band(compute_band(w), 600e6)
    v=classify_against_band(c,b)
    if v!='within_observed_range' or c<b['median_us']: return v=='regressed'
    if rule=='now': return False
    if rule=='band': return True
    if rule=='two': return c>sorted(w)[-2]     # one earlier build is no range
rules=('now','band','two')
print('noise tail change  earlier-slow ', *(f'{r:>6}' for r in rules))
for sd,tail in ((.01,0),(.02,.05),(.05,.05),(.05,.1)):
  for ch,prev in ((0,0),(.2,0),(.2,1),(.2,2),(.2,3),(.4,0),(.4,1),(.4,2)):
    hit=dict.fromkeys(rules,0)
    for _ in range(N):
        w=[draw(sd,tail) for _ in range(10-prev)]+[draw(sd,tail)*(1+ch) for _ in range(prev)]
        c=draw(sd,tail)*(1+ch)
        for r in rules: hit[r]+=verdict(c,w,r)
    print(f'{sd:4.0%} {tail:4.0%}  +{ch:3.0%}   {prev}          ', *(f'{hit[r]/N:6.1%}' for r in rules))
