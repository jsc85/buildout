import json,re,csv,collections
cases=json.load(open('/tmp/claude-0/pb/work/cases.json'))
d=json.load(open('/home/claude/work/modiv/jc_modiv.json'))
C={r['block']+'-'+r['lot']:r for r in csv.DictReader(open('/home/claude/work/jc_tax_potential_lots.csv'))}
P=json.load(open('/home/claude/work/page_data.json')); S={f"{r[1]}-{r[2]}":r for r in P['sites']}
# address index from MOD IV
def nrm(a): 
    a=(a or '').upper().replace('STREET','ST').replace('AVENUE','AVE').replace('BOULEVARD','BLVD').replace('.','').replace(',',' ')
    return ' '.join(a.split())
AD=collections.defaultdict(list)
for k,x in d.items():
    m=re.match(r'(\d+)',x['loc'] or '')
    if m: AD[(m.group(1),' '.join(nrm(x['loc']).split()[1:3]))].append(k)
BLK=collections.defaultdict(list)
for _k in set(d)|set(C): BLK[_k.split('-',1)[0]].append(_k)
def keys_for(c):
    ks=[]
    b=(c.get('block') or '').replace(' ','')
    bl=re.findall(r'\d{3,5}(?:\.\d+)?',b)
    ls=(c.get('lots') or '')
    lots=[]
    for a_,b_ in re.findall(r'(\d+)\s*(?:-|to|thru|through)\s*(\d+)\b',ls):
        if 0<int(b_)-int(a_)<=30: lots+= [str(i) for i in range(int(a_),int(b_)+1)]
    lots+=re.findall(r'\d+(?:\.\d+)?',ls)
    for B in bl[:1]:
        for L in lots:
            k=f"{B}-{L}"
            if k in d or k in C: ks.append(k)
            else:
                ks += [kk for kk in BLK.get(B,[]) if kk.split('-',1)[1].split('.')[0]==L.split('.')[0]]
    ks=list(dict.fromkeys(ks))
    if not ks and c.get('addr'):
        a=nrm(c['addr']); m=re.match(r'(\d+)',a)
        if m:
            ks=AD.get((m.group(1),' '.join(a.split()[1:3])),[])
    return ks
rows=[]
for c in cases:
    if c['units']<3 or c['status'] in ('denied','withdrawn'): continue
    if re.search(r'extension|amend',(c.get('app_for') or '')+' '+(c.get('desc') or '')[:120],re.I): kind='ext/amend'
    else: kind='new'
    ks=keys_for(c)
    info=[]; val=0; shown=False; built=False; prop=False
    for k in ks:
        x=d.get(k); m=C.get(k); s=S.get(k)
        v=(float(m['gap_hist'] or 0)+float(m['rz_upside'] or 0)) if m else 0
        val+=v; shown|= bool(s and ((s[18] or 0)+(s[30] or 0))>0)
        if x:
            yr=int(x['yr']) if str(x.get('yr') or '').isdigit() and int(x['yr'])>1800 else 0
            if re.match(r'(PROP|PR\.|FOUND)',x['bdesc']): prop=True
            if yr>=2021 or (re.search(r'(\d+)U',x['bdesc']) and int(re.search(r'(\d+)U',x['bdesc']).group(1))>=c['units']*0.8 and yr>=2018): built=True
        info.append((k,x and x['bdesc'],m and m['category'],round(v/1e3)))
    rows.append(dict(case=c['case'],addr=c['addr'],units=c['units'],stories=c['stories'],status=c['status'],first=c['first'],last=c['last'],kind=kind,keys=ks,info=info,val=val,shown=shown,built=built,prop=prop))
json.dump(rows,open('/tmp/claude-0/pb/work/match.json','w'),indent=0,default=str)
print(len(rows),'no lot match',sum(1 for r in rows if not r['keys']))
cat=collections.Counter()
for r in rows:
    if not r['keys']: k='no match'
    elif r['built']: k='built per roll'+(' BUT SHOWN' if r['shown'] else '')
    elif r['prop']: k='roll: proposed'+(' shown' if r['shown'] else ' NOT shown')
    else: k='roll: old use'+(' shown' if r['shown'] else ' NOT shown')
    r['cat']=k; cat[k]+=1
print(cat)
json.dump(rows,open('/tmp/claude-0/pb/work/match.json','w'),indent=0,default=str)
