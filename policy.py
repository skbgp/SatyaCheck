"""Frozen conservative replay. The only inputs are prior predictions, dataset and fresh reads."""
from decimal import Decimal
import re
from score import amount
def disagreement(r,f,b):
    if f is None or b is None or f==b: return {}
    if f.is_signed()!=b.is_signed():return dict(conflict='sign')
    strings=[format(n,'f') for n in (f,b)]
    if re.sub(r'\d','D',strings[0])!=re.sub(r'\d','D',strings[1]):return dict(conflict='different width or scale')
    if sum(x!=y for x,y in zip(*strings))!=1:return dict(conflict='multiple digits')
    seq=[[t for t in r[key]['tokens'] if t['text'].isdigit()] for key in ('full','broad')]
    if any(''.join(t['text'] for t in z)!=s.replace('.','').lstrip('-') for s,z in zip(strings,seq)):
        return dict(conflict='unaligned')
    if len(seq[0])!=len(seq[1]):return dict(conflict='unaligned')
    changes=[(x,y) for x,y in zip(*seq) if x['text']!=y['text']]
    if len(changes)!=1:return dict(conflict='unaligned')
    x,y=changes[0]
    def alt(t,o):return next((a['p'] for a in t['top5'] if a['text']==o['text']),None)
    return dict(conflict='one digit',full_token=x['text'],broad_token=y['text'],p_full=x['p'],p_crop=y['p'],
                p_crop_in_full=alt(x,y),p_full_in_crop=alt(y,x),lead=y['p']-x['p'])

def evidence(d,x,r):
    # The original policy has no standalone token probability. Prefer the vanilla trace when both gave the amount.
    a=x['archived']
    s=Decimal(d['structured']) if d['structured'] else None
    v=x['vanilla']
    assert a in (v,s)
    src='vanilla' if a==v else 'structured'
    e=dict(old=a,original_proxy=src,old_min=float(d['vmin'] if a==v else d['smin']),
           vanilla=v,structured=s,vanilla_min=d['vmin'],structured_min=d['smin'],first_structured_min=d['first_min'])
    for k in ('full','broad'):
        e[k]=x[k]
        e[k+'_raw']=x[k+'_raw']
        e[k+'_min']=x[k+'_min']
        e[k+'_none']=x[k+'_raw'].strip().upper()=='NONE'
        e[k+'_none_p']=next((t['p'] for t in r[k]['tokens'] if t['text']=='NONE'),None)
    e.update(disagreement(r,x['full'],x['broad']))
    return e

def policy(e,mode='strict',review=0,cut=.90,margin=.10,weak=.50):
    a,f,b=e['old'],e['full'],e['broad']
    if e['full_none'] and e['broad_none']:return None,'both NONE'
    if f is not None and f==b:
        if a!=f:return f,'fresh agreement'
        if review>=2 and max(e['full_min'],e['broad_min'])<weak:return 'review','both readings weak'
        return a,'unanimous'
    if f is not None and e['broad_none']:
        if a!=f and e['full_min']>=.80:return f,'strong full with crop NONE'
        if review>=3 and e['full_min']<weak:return 'review','weak full with crop NONE'
        return a,'retain on crop NONE'
    if f==a and e.get('conflict')=='one digit':
        if e['p_crop_in_full'] is not None:
            if e['p_crop']>=cut and e['lead']>=margin:return b,'strong crop token'
            if mode=='support' and b in (e['vanilla'],e['structured']) and e['p_crop']>=.80:
                return b,'crop plus prior alternative'
        if review>=1:return 'review','unresolved one digit'
    return a,e.get('conflict','unusable read')

def low_support(e,mode,threshold):
    y,reason=policy(e,mode)
    if y!=e['old']:return y,reason
    scores=[e[k+'_none_p'] if e[k+'_none'] else e[k+'_min'] if e[k] is not None else None for k in ('full','broad')]
    if None not in scores and max(scores)<threshold:return 'review','both fresh scores below cutoff'
    return y,reason

def digits(y):return [a for a in y['tokens'] if a['text'].isdigit()]
def single(u,v):return len(u)==len(v) and sum(x!=y for x,y in zip(u,v))==1
def rival(t):
 return max([0]+[a['p'] for tok in digits(t['v']) for a in tok['top5'] if a['text'].isdigit() and single(tok['text'],a['text'])])
def diff(y,other):
 ts=digits(y);us=digits(other)
 if len(ts)!=len(us):return None
 changes=[(u,v) for u,v in zip(ts,us) if u['text']!=v['text']]
 if len(changes)!=1:return None
 u,v=changes[0]
 if not single(u['text'],v['text']):return None
 return (u['p'],v['p'],next((a['p'] for a in u['top5'] if a['text']==v['text']),0))
def decide(d,r):
    ds=d['dataset']
    x=dict(archived=Decimal(d['archived']),vanilla=Decimal(d['vanilla']) if d['vanilla'] else None)
    for k in ['full','broad','bill']:
        x[k+'_raw']=r[k]['answer']
        x[k]=amount(r[k]['answer'],ds)
        x[k+'_min']=min((u['p'] for u in r[k]['tokens'] if any(c.isdigit() for c in u['text'])),default=None)
    e=evidence(d,x,r)
    y,reason=low_support(e,'support',.60)
    bill=x['bill']
    out=dict(**e,bill=bill,bill_min=x['bill_min'],stage1=y,stage1_reason=reason,final=y,reason=reason)
    if y is None or y=='review':return out
    z={k:amount(str(v),ds) for k,v in (d['fields'] or {}).items()}
    cash,chg,pre,sub,tax=[z.get(k) for k in ['cash_tendered','change','total_before_rounding','subtotal','tax']]
    if cash==y and chg and 0<chg<cash and pre and 0<pre<cash and sub and tax and sub+tax==pre:
        out.update(final='review',reason='cash tendered with lower tax-supported total')
    elif bill is not None and bill!=y and x['full']==x['broad']==y and single(str(bill),str(y)):
        f,b=[diff(r[k],r['bill']) for k in ['full','broad']]
        if f and b and f[2] and b[2]:
            out.update(narrow_p=f[1],full_disputed=f[0],broad_disputed=b[0],alt_full=f[2],alt_broad=b[2])
            if f[1]>max(f[0],b[0]):
                if e['structured']==bill:out.update(final=bill,reason='stronger narrow token plus structured final')
                else:out.update(final='review',reason='stronger narrow token without structured support')
    return out
