import verify as vf, policy, re, json
from score import amount
def extract(s,ds):
 # Map each JSON value to numeric token positions in the original generated text.
 raw=''.join(t['text'] for t in s['tokens'])
 tokens=[];p=0
 for i,t in enumerate(s['tokens']):
  start=p;p+=len(t['text'])
  if re.search(r'[0-9]',t['text']):tokens.append((start,p,i,t))
 parsed=json.loads(s['answer'])
 if not parsed:
  assert parsed is None
  return {}
 assert raw.startswith('{')
 result={};offset=0
 for key,val in parsed.items():
  m=re.search('"'+key+r'"\s*:\s*',raw[offset:]);assert m
  start=m.end()+offset
  read,offset=json.JSONDecoder().raw_decode(raw,start)
  assert read==val,(key,read,val)
  if key=='final_payable_label' or val is None:continue
  a=vf.money(val,ds)
  if a==None:continue
  selected=[(i,t['text'],t['p']) for st,en,i,t in tokens if st<offset and en>start]
  assert selected and ''.join(t for _,t,_ in selected)==re.sub(r'[^0-9]','',str(val)),(key,val,selected)
  result[key]=(a,selected)
 return result
def features(v,s,ds):
 fields=extract(s,ds)
 z=vf.obj(s)
 b=vf.money(z.get('final_payable'),ds);a=amount(v['answer'],ds)
 assert fields.get('final_payable',(None,))[0]==b
 same=[k for k,(val,toks) in fields.items() if val==b]
 digits=lambda k:[t for _,t,p in fields[k][1]]
 aligned=len(same)>1 and digits(same[0])==digits('final_payable')
 def minp(k):return min(p for _,t,p in fields[k][1])
 trace=[];delta=p1=p2=token=idx=None
 if aligned:
  first=fields[same[0]][1];last=fields[same[-1]][1]
  idx=max(range(len(first)),key=lambda i:last[i][2]-first[i][2])
  token=first[idx][1];p1=first[idx][2];p2=last[idx][2];delta=p2-p1
 for k in same:
  for j,(pos,t,p) in enumerate(fields[k][1]):
   trace.append(dict(field=k,token_position=pos+1,digit_group=j+1,token=t,p=p,largest_rise_pair=(j==idx and k in (same[0],same[-1]))))
 return dict(vanilla=a,structured=b,agreement=a!=None and a==b,label=z.get('final_payable_label'),vmin=vf.replay.confidence(v) if a!=None else None,
    smin=minp('final_payable') if same else None,occurrences=len(same),matching_fields='|'.join(same),
    first_min=minp(same[0]) if same else None,aligned=aligned,token=token,first_p=p1,final_p=p2,rise=delta,
    min_rise=minp('final_payable')-minp(same[0]) if len(same)>1 else None),trace

def screen(v,s,prior):
    ds=v['dataset']
    if prior is None or prior=='review':return [],None
    fields=vf.obj(s)
    a=amount(v['answer'],ds)
    b=vf.money(fields.get('final_payable'),ds)
    if prior not in (a,b):return [],None
    va=vf.replay.confidence(v) if a is not None else None
    try:
        details,_=features(v,s,ds)
    except (AssertionError,ValueError,AttributeError,KeyError,TypeError):
        details={'smin':vf.replay.confidence(s,True),'aligned':False,'first_min':None}
    flags=[]
    if details['aligned'] and prior==b and details['rise']>=.45 and va is not None and va<.50:flags.append('inflation')
    if prior==a and policy.rival({'v':v})>=.10:flags.append('digit rival')
    cash,chg,pre,sub,tax=[vf.money(fields.get(k),ds) for k in ['cash_tendered','change','total_before_rounding','subtotal','tax']]
    if cash==prior and chg and 0<chg<cash and pre and 0<pre<cash and sub and tax and sub+tax==pre:flags.append('cash')
    def fmt(n):return '' if n is None else str(n)
    return flags,dict(dataset=ds,archived=fmt(prior),vanilla=fmt(a),structured=fmt(b),fields=fields,
        vmin=fmt(va),smin=fmt(details['smin']),first_min=fmt(details['first_min']))
