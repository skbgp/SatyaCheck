import json, re, math, csv, statistics, collections
from decimal import Decimal
from pathlib import Path

def clean(s):
    return re.sub(r'^(?:Rp\.?|RM|\$)\s*','',s.strip(),flags=re.I)

def amount(s, dataset):
    if not s: return None
    text=clean(s)
    if re.fullmatch(r'-?\d+(?:\.\d{1,2})?',text):
        return Decimal(text)
    if re.fullmatch(r'-?\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?',text):
        return Decimal(text.replace(',',''))
    if dataset=='cord' and re.fullmatch(r'-?\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?',text):
        return Decimal(text.replace('.','').replace(',','.'))
    if dataset=='cord' and re.fullmatch(r'-?\d+,\d{2}',text):
        return Decimal(text.replace(',','.'))
    return None

def score(row):
    ds=row['dataset']
    answer=row['answer']
    label=row['label']
    a=amount(answer,ds)
    b=amount(label,ds)
    if label is not None: assert b is not None,label
    if label is None: status='unlabelled'
    elif answer.upper()=='NONE' or 'illegible_complete' in answer: status='abstain'
    elif a is None: status='invalid'
    elif a!=b: status='mismatch'
    elif clean(answer)!=clean(label): status='format'
    else: status='exact'
    tokens=row['tokens']
    assert tokens
    for t in tokens:
        assert len(t['top5'])==5 and math.isfinite(t['p']) and 0<=t['p']<=1
        assert sum(x['p'] for x in t['top5'])<=1.00001
        assert t['id'] in [x['id'] for x in t['top5']]
    digits=[t for t in tokens if not t['special'] and re.search('[0-9]',t['text'])]
    weak=min(digits,key=lambda t:t['p'],default=None)
    return dict(dataset=ds,id=row['id'],label=label,answer=answer,status=status,
        min_digit_token_p=weak['p'] if weak else None,
        weakest_token=weak['text'] if weak else None,
        runner_up=weak['top5'][1]['text'] if weak else None,
        runner_up_p=weak['top5'][1]['p'] if weak else None,
        delta=str(a-b) if a is not None and b is not None else None,
        image_sha256=row['image_sha256'],seconds=row['seconds'])

def summary(rows):
    print(len(rows),collections.Counter(r['status'] for r in rows))
    accepted=[r for r in rows if r['status'] in ('exact','format','mismatch')]
    for cut in [0,.9,.95,.99,.999]:
        kept=[r for r in accepted if r['min_digit_token_p']>=cut]
        print(cut,len(kept),sum(r['status']=='mismatch' for r in kept))
    for wrong in [True,False]:
        vals=[r['min_digit_token_p'] for r in accepted if (r['status']=='mismatch')==wrong]
        if vals:print('wrong',wrong,'median',statistics.median(vals))

if __name__=='__main__':
    out=Path(__file__).resolve().parent
    out.mkdir(exist_ok=True)
    manifest=json.load(open(out/'manifest.json'))
    raw=[json.loads(l) for l in open(out/'predictions.jsonl')]
    assert len(raw)==len(manifest)==447
    seen={}
    rows=[]
    for r,(ds,k,l,_,sha) in zip(raw,manifest):
        assert (r['dataset'],r['id'],r['label'],r['image_sha256'])==(ds,k,l,sha)
        rows.append(dict(**score(r),duplicate_of=seen.get(sha,'')))
        seen.setdefault(sha,k)
    for ds in ['cord','sroie','all']:
        subset=[r for r in rows if ds in ('all',r['dataset'])]
        print(ds)
        summary(subset)
    print('unique')
    summary([r for r in rows if not r['duplicate_of']])
    for r in rows:
        if r['status'] not in ['exact','format']:print(r['dataset'],r['id'],r['label'],r['answer'][:65],r['min_digit_token_p'])
    with (out/'scores.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print('tokens',sum(len(r['tokens']) for r in raw))
