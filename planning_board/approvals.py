import json,re,datetime,collections,csv
R=json.load(open('/tmp/claude-0/pb/work/recs.json'))
rows=json.load(open('/tmp/claude-0/pb/work/match.json'))
def pd(s):
    try: return datetime.datetime.strptime(s,'%Y-%b-%d')
    except: return datetime.datetime(int(s[:4]),1,1) if s and s[:4].isdigit() else datetime.datetime(2000,1,1)
by=collections.defaultdict(list)
for r in R: by[r['case']].append(r)
d=json.load(open('/home/claude/work/modiv/jc_modiv.json'))
UC={'11603-27','11612-1','15801-24','9404-34','9404-35','10601-39','11603-29','14502-13','7302-3.18','14205-13','14205-10.01','9404-41'}
out=[]
for r in rows:
    if r['units']<3 or not r['keys'] or r['cat'].startswith('built'): continue
    ev=sorted(by[r['case']],key=lambda e:pd(e['date'] or ''))
    last=ev[-1]
    final_carry = last['action']=='carried'
    acts={('A' if e['isact'] else 'g')+':'+(e['action'] or '') for e in ev}
    if 'A:approved' in acts: st='approved (action agenda)'
    elif r['kind']=='ext/amend': st='prior approval (extension/amendment)'
    elif r['prop']: st='approved (tax roll lists proposed building)'
    elif not final_carry: st='heard; outcome not in files (likely approved)'
    else: st='carried; no decision in files'
    if any(k.split('-')[0]+'-'+k.split('-')[1] in UC for k in r['keys']): continue
    out.append(dict(case=r['case'],addr=r['addr'],units=r['units'],stories=r['stories'],keys=r['keys'],status=st,last=last['date'],cat=r['cat'],val=r['val'],info=r['info']))
json.dump(out,open('/tmp/claude-0/pb/work/approvals.json','w'),indent=0)
print(collections.Counter(o['status'] for o in out))
print(collections.Counter(o['cat'] for o in out))
