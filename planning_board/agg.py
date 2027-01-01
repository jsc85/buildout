import json,re,collections
R=json.load(open('/tmp/claude-0/pb/work/recs.json'))
W={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'thirteen':13,'fourteen':14,'fifteen':15,'sixteen':16,'seventeen':17,'eighteen':18,'nineteen':19,'twenty':20,'thirty':30,'forty':40,'fifty':50}
def units(d):
    d=d or ''
    best=0
    for m in re.finditer(r'(\d[\d,]*)\s*\)?\s*[- ]?\s*(?:new\s+)?(?:residential\s+|dwelling\s+|rental\s+|market[- ]rate\s+|affordable\s+|condominium\s+|apartment\s+)*(?:dwelling\s+)?(?:units?|apartments|homes)\b',d,re.I):
        try: best=max(best,int(m.group(1).replace(',','')))
        except: pass
    # spelled-out counts, incl. hyphenated and compound forms: "four-unit", "four- (4) unit", "twenty four unit"
    NUM=r'((?:twenty|thirty|forty|fifty)[\s-]+(?:one|two|three|four|five|six|seven|eight|nine)|'+'|'.join(sorted(W,key=len,reverse=True))+r')'
    def val(t):
        t=t.lower().replace('-',' ').split()
        return sum(W.get(x,0) for x in t)
    for m in re.finditer(r'\b'+NUM+r'[\s-]*(?:\(\d+\)[\s-]*)?(?:new\s+|residential\s+|dwelling\s+|rental\s+|apartment\s+)*(?:units?|apartments|homes)\b',d,re.I):
        best=max(best,val(m.group(1)))
    # "N-family" / "N (N) family" buildings
    for m in re.finditer(r'\b'+NUM+r'[\s-]*(?:\(\d+\)[\s-]*)?family\b',d,re.I):
        best=max(best,val(m.group(1)))
    for m in re.finditer(r'(\d+)\s*\)?\s*[- ]?\s*family\b',d,re.I):
        best=max(best,int(m.group(1)))
    if re.search(r'two[- ]family',d,re.I): best=max(best,2)
    return best
def stories(d):
    d=d or ''; s=[int(x) for x in re.findall(r'(\d{1,2})\s*\)?\s*[- ]?\s*stor(?:y|ies)',d,re.I)]
    return max(s) if s else None
C=collections.defaultdict(lambda:{'files':[],'acts':set()})
for r in R:
    c=C[r['case']]
    c['files'].append(r['date'])
    for k in ('addr','block','lots','desc','app_for'):
        if r.get(k) and (not c.get(k) or (k=='desc' and len(r[k])>len(c[k] or ''))): c[k]=r[k]
    if r['action']: c['acts'].add(('act:' if r['isact'] else 'agenda:')+r['action'])
out=[]
for k,c in C.items():
    st='approved' if 'act:approved' in c['acts'] else ('denied' if 'act:denied' in c['acts'] else ('withdrawn' if 'act:withdrawn' in c['acts'] else 'unknown'))
    out.append(dict(case=k,addr=c.get('addr'),block=c.get('block'),lots=c.get('lots'),desc=c.get('desc'),app_for=c.get('app_for'),
                    first=min([x for x in c['files'] if x] or ['']),last=max([x for x in c['files'] if x] or ['']),status=st,
                    units=units(c.get('desc')),stories=stories(c.get('desc'))))
json.dump(out,open('/tmp/claude-0/pb/work/cases.json','w'),indent=0)
cnt=collections.Counter(o['status'] for o in out); print(cnt)
big=[o for o in out if o['units']>=5]; print('cases with 5+ units',len(big),collections.Counter(o['status'] for o in big))
print(sum(1 for o in big if o['block']))
