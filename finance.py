import json,re,verify,roles
from decimal import Decimal as D
def traces(c,ds,kind):
 t=c['tokens'];raw=''.join(z['text'] for z in t if not z['special'])
 assert raw.strip()==c['answer'].strip() or raw.strip().replace('<|im_end|>','')==c['answer'].strip(),(raw,c['answer'])
 spans=[];i=0
 for j,z in enumerate(t):
  if z['special']:continue
  if re.search(r'\d',z['text']):spans.append((i,i+len(z['text']),j,z))
  i+=len(z['text'])
 def subset(a,b):
  return [(j+1,z['text'],z['p'],max((u['p'] for u in z['top5'] if u['id']!=z['id'] and re.search(r'\d',u['text'])),default=0)) for l,h,j,z in spans if h>a and l<b]
 if kind in ('v','confirm','branch','broad','full'):
  return {'amount':(c["answer"],subset(0,len(raw)))}
 out={}
 if not verify.obj(c):return out
 # Scan original numeric lexemes so a JSON number such as 17.000 retains its grouping.
 dec=json.JSONDecoder()
 i=raw.index('{')+1
 while True:
  i+=len(raw[i:])-len(raw[i:].lstrip())
  if raw[i]=='}':break
  key,i=dec.raw_decode(raw,i)
  i=raw.index(':',i)+1
  i+=len(raw[i:])-len(raw[i:].lstrip())
  v,j=dec.raw_decode(raw,i)
  if isinstance(v,(str,int,float)) and not isinstance(v,bool):
   out[key]=(v if isinstance(v,str) else raw[i:j],subset(i,j))
  i=j
  i+=len(raw[i:])-len(raw[i:].lstrip())
  if raw[i]=='}':break
  assert raw[i]==','
  i+=1
 return out
def parse(v,ds):
 if v is None:return None
 s=str(v).strip()
 if len(s)>=2 and s.startswith('"') and s.endswith('"'):
  try:s=json.loads(s)
  except ValueError:return None
 if not isinstance(s,str):return None
 s=re.sub(r'\s+RM$','',s,flags=re.I)
 return verify.money(s,ds)
