#!/usr/bin/env python3
"""Складає з виписок показника (fs_collect.js) родини й поєднує покоління шлюбами.

  python3 link_families.py ТЕКА_З_JSON --signature "Прізвище,Прізвище" [--surnames p.json] [--fixes f.json]
          [--parish "Назва парафії, збірка"] [-v] [--out родини.ged]

--signature  прізвища, за якими впізнають потрібну парафію: на плівці підшито кілька, а села показник не дає
--surnames   {"patterns": [["^шевч.*","шевчук"], …], "show": {"шевчук": "Шевчук"}} – місцеві написання
--fixes      {"КОД": {"father": "…"}} – де оригінал показав помилку показника
Правила: інше ім'я батька = інша людина; кілька кандидатів = зв'язку немає. Кожен зв'язок між поколіннями –
ЙМОВІРНО (показник), доки не прочитано оригіналу. Вхідних файлів програма не змінює."""
import argparse,json,re,glob,collections,sys,os
import names_table as I
MON={'января':1,'февраля':2,'марта':3,'апреля':4,'мая':5,'июня':6,'июля':7,'августа':8,'сентября':9,'октября':10,'ноября':11,'декабря':12}
EN=dict(zip('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(),range(1,13)))
def date(s):
    m=re.match(r'(\d+)\s+(\S+)\s+(\d{4})',s or '')
    if m:
        mo=MON.get(m[2]) or EN.get(m[2][:3])
        return (int(m[3]),mo or 0,int(m[1]))
    m=re.search(r'(1[789]\d\d)',s or '')
    return (int(m[1]),0,0) if m else (0,0,0)
FIX={}
PAT=[]
SRC=""
PARISH="Метрична книга"
def records():
    seen={}
    for fn in sorted(glob.glob(os.path.join(SRC,'*.json'))):
        for key,book in json.load(open(fn,encoding='utf-8')).items():
            if not isinstance(book,dict) or 'frames' not in book: continue
            film=book.get('film') or '?'; frames=book['frames']
            for fr in sorted((k for k in frames if k.isdigit()),key=int):
                rows=frames[fr]
                if len(rows)<3 or 'Name' not in rows[1]: continue
                H=rows[1].split('|')
                for r in rows[2:]:
                    c=r.split('|')
                    if not c[0]: continue
                    x=dict(zip(H,c)); 
                    rec=dict(code=c[0],film=film,frame=int(fr),ark=rows[0],type=x.get('Event Type',''),date=date(x.get('Event Date','')),
                      name=x.get('Name',''),sex={'Мужчина':'M','Male':'M','Женщина':'F','Female':'F'}.get(x.get('Sex',''),''),
                      age=x.get('Age',''),father=x.get("Father's Name",''),mother=x.get("Mother's Name",''),
                      spouse=x.get("Spouse's Name",''),sage=x.get("Spouse's Age",''),place=x.get('Event Place',''))
                    rec['bpl']=x.get('Birthplace','') or x.get('Residence Place','') or x.get("Father's Birthplace",'') or x.get("Father's Residence Place",'') or x.get('Parent 1 Birthplace','') or x.get('Parent 2 Birthplace','') or x.get("Parents' Residence Place",'')
                    rec['spl']=x.get("Spouse's Birthplace",'')
                    for q in (x.get('Parent Name',''),x.get("Second Parent's Name",'')):
                        if not q: continue
                        k='mother' if female(q) else 'father'
                        if rec[k] and not rec['mother' if k=='father' else 'father'] and len(q.split())<3 and rec[k]!=q and not female(q) and k=='father' : k='mother' if I.hit(I.FT,q.split()[0]) and not I.hit(I.MT,q.split()[0]) else k
                        if len(q.split())>len(rec[k].split()): rec[k]=q
                    rec.update(FIX.get(rec['code'],{})); seen.setdefault((film,rec['code']),rec)
    return list(seen.values())
def female(q):
    p=q.split()
    if len(p)>1 and re.search(r'(ова|ева|ина|овна|евна|ична)$',p[1].lower()) and p[1].lower() not in('ильина',): 
        return not (len(p)==2 and I.hit(I.MT,p[0]) and not I.hit(I.FT,p[0]))
    if len(p)>1 and re.search(r'(ов|ев|ин|ич)$',p[1].lower()): return False
    m,f=I.MT.get(I.norm(p[0])),I.FT.get(I.norm(p[0]))
    if m and f: return bool(re.search('[ая]$',p[0]))
    return bool(f)
def fold(s):
    s=s.lower().replace('ѣ','е').replace('i','и').replace('ё','е').replace('ъ','')
    return re.sub(r'(.)\1',r'\1',s)
def isp(w,sex=''):
    w=w.lower()
    if re.search(r'(овна|евна|ична|ович|евич|льич)$',w): return True
    if sex!='M' and re.search(r'(ова|ева|ина)$',w) or sex!='F' and re.search(r'(ов|ев|ин)$',w):
        t=re.sub(r'(ова|ева|ина|ов|ев|ин)$','',w); return bool(I.hit(I.MT,t) or I.hit(I.MT,t+'ий'))
    return False
def sur(s):
    k=sur0(s); return ALIAS.get(k,k)
def sur0(s):
    s=fold(s)
    s=re.sub(r'(чиха|иха|овна|евна)$','',s)
    s=re.sub(r'(енк|льк|зьк|ськ|чк|тк)(ова|ов|о|а|и|)$',r'\1о',s)
    s=re.sub(r'(ова|ева)$','',s)
    s=re.sub(r'[ыі]','и',s); s=re.sub(r'[ьй]','',s)
    for a,b in PAT:
        if re.match(a,s): return b
    return re.sub(r'[аяоеиу]+$','',s) or s
def person(s,sex='M'):
    """'Имя Отчество Фамилия' -> ключі (ім'я, по батькові, прізвище); чого немає, те порожнє"""
    p=s.split()
    if not p: return ('','','')
    g=I.given(p[0],sex)[0]
    if len(p)==1: return (g,'','')
    if len(p)==2:
        if isp(p[1],sex): return (g,(I.patr(p[1],sex) or (I.norm(p[1]),))[0],'')
        if sex=='F' and re.search(r'(ова|ева|ина)$',p[1].lower()): return (g,(I.patr(p[1],sex) or (I.norm(p[1]),))[0],'')
        return (g,'',sur(p[1]))
    q=I.patr(p[1],sex) if isp(p[1],sex) else None
    if not q and isp(p[2],sex) : return (g,(I.patr(p[2],sex) or ('',))[0],sur(p[1]))
    return (g,q[0] if q else '',sur(p[-1]))

CORE=set()
def segments(R):
    R.sort(key=lambda r:(r['film'],r['frame'],r['date']))
    seg=[];last=None
    for r in R:
        if last and r['film']==last['film'] and r['type']==last['type'] and r['frame']-last['frame']<4 and r['date'][0]==last['date'][0] and r['date'][1]>=last['date'][1]-3: seg[-1].append(r)
        else: seg.append([r])
        last=r
    return seg
def share(s):
    n=[sur((r['father'] or r['name']).split()[-1]) for r in s if (r['father'] or r['name'])]
    return sum(x in CORE for x in n)/max(1,len(n))
def ed1(a,b):
    if a==b: return True
    if a in KN and b in KN: return False
    if min(len(a),len(b))<3 or abs(len(a)-len(b))>1: return False
    i=0
    while i<min(len(a),len(b)) and a[i]==b[i]: i+=1
    return a[i+1:]==b[i+1:] or a[i:]==b[i+1:] or a[i+1:]==b[i:]
KN={v[0] for v in I.MT.values()}|{v[0] for v in I.FT.values()}
class P: # особа
    n=0
    def __init__(s,g='',p='',f='',sex='',by=None,bd=None):
        P.n+=1; s.id=P.n; s.g,s.p,s.f,s.sex=g,p,f,sex; s.by=by; s.bd=bd; s.dd=None; s.src=[]; s.famc=None; s.fams=[]; s.disp=''; s.link=''
class F:
    n=0
    def __init__(s,h,w): F.n+=1; s.id=F.n; s.h,s.w=h,w; s.ch=[]; s.md=None; s.src=[]
def agey(a):
    m=re.match(r'(\d+)',a or ''); return int(m[1]) if m else None
def fixsur(R):
    """рідкісне прізвище з помилкою на 1–2 букви й тими самими батьком і матір'ю (імена й по батькові) -> часте прізвище"""
    cnt=collections.Counter(); par=collections.defaultdict(set)
    for r in R:
        if r['type']!='Birth' or not r['father']: continue
        g,p,s=person(r['father']); m=person(r['mother'],'F'); cnt[s]+=1
        if g and p and m[0] and m[1] and s: par[(g,p,m[0],m[1])].add(s)
    al={}
    for k,ss in par.items():
        for a in ss:
            for b in ss:
                if a!=b and cnt[a]<=6 and cnt[b]>=5*cnt[a] and dist(a,b)<=2: al.setdefault(a,collections.Counter())[b]+=1
    return {a:c.most_common(1)[0][0] for a,c in al.items()}
def dist(a,b):
    p=list(range(len(b)+1))
    for i,x in enumerate(a):
        q=[i+1]
        for j,y in enumerate(b): q.append(min(p[j]+(x!=y),p[j+1]+1,q[j]+1))
        p=q
    return p[-1]
ALIAS={}
def build(R):
    ALIAS.clear(); a=fixsur(R); ALIAS.update(a)
    fam=collections.defaultdict(list) # (прізвище, ім'я батька) -> родини
    log=collections.Counter()
    yr=lambda f:[c.by for c in f.ch if c.by]
    def getfam(s,fg,fp,mg,mp,y,fd,md,create=True):
        c=[]
        for f in fam[(s,fg)]:
            if f.h.p and fp and not ed1(f.h.p,fp): continue
            if mg and f.w.g and not ed1(f.w.g,mg): continue
            if mp and f.w.p and not ed1(f.w.p,mp): continue
            Y=yr(f)
            if Y and (y-min(Y)>27 or max(Y)-y>27): continue
            c.append(f)
        if len(c)>1:
            e=[f for f in c if f.h.p==fp and f.w.g==mg and f.w.p==mp]
            if len(e)>=1: return e[0]
            if not (fp and mg): log['дитина без певної родини']+=1; return None
            c=[f for f in c if f.h.p==fp]
        if c: 
            f=c[0]
            if fp and not f.h.p: f.h.p=fp; f.h.disp=fd
            if mp and not f.w.p: f.w.p=mp; f.w.disp=md
            if mg and not f.w.g: f.w.g=mg; f.w.disp=md
            return f
        if not create: return None
        h=P(fg,fp,s,'M'); h.disp=fd; w=P(mg,mp,'','F'); w.disp=md
        f=F(h,w); h.fams.append(f); w.fams.append(f); fam[(s,fg)].append(f); return f
    births=sorted((r for r in R if r['type']=='Birth' and r['father']),key=lambda r:(-(len(r['father'].split())+len(r['mother'].split())),r['date']))
    adults=[]
    for r in births:
        fg,fp,s=person(r['father']); m=r['mother'].split(); mg,mp,_=person(r['mother'],'F')
        f=getfam(s,fg,fp,mg,mp,r['date'][0],r['father'],r['mother'])
        if not f: continue
        g=I.given(r['name'].split()[0],r['sex'])[0] if r['name'] else ''
        d=[c for c in f.ch if c.g==g and c.bd and c.bd==r['date']]
        if d: d[0].src.append(r); continue
        c=P(g,fg,s,r['sex'],r['date'][0],r['date']); c.disp=r['name']; c.src.append(r); c.famc=f; f.ch.append(c)
    for r in R:
        if r['type']!='Death': continue
        a=agey(r['age']); y=r['date'][0]; by=y-a if a is not None else None
        nm=r['name'].split()
        if not nm: continue
        if r['father'] and (a is None or a<25):
            fg,fp,s=person(r['father']); g=I.given(nm[0],r['sex'])[0]
            hit=[c for f in fam[(s,fg)] if not(fp and f.h.p and not ed1(fp,f.h.p)) for c in f.ch if ed1(c.g,g) and c.by and by is not None and abs(c.by-by)<=2 and not c.dd and (y,)>=(c.by,)]
            if len(hit)==1: hit[0].dd=r['date']; hit[0].src.append(r); continue
            f=getfam(s,fg,fp,'','',by or y,r['father'],'')
            if not f: continue
            c=P(g,fg,s,r['sex'],by); c.disp=nm[0]; c.dd=r['date']; c.src.append(r); c.famc=f; f.ch.append(c)
        else: adults.append(r)
    # одна дитина з трохи інакше прочитаним по батькові матері -> до великої родини тих самих років
    for k,v in fam.items():
        for b in list(v):
            if len(b.ch)>2 or not b.h.p or not b.w.g: continue
            Y=yr(b)
            c=[a for a in v if a is not b and len(a.ch)>=3 and len(a.ch)>len(b.ch) and a.h.p==b.h.p and a.w.g==b.w.g and Y and yr(a) and min(yr(a))-3<=min(Y) and max(Y)<=max(yr(a))+3]
            if len(c)==1:
                for x in b.ch: x.famc=c[0]; x.link=(x.link+'; ' if x.link else '')+'у показнику по батькові матері інакше: «'+b.w.disp+'»'; c[0].ch.append(x)
                v.remove(b); log['приєднано одиночну дитину']+=1
    fams=[f for v in fam.values() for f in v]
    # шлюби
    for r in (r for r in R if r['type']=='Marriage'):
        g,p,s=person(r['name']); bg,bp,bs=person(r['spouse'],'F'); y=r['date'][0]
        c=[f for f in fam[(s,g)] if (not p or not f.h.p or ed1(p,f.h.p)) and ed1(f.w.g,bg) and (not bp or not f.w.p or ed1(f.w.p,bp)) and not f.md and (not yr(f) or -1<=min(yr(f))-y<=25)]
        if len(c)==1: f=c[0]; log['шлюб знайшов дітей']+=1
        else:
            if len(c)>1: log['шлюб: кілька родин']+=1
            h=P(g,p,s,'M'); h.disp=r['name']; w=P(bg,bp,'','F'); w.disp=r['spouse']; f=F(h,w); h.fams.append(f); w.fams.append(f); fam[(s,g)].append(f); fams.append(f)
        f.md=r['date']; f.src.append(r); f.w.f=bs; f.w.disp=r['spouse']
        if p and not f.h.p: f.h.p=p
        a=agey(r['age']); b=agey(r['sage'])
        if a: f.h.by=y-a
        if b: f.w.by=y-b
    # подружжя -> діти іншої родини
    kids=collections.defaultdict(list)
    for f in fams:
        for c in f.ch: kids[(c.g,c.f)].append(c)
    taken={}
    def attach(x,f):
        if not x.f or not x.p: return
        y=f.md[0] if f.md else (min(yr(f)) if yr(f) else None)
        if not y: return
        c=[]
        for k in kids[(x.g,x.f)]:
            if k.p and not ed1(k.p,x.p): continue
            if k.dd or not k.by or k.sex and k.sex!=x.sex: continue
            if x.by and abs(k.by-x.by)>4: continue
            if not x.by and not 16<=y-k.by<=(40 if not f.md else 35): continue
            c.append(k)
        if len(c)==1:
            k=c[0]; ex=x.by and f.md
            taken.setdefault(id(k),[k]).append((x,f,ex)); log['кандидат один']+=1
        elif c: log['кілька кандидатів']+=1; x.link='кілька кандидатів: '+', '.join(k.src[0]['code'] for k in c[:5])
        else: log['батьків не знайдено']+=1
    for f in fams: attach(f.h,f); attach(f.w,f)
    links=[]
    for v in taken.values():
        k,claims=v[0],v[1:]
        # одна дитина може мати кілька шлюбів, але всі заяви мають бути про одну особу (різні дружини по черзі)
        if len(claims)>1:
            S=[(min(yr(f)) if yr(f) else f.md[0], max(yr(f)) if yr(f) else f.md[0],x,f,ex) for x,f,ex in claims]; S.sort(key=lambda t:t[:2])
            if any(S[i][1]>S[i+1][0] for i in range(len(S)-1)): 
                log['одна дитина, кілька сучасних тезок']+=1
                for x,f,ex in claims: x.link='той самий запис народження підходить і тезці: '+k.src[0]['code']
                continue
        for x,f,ex in claims: links.append((k,x,f,ex))
    for k,x,f,ex in links:
        # x стає k
        if x.sex=='M': f.h=k
        else: f.w=k
        k.fams.append(f); k.fdisp=x.disp; k.link='ЙМОВІРНО: '+('збіг імені, батька, прізвища й віку при шлюбі' if ex else 'збіг імені, батька й прізвища, єдиний придатний за віком')
        if x.sex=='F' and x.p: k.p=x.p
    log['зв\'язано поколінь']=len(links); build.links=links
    allp={}
    for f in fams:
        for x in [f.h,f.w]+f.ch: allp[x.id]=x
    # смерті дорослих
    for r in adults:
        g,p,s=person(r['name'],r['sex'] or 'M'); a=agey(r['age'])
        if not s or not p or a is None: log['доросла смерть без повного імені']+=1; continue
        by=r['date'][0]-a
        c=[x for x in allp.values() if x.g==g and x.f==s and ed1(x.p,p) and not x.dd and (x.by and abs(x.by-by)<=8 or not x.by and x.fams and any(yr(f) and 14<=min(yr(f))-by<=50 and max(yr(f))<=r['date'][0]+1 for f in x.fams))]
        if len(c)==1: c[0].dd=r['date']; c[0].src.append(r); log['доросла смерть прив\'язана']+=1; 
        else: log['доросла смерть: '+('кілька' if c else 'нікого')]+=1
    return fams,allp,log
def comps(fams,allp):
    par={i:i for i in allp}
    def fd(i):
        while par[i]!=i: par[i]=par[par[i]]; i=par[i]
        return i
    for f in fams:
        m=[f.h,f.w]+f.ch
        for x in m[1:]: par[fd(x.id)]=fd(m[0].id)
    c=collections.Counter(fd(i) for i in allp); return c,fd
MONG='JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split()
def gd(d): 
    return f"{d[2]} {MONG[d[1]-1]} {d[0]}" if d[1] and d[2] else str(d[0])
EVT={'Birth':'Народження','Death':'Смерть','Marriage':'Шлюб'}
def src(r,label=None):
    e=label or EVT.get(r['type'],'Запис'); u='https://www.familysearch.org/ark:/61903/1:1:'+r['code']
    b=PARISH
    q=f"«{r['name']}», батько «{r['father']}», мати «{r['mother']}»" if r['type']=='Birth' else f"«{r['name']}» + «{r['spouse']}»" if r['type']=='Marriage' else f"«{r['name']}»"+(f", батько «{r['father']}»" if r['father'] else '')+(f", вік {r['age']}" if r['age'] else '')
    return [f"1 SOUR {e}, {r['date'][0]}; {b}; плівка {r['film']}, кадр {r['frame']}; індекс; {u}",f'2 _EVT {e}',f'2 _BOOK {b}',f"2 _FILM {r['film']}",f"2 _FRAME {r['frame']}",'2 _BASIS індекс',f'2 _TEXT {q}',f'2 _URL {u}']
def raw3(d,sex):
    """написання з показника -> українські ім'я, по батькові, прізвище"""
    p=(d or '').split()
    if not p: return 'Невідомо','',''
    g=I.given(p[0],sex)[1]; k=person(d,sex); pt='';sn=''
    for w in p[1:]:
        if isp(w,sex) and not pt or sex=='F' and len(p)==2 and re.search(r'(ова|ева|ина)$',w.lower()): pt=(I.patr(w,sex) or ('',I.uk(w)))[1]
        else: sn=w
    return g,pt,(I.surname(k[2],sn,sex) if sn else '')
def gedcom(fams,allp,path,keep=None):
    L=['0 HEAD','1 SOUR link-families','1 GEDC','2 VERS 5.5.1','2 FORM LINEAGE-LINKED','1 CHAR UTF-8']
    fs=[f for f in fams if keep is None or f.h.id in keep]
    for x in allp.values():
        if keep is not None and x.id not in keep: continue
        g,pt,sn=raw3(x.disp,x.sex)
        if x.famc:
            fg,fp,fsn=raw3(x.famc.h.disp,'M')
            for m in (m for m in I.MT.values() if m[0]==fg): pt=m[2 if x.sex=='F' else 1]; break
            sn=I.surname(x.f,x.famc.h.disp.split()[-1] if x.famc.h.disp else x.disp.split()[-1],x.sex) if x.f else sn
        elif x.sex=='F' and x.fams and not sn and x.f: sn=I.surname(x.f,x.f,'F')
        L+=[f'0 @P{x.id}@ INDI',f"1 NAME {(g+' '+pt).strip()} /{sn}/",f"1 SEX {x.sex or 'U'}"]
        if x.bd: L+=['1 BIRT','2 DATE '+gd(x.bd)]
        elif x.by: L+=['1 BIRT','2 DATE ABT '+str(x.by)]
        if x.dd: L+=['1 DEAT','2 DATE '+gd(x.dd)]
        if x.link: L.append('1 NOTE '+x.link)
        for r in x.src: L+=src(r)
        for f in x.fams:
            for r in f.src: L+=src(r)
        for f in x.fams: L.append(f'1 FAMS @F{f.id}@')
        if x.famc: L.append(f'1 FAMC @F{x.famc.id}@')
    for f in fs:
        L+=[f'0 @F{f.id}@ FAM',f'1 HUSB @P{f.h.id}@',f'1 WIFE @P{f.w.id}@']+[f'1 CHIL @P{c.id}@' for c in sorted(f.ch,key=lambda c:c.bd or (c.by or 0,0,0))]
        if f.md: L+=['1 MARR','2 DATE '+gd(f.md)]
    L.append('0 TRLR'); open(path,'w',encoding='utf-8-sig').write('\n'.join(L)+'\n'); return len(L)
def parish(v=False):
    R=records(); S=segments(R); R2=[]; ok=False
    for s in S:
        c=collections.Counter(sur((r['father'] or r['name']).split()[-1]) for r in s if (r['father'] or r['name'])); q=share(s)
        ok=q>=.11 and len(s)>40 or q>=.14 and len(s)>4 or q>=.3 or len(s)<4 and ok
        if ok: R2+=s
        if v: print('+' if ok else '-',s[0]['film'],s[0]['frame'],s[-1]['frame'],s[0]['type'],s[0]['date'],s[-1]['date'][1:],len(s),round(q,2),' '.join(f'{a}{n}' for a,n in c.most_common(7)))
    return R,R2
def main():
    global SRC,PARISH
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('folder'); a.add_argument('--signature',default=''); a.add_argument('--surnames'); a.add_argument('--fixes')
    a.add_argument('--parish',default=PARISH); a.add_argument('--out'); a.add_argument('--force',action='store_true'); a.add_argument('-v',action='store_true')
    o=a.parse_args(); SRC=o.folder; PARISH=o.parish
    if o.out and os.path.exists(o.out) and not o.force: sys.exit(f'{o.out} уже є; щоб замінити, додай --force')
    if o.surnames:
        j=json.load(open(o.surnames,encoding='utf-8')); PAT.extend(map(tuple,j.get('patterns',[]))); I.SUR.update(j.get('show',{}))
    if o.fixes: FIX.update(json.load(open(o.fixes,encoding='utf-8')))
    CORE.update(sur(x.strip()) for x in o.signature.split(',') if x.strip())
    if not records(): sys.exit('Записів не знайдено: у теці мають бути файли JSON від fs_collect.js')
    R,R2=parish(o.v) if CORE else (records(),records())
    if not CORE: print('УВАГА: без --signature до родин потраплять і сусідні парафії з тих самих плівок')
    print(len(R),'записів, з потрібної парафії',len(R2),dict(collections.Counter(r['type'] for r in R2)))
    fams,allp,log=build(R2); print(dict(log)); c,_=comps(fams,allp)
    print('осіб',len(allp),'родин',len(fams),'найбільші групи',[n for _,n in c.most_common(8)])
    if o.out: gedcom(fams,allp,o.out); print('записано',o.out)
if __name__=='__main__': main()
