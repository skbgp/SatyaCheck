"""Exploratory replay using saved outputs. Labels are used only after decisions."""
import sys,json,re,csv,collections
from pathlib import Path
root=Path(__file__).resolve().parent
src=root.parent/'structured'
sys.path.insert(0,str(src))
from score import amount

def confidence(row,structured=False):
    tokens=row['tokens']
    if structured:
        text=''.join(t['text'] for t in tokens)
        match=re.search(r'"final_payable"\s*:\s*',text)
        if not match:return 0
        pos=0
        selected=[]
        for t in tokens:
            pos+=len(t['text'])
            if pos>match.end():selected.append(t)
        tokens=selected
    return min((t['p'] for t in tokens if re.search('[0-9]',t['text'])),default=0)

def decide(v,s,threshold=0.7):
    ds=v['dataset']
    obj=json.loads(s['answer'])
    def money(k):
        return amount(obj.get(k),ds)
    a=amount(v['answer'],ds)
    b=money('final_payable')
    name=(obj.get('final_payable_label') or '').upper()
    sub,tax,ex,cash,change,pre,paid=map(money,['subtotal','tax','tax_exclusive_amount','cash_tendered','change','total_before_rounding','payment_amount'])
    net=cash-change if None not in (cash,change) else None
    va,sb=confidence(v),confidence(s,True)
    strong=bool(re.search(r'\b(PAYABLE|DUE|AFTER ADJ|ATF RND|AFTER ROUNDING)\b',name))
    bad=bool(re.search(r'KEMBALI|CHANGE|TUNAI|TENDER|ROUND ADJ|EXCLUSIVE OF TAX|GST TAX AMT|TOTAL INCLUDES',name))
    pick=a
    why='vanilla default'
    if a is None:
        pick=b
        why='numeric fallback'
    elif a==b:why='agreement'
    elif b is not None and not bad:
        if b==net and a!=net:
            pick=b
            why='structured matches cash less change'
        elif strong and sb>=0.75 and (va<0.9 or a==ex or a==change):
            pick=b
            why='explicit payable label and probability gate'
    cause=''
    rescue=None
    if pick==b and re.search('KEMBALI|CHANGE',name):
        cause='change label'
    elif pick==tax and 'TOTAL INCLUDES' in name and pick!=sub:
        cause='tax component'
    elif pick==ex and 'EXCLUSIVE OF TAX' in name and pick!=sub:
        cause='tax exclusive'
    elif pick==a==b and pick==cash and change and change>0 and pre==net:
        cause='cash tendered'
    elif pick==a==b and net is not None and net!=pick and va<threshold:
        cause='low vanilla probability and payment conflict'
    if cause in ['tax component','tax exclusive'] and sub is not None and sub==pre and sub==net:
        rescue=sub
    return dict(vanilla=a,structured=b,higher_p=b if a is None or (b is not None and sb>va) else a,
        selected=pick,reason=why,v_min=va,s_min=sb,warning=cause,alternative=rescue,
        field=name,net=net,subtotal=sub,tax=tax,pre=pre,change=change)

def main():
    data=[]
    for vl,sl in zip(open(src/'vanilla.jsonl'),open(src/'predictions.jsonl'),strict=True):
        v,s=map(json.loads,[vl,sl])
        assert all(v[k]==s[k] for k in ('dataset','id','label','image_sha256'))
        r=decide(v,s)
        label=amount(v['label'],v['dataset'])
        r.update(dataset=v['dataset'],id=v['id'],label=label,image_sha256=v['image_sha256'])
        data.append(r)
    assert len(data)==447
    summary=[]
    for mode in ['vanilla','structured','higher_p','selected','field_review','review_all','recover']:
        counts=collections.Counter()
        for r in data:
            target=r['label']
            val=r.get(mode,r['selected'])
            if mode in ['field_review','review_all','recover'] and r['warning']:
                if mode=='recover' and r['alternative'] is not None:val=r['alternative']
                elif mode!='field_review' or not r['warning'].startswith('low'):val='review'
            r[mode]=val
            if target is None: continue
            if r['vanilla'] is None:base='missing'
            else:base='good' if r['vanilla']==target else 'bad'
            outcome='review' if val=='review' else 'missing' if val is None else 'good' if val==target else 'bad'
            counts[base+'_'+outcome]+=1
            counts[outcome]+=1
        counts['total_reviews_including_unlabelled']=sum(r[mode]=='review' for r in data)
        print(mode,dict(counts))
        summary.append(dict(mode=mode,**counts))
    for r in data:
        if r['warning'] or r['selected']!=r['vanilla']:
            print(r['id'],r['label'],r['selected'],r['reason'],r['warning'],r['alternative'])
    for name,rows in [('decisions',data),('summary',summary)]:
        with open(root/(name+'.csv'),'w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)),restval=0)
            w.writeheader()
            w.writerows(rows)
if __name__=='__main__': main()