def decide(ds,r,f,y,threshold=.50):
 # No evaluation labels, groups, ids, conditions or selection roles.
 def val(k,n='amount'):return parse(f.get(k,{}).get(n,(None,))[0],ds)
 def prob(k,n='amount'):return min((t[2] for t in f.get(k,{}).get(n,('',[]))[1]),default=0)
 def rival(k,n='amount'):return max((t[3] for t in f.get(k,{}).get(n,('',[]))[1]),default=0)
 def read(k,names):return [val(k,n) for n in names.split()]
 b,base,tx,pre,rd,cash,td,ch=read('roles','bill base tax pre rounding cash tendered change')
 st,sub,ex,tax,before,sc,sh=read('s','final_payable subtotal tax_exclusive_amount tax total_before_rounding cash_tendered change')
 au,paid,ac,ah=read('audit','payable paid cash change')
 v=verify.money(r['v']['answer'],ds);crop=parse(r['confirm']['answer'],ds)
 p=prob('roles','bill');pc=prob('confirm')
 s=verify.obj(r['s']);a=verify.obj(r.get('audit') or {})
 label=str(s.get('final_payable_label') or '').upper()
 alabel=str(a.get('payable_label') or '').upper()
 sf=td if td is not None else cash
 def net(c,h):return c-h if c is not None and h is not None and c>h>0 else None
 rn=net(sf,ch);sn=net(sc,sh);an=net(ac,ah)
 ps=min(prob('roles','tendered' if td is not None else 'cash'),prob('roles','change'))
 pp=min(prob('s','cash_tendered'),prob('s','change'))
 def summed(x,z):return x+z if x and z and x>0 and z>0 else None
 def rounded(x,z):return x+z if x and z and 0<abs(z)<=D('0.50') else None
 taxsum=summed(base,tx);ssum=summed(ex,tax)
 rounding=rounded(pre,rd)
 direct=b is not None and b>0 and p>=threshold
 source='';target=None;second='';secondary=None
 if y is not None and direct:
  # Across two extractions, require positive change, exact settlement, and an observed candidate.
  if rn==b and ps>=threshold:
   if sn==b and pp>=threshold and (b in (crop,st,au,sub,before,paid) or rounding==b):
    source='two settlements'
   elif b==st and b in (au,v) and ch==sh and (sc==b==cash or sn is None):
    source='bill consensus + separate tender'
   elif sn is None and sf==st and re.search(roles.TENDER,label) and b in (sub,before,ex):
    source='tender label + settlement'
   elif b==st and prob('s','final_payable')>=threshold and sc==sf and sh!=ch and prob('s','change')<threshold and prob('roles','change')>=.90:
    source='weak conflicting change'
  if not source and sn==b and pp>=threshold and rn is None and b in (sub,before,st) and b in (base,pre):
   source='settlement + base'
  if source:target=b
  # No blind tax doubling. Require named CGST/SGST rates or explicit components.
  parts=a.get('tax_components') or []
  rates={}
  if isinstance(parts,list):
   for text in parts:
    m=re.fullmatch(r'(CGST|SGST)\s*([0-9]+(?:\.[0-9]+)?)\s*%',str(text),re.I)
    if m:rates[m[1].upper()]=D(m[2])
  if base and base>0 and len(rates)==2 and base==sub and tx==tax and all((base*z/100).quantize(D('0.01'))==tax for z in rates.values()) and base+tax*2==b and b in (v,st,au,crop):
   second='explicit split rates'
  elif b==au and roles.safe(alabel) and b==cash==ac==sub and v==tax and re.search('TAX|GST|VAT',label) and sn is None and rn is None:
   second='tax component + applied cash'
  if second:secondary=b
 # An alternative must be explicitly read elsewhere, even if two cash ledgers agree.
 if y is not None and rn and rn==sn and min(pp,ps)>=threshold and rn==crop and rn!=b:
  secondary=rn;second='two settlements + crop'
 # Simpler comparator: cash equation plus a second occurrence, with no label checks.
 simple=None
 if direct and rn==b and ps>=threshold and b in (st,au,sub,before,ex,v,crop):
  simple=b
 # Separately test a review-only extension that checks a second equation or explicit financial role.
 extra_votes={}
 def vote(x,why):
  if x is not None and x>0:extra_votes.setdefault(x,[]).append(why)
 if y=='review':
  if v and v==st==au and roles.safe(label) and roles.safe(alabel) and v==ssum and sub==ex and min(prob('s','subtotal'),prob('s','tax'),prob('s','final_payable'),prob('audit','payable'))>=threshold and max(p,pc)<threshold:
   vote(v,'supported prior vs weak rereads')
  if direct and ch==0 and b==sf==base==pre==sub and st==0 and re.search(r'KEMBALI|CHANGE',label) and ps>=threshold:
   vote(b,'zero change labeled as total')
  if direct and b==crop==before==pre and base==sub and base and base>b and pc>=threshold:
   discounts=a.get('discounts')
   if isinstance(discounts,list) and len(discounts)==1 and parse(discounts[0],ds)==b-base:
    vote(b,'signed discount + crop')
  if sn and sn==an==ssum==taxsum==pre and pp>=threshold and sc==st and re.search(roles.TENDER,alabel):
   vote(sn,'two settlements + tax sum vs tender')
  if direct and base and base==ex and tx and tx==tax and rd and rd==val('audit','rounding') and base+tx+rd==b and min(prob('roles','base'),prob('roles','tax'),prob('roles','rounding'))>=threshold and b in (sf,crop,st,au):
   vote(b,'base + tax + signed rounding')
 supplement=next(iter(extra_votes)) if len(extra_votes)==1 else None
 return dict(simple_candidate=simple,supplement=supplement,supplement_reason=' / '.join(extra_votes.get(supplement,[])),audit_payable=au,structured_subtotal=sub,structured_exclusive=ex,structured_tax=tax,structured_change=sh,structured_cash=sc,audit_rounding=val('audit','rounding'),audit_label=alabel,structured_before=before,p_structured_net=pp,p_tax=prob('roles','tax'),p_base=prob('roles','base'),p_rounding=prob('roles','rounding'),p_structured_tax=prob('s','tax'),p_subtotal=prob('s','subtotal'),p_audit=prob('audit','payable'),p_vanilla=prob('v'),bill=b,p_bill=p,rival_bill=rival('roles','bill'),p_settlement=ps,p_change=prob('roles','change'),p_old_change=prob('s','change'),p_structured=prob('s','final_payable'),p_crop=pc,vanilla_raw_amount=v,structured_total=st,crop=crop,scalar_tender=sf,scalar_change=ch,scalar_net=rn,structured_net=sn,audit_net=an,scalar_tax_sum=taxsum,structured_tax_sum=ssum,scalar_round=rounding,base=base,tax=tx,pre=pre,rounding=rd,cash=cash,tendered=td,change=ch,match_crop=b!=None and b==crop,match_net=b!=None and b==rn,component_sum=b!=None and b==taxsum,round_sum=b!=None and b==rounding,primary=target,evidence=source,extra=secondary,extra_evidence=second)
