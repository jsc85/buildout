import json,re,collections
A=json.load(open('/tmp/claude-0/pb/work/approvals.json'))
d=json.load(open('/home/claude/work/modiv/jc_modiv.json'))
RANK={'approved (action agenda)':0,'prior approval (extension/amendment)':1,'approved (tax roll lists proposed building)':2,'heard; outcome not in files (likely approved)':3,'carried; no decision in files':9}
# union-find over lot keys
parent={}
def f(a):
    while parent.setdefault(a,a)!=a: a=parent[a]
    return a
def u(a,b): parent[f(a)]=f(b)
for a in A:
    for k in a['keys'][1:]: u(a['keys'][0],k)
G=collections.defaultdict(list)
for a in A: G[f(a['keys'][0])].append(a)
# approvals known to have lapsed (news): 417 Communipaw - JCRA ended the redevelopment agreement Jan 2026; a new 372-home plan is not yet approved
LAPSED={'P22-146', 'P21-007'}   # P21-007 (80 Water St, Westview): subdivision denied Nov 2022, upheld on appeal; revised plan before JCRA Oct 2026
out=[]
for g in G.values():
    if {a['case'] for a in g} & LAPSED: continue
    st=min(g,key=lambda a:RANK[a['status']])['status']
    if RANK[st]>=9: continue
    keys=sorted({k for a in g for k in a['keys']})
    best=max(g,key=lambda a:(a['units'],a['last'] or ''))
    units=best['units']; stories=max([a['stories'] or 0 for a in g]) or None
    # built check from roll
    built=False
    for k in keys:
        x=d.get(k)
        if not x: continue
        bd=x['bdesc'] or ''; yr=int(x['yr']) if str(x.get('yr') or '').isdigit() and int(x['yr'])>1800 else 0
        mu=re.search(r'(\d+)U',bd); ms=re.match(r'(\d+)S',bd)
        if re.match(r'(PROP|PR\.|FOUND)',bd): continue
        if yr>=2021: built=True
        if mu and int(mu.group(1))>=0.8*units and (yr>=2016 or yr==0): built=True
        if ms and stories and int(ms.group(1))>=stories-1 and (yr>=2016 or yr==0) and int(ms.group(1))>=5: built=True
    if 'P20-058' in {a['case'] for a in g}: keys=[k for k in keys if k!='7302-55.03']   # Pier 6: heliport parcel not in the approval
    out.append(dict(keys=keys,units=units,stories=stories,status=st,cases=sorted({a['case'] for a in g}),addr=best['addr'],last=max(a['last'] or '' for a in g),built=built))
json.dump(out,open('/home/claude/work/pb_approvals.json','w'),indent=1)
print(len(out),'built',sum(o['built'] for o in out),'units unbuilt',sum(o['units'] for o in out if not o['built']))
for o in sorted([o for o in out if not o['built']],key=lambda o:-o['units'])[:60]: print(o['units'],o['stories'],o['status'][:22],o['cases'][:3],(o['addr'] or '')[:40],o['keys'][:5])
