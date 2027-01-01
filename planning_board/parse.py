import re,os,json,glob,collections
T='/tmp/claude-0/pb/txt'
CASE=re.compile(r'Case\s*(?:No\.?|#)?\s*:?\s*(P\s?\d{2,4}\s?-\s?\d{2,4})',re.I)
MONTHS='January|February|March|April|May|June|July|August|September|October|November|December'
def mdate(fn):
    y=re.search(r'(20\d\d)',fn); m=re.search(r'('+MONTHS+r')[._ ]*(\d{1,2})',fn)
    yr=y.group(1) if y else None
    return f"{yr}-{m.group(1)[:3]}-{m.group(2)}" if m else yr
recs=[]
for f in sorted(glob.glob(T+'/*.txt')):
    fn=os.path.basename(f); txt=open(f,errors='ignore').read()
    if 'cancel' in fn.lower(): continue
    isact=bool(re.search(r'act|action',fn,re.I)) or 'took the following actions' in txt.lower()
    ms=list(CASE.finditer(txt))
    for i,m in enumerate(ms):
        ch=txt[m.start(): ms[i+1].start() if i+1<len(ms) else min(len(txt),m.start()+4000)]
        flat=' '.join(ch.split())
        case=re.sub(r'\s','',m.group(1)).upper()
        addr=re.search(r'Address\s*:\s*(.+?)(?=\s(?:Ward|Applicant|Attorney|Review|Block|Zone|Description|For)\s*:|$)',flat,re.I)
        blk=re.search(r'Block[s]?\s*:?\s*([\d.,&\s]+?)\s+Lots?\s*:?\s*([\w.,&\s\-()]+?)(?=\s(?:Zone|Description|Variance|Applicant|Ward)\b|$)',flat,re.I)
        desc=re.search(r'Description\s*:\s*(.+?)(?=\s(?:Variances?|Deviations?|Waivers?)\s*(?:\(s\))?\s*:|$)',flat,re.I)
        fo=re.search(r'For\s*:\s*(.+?)(?=\s(?:Address|Ward|Applicant)\s*:)',flat,re.I)
        act=None
        for pat,lab in [(r'\bapproved\b','approved'),(r'\bdenied\b','denied'),(r'\bwithdrawn\b','withdrawn'),(r'\bdismissed\b','dismissed'),(r'request to carry|carried to|to be carried|adjourned to|carry to','carried')]:
            if re.search(pat,flat[-500:] if isact else flat[-300:],re.I): act=lab; break
        recs.append(dict(file=fn,date=mdate(fn),isact=isact,case=case,addr=addr.group(1)[:80] if addr else None,
                         block=blk.group(1).strip() if blk else None,lots=blk.group(2).strip()[:40] if blk else None,
                         desc=desc.group(1)[:600] if desc else None,app_for=fo.group(1)[:80] if fo else None,action=act))
json.dump(recs,open('/tmp/claude-0/pb/work/recs.json','w'),indent=0)
print(len(recs),len({r['case'] for r in recs}))
c=collections.Counter((r['isact'],r['action']) for r in recs); print(c)
print(sum(1 for r in recs if r['block']), sum(1 for r in recs if r['addr']))
