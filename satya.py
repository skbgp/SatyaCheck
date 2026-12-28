"""SatyaCheck V11. Replay recorded evidence or read a new receipt."""
from pathlib import Path
import argparse, csv, gzip, json, tempfile
import scoring as evaluate
from score import amount

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'testdata'
def verify_sources():
    assert evaluate.sha((DATA/'manifest.json').read_bytes())==evaluate.load('freeze.json')['manifest.json']
    assert evaluate.sha((ROOT/'freeze.json').read_bytes())==(ROOT/'freeze.sha256').read_text().strip()
    for key,digest in evaluate.load('freeze.json').items():
        if (ROOT/key).is_file():
            assert evaluate.sha((ROOT/key).read_bytes())==digest,key
    for key,digest in evaluate.load('rules.lock.json').items():
        assert evaluate.sha((ROOT/key).read_bytes())==digest,key

def output(r):
    y,why=r['v11']
    status='abstain' if y is None else 'review' if y=='review' else 'accept'
    trail=[r[k][1] for k in ('decision','v3','final','v5','v6','v7','v8','v9','v10','v11')]
    return dict(status=status,answer=y if status=='accept' else None,
                vanilla=r['v']['answer'],v10=r['v10'][0],check=r['v11_plan'][0] if r['v11_plan'] else None,
                reason=next((t for t in reversed(trail) if not t.startswith('retain V')),why))

def replay(path,case,save,token_path):
    docs=json.loads((DATA/'manifest.json').read_text())
    records=[]
    tokens=[]
    with gzip.open(path,'rt') if path.suffix=='.gz' else path.open() as stream:
        for line in stream:
            r=json.loads(line)
            d=docs[r['index']]
            if case and d['id']!=case:continue
            if d['dataset']=='india':
                assert evaluate.sha(next(DATA.glob(d['id']+'.*')).read_bytes())==d['sha256']
            # Rebuild the decisions from Patram outputs, compare them with the
            # recorded run, then use labels for scoring only.
            x=evaluate.per_page(d,r,None,tokens)
            x['status']=output(r)['status']
            records.append(x)
            if case:
                print(json.dumps(dict(id=case,**output(r),reference=x['reference'],structured=r['s']['answer'],
                                      rows=r.get('rows11',{}).get('answer'),confirmation=x['v11_check']),indent=2,default=str))
    assert records,'No matching case'
    assert len(set(x['index'] for x in records))==len(records)
    if not case and path==DATA/'responses.jsonl.gz':assert len(records)==192
    if token_path:
        with token_path.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(tokens[0]))
            writer.writeheader()
            writer.writerows(tokens)
    if save:
        cols='id dataset condition vanilla v10 v11 status reference vanilla_status v10_status v11_status v11_trigger v11_reason'.split()
        with save.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore')
            writer.writeheader()
            writer.writerows(records)
    if case:return
    for group in ('all','wildreceipt','india'):
        subset=[x for x in records if group in ('all',x['dataset'])]
        if not subset:continue
        print(f'\n{group}   n={len(subset)}')
        print('method     correct  silent  review  abstain  accuracy  coverage  review share')
        for method in ('vanilla','v10','v11'):
            m=evaluate.metrics(group,subset,'vanilla',method)
            c,e,v,a=[m['after_'+k] for k in ('correct','wrong','review','abstain')]
            acc=f'{c/(c+e):.2%}' if c+e else 'n/a'
            print(f'{method:10} {c:7} {e:7} {v:7} {a:8} {acc:>9} {(c+e)/len(subset):9.2%} {v/len(subset):12.2%}')
        for base in ('vanilla','v10'):
            m=evaluate.metrics(group,subset,base,'v11')
            print(f"vs {base}   fixes {m['fixed']}   breaks {m['broken']}   correct to review {m['good_reviewed']}   abstain to wrong {m['new_wrong']}")

def run(args):
    import torch,inference
    if torch.cuda.device_count()<2:raise SystemExit('Fresh inference requires two CUDA GPUs.')
    with tempfile.TemporaryDirectory() as t:
        model=Path(t)/'model'
        inference.fetch(model,evaluate.load('patram.lock.json'))
        reader=inference.load(model,torch)
        if args.image:
            row=inference.predict(args.image.read_bytes(),args.dataset,reader)
            print(json.dumps(output(row),indent=2))
            if args.out:args.out.write_text(json.dumps(row)+'\n')
            return
        with args.out.open('x') as f:
            for d in json.loads((DATA/'manifest.json').read_text()):
                if args.batch=='india' and d['dataset']!='india':continue
                filename=next(DATA.glob(d['id']+'.*')) if d['dataset']=='india' else args.wild_dir/(d['id']+'.jpg')
                data=filename.read_bytes()
                assert evaluate.sha(data)==d['sha256']
                r=inference.predict(data,d['dataset'],reader,d['index'])
                print(json.dumps(r),file=f,flush=True)
                print(d['id'],output(r),flush=True)

def main():
    if not __debug__:raise SystemExit('Run without -O so replay checks stay enabled.')
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument('--image',type=Path)
    mode.add_argument('--batch',choices=['all','india'])
    mode.add_argument('--responses',type=Path,default=DATA/'responses.jsonl.gz')
    ap.add_argument('--case')
    ap.add_argument('--dataset',choices=['wildreceipt','india'],default='india')
    ap.add_argument('--wild-dir',type=Path,default=Path('wild'))
    ap.add_argument('--out',type=Path)
    ap.add_argument('--tokens',type=Path,help='Export token probabilities during replay')
    a=ap.parse_args()
    verify_sources()
    if (a.batch or a.image) and (a.case or a.tokens):ap.error('--case and --tokens apply to replay only')
    if a.batch and not a.out:ap.error('Use --out NEW.jsonl for fresh batch results')
    if a.batch or a.image:run(a)
    else:replay(a.responses,a.case,a.out,a.tokens)

if __name__=='__main__':main()
