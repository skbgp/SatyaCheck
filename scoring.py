"""Reproduce the locked study directly from the supplied raw Kaggle output."""
from pathlib import Path
from collections import Counter
import io,json,hashlib,math
from decimal import Decimal
from PIL import Image
import v5,v6,v7,v8,v9,v10,v11,roles,gate,verify,policy,candidate,views
from score import amount
P=Path(__file__).resolve().parent
FREEZE=(P/'freeze.sha256').read_text().strip()
def sha(b):return hashlib.sha256(b).hexdigest()
def load(k):return json.loads((P/k).read_text())
def status(v,ref):
    if v is None:return 'abstain'
    if v=='review':return 'review'
    return 'correct' if v==ref else 'wrong'
def check_call(call,point=None):
    assert call['tokens'] and call['seconds']>0
    for j,t in enumerate(call['tokens']):
        top=t['top5']
        assert len({a['id'] for a in top})==len(top)==5
        # A failed softmax can produce a complete NaN row. Keep the original
        # file intact and mark that token's missing probabilities in the export.
        if math.isnan(t['p']):
            assert all(math.isnan(a['p']) for a in top)
            continue
        assert all(0<=a['p']<=1 for a in top) and sum(a['p'] for a in top)<=1.00001
        assert all(a['p']>=b['p'] for a,b in zip(top,top[1:]))
        assert 0<=t['p']<=1
        if point and j==point['position']:assert t['id']==point['token_id']
        else:assert math.isclose(t['p'],top[0]['p'],abs_tol=.000001)
        assert any(a['id']==t['id'] and a['text']==t['text'] and math.isclose(t['p'],a['p'],abs_tol=.000001) for a in top)
def per_page(d,r,archive,ts):
    ds=d['dataset'];v=r['v'];s=r['s']
    assert d['index']==r['index'] and r['sha256']==d['sha256'] and ds==v['dataset']
    if archive:
        data=archive.read(str(d['index']))
        assert sha(data)==d['sha256']
        im=Image.open(io.BytesIO(data)).convert('RGB')
        assert sha(im.tobytes())==d['pixels']
    plan=verify.plan(v,s)
    assert ('audit' in r)==bool(plan['risk']) and ('branch' in r)==bool(plan['branch'])
    pre,why=verify.finish(v,s,r.get('audit'),r.get('branch'))
    assert json.loads(json.dumps([pre,why],default=str))==r['decision']
    tags,inp=gate.screen(v,s,pre)
    assert tags==r['tags'] and bool(tags)==('crop' in r)
    y,reason=pre,why
    calls={k:r[k] for k in ('v','s','audit','branch') if k in r}
    crop=r.get('crop',{})
    previous=pre
    if tags:
        assert crop['anchors']==views.anchors(crop['locate']['answer'])
        if archive:
            assert list(im.size)==crop['size']
            for k in ['full','bill','broad','payment','change']:
                box=None if k=='full' else list(views.bounds(im,crop['anchors'],k))
                assert box==crop[k]['box']
                img=im if box is None else views.crop(im,box)
                assert sha(img.tobytes())==crop[k]['pixels']
        calls.update({k:crop[k] for k in views.PROMPTS})
        result=candidate.decide(inp,crop)
        y,reason,previous=result['candidate'],result['candidate_reason'],result['final']
    assert json.loads(json.dumps([y,reason],default=str))==r['v3']
    v3,why3=y,reason
    flags=roles.screen(r,v3)
    required=bool(flags or v5.screen(r,v3))
    assert flags==r['flags'] and required==('roles' in r)==('confirm' in r)
    if required:
        for k in ['roles','confirm']:calls[k]=r[k]
        if archive:
            box=roles.bounds(im,r['roles'],ds)
            assert list(box)==r['confirm']['box'] and sha(views.crop(im,box).tobytes())==r['confirm']['pixels']
    y,reason=roles.decide(r,v3,why3,flags)
    assert json.loads(json.dumps([y,reason],default=str))==r['final']
    assert r['v5_flags']==v5.screen(r,y)
    assert ('enhanced' in r)==(y=='review')
    if y=='review':
        calls['enhanced']=r['enhanced']
        if archive:
            assert sha(v5.contrast(im).tobytes())==r['enhanced']['pixels']
    result5,why5=v5.safe_decide(r,y)
    assert json.loads(json.dumps([result5,why5],default=str))==r['v5']
    trigger6=v6.plan(r,result5)
    assert trigger6==r['v6_trigger']
    assert ('rounding_read' in r)==bool(trigger6 and result5!='review')
    proposal6=v6.propose(r,result5,r.get('rounding_read')) if trigger6 else None
    assert json.loads(json.dumps(proposal6,default=str))==r['v6_proposal']
    assert ('confirm6' in r)==bool(proposal6)
    for k in ('rounding_read','confirm6'):
        if k not in r:continue
        calls[k]=r[k]
        if archive:
            base=im
            image,box=v6.rounding_image(base) if k=='rounding_read' else (base,None)
            assert (list(box) if box else None)==r[k]['box'] and list(image.size)==r[k]['size']
            assert sha(image.tobytes())==r[k]['pixels']
    result6,why6=v6.finish(r,result5,proposal6,r.get('confirm6'))
    assert json.loads(json.dumps([result6,why6],default=str))==r['v6']
    plan7=v7.plan(r,result6)
    assert json.loads(json.dumps(plan7,default=str))==r['v7_plan']
    assert ('confirm7' in r)==bool(plan7)
    if plan7:
        calls['confirm7']=r['confirm7']
        if archive:
            base=im
            image=v7.image_for(base,plan7[0])
            assert sha(image.tobytes())==r['confirm7']['pixels']
            assert list(image.size)==r['confirm7']['size']
    result7,why7=v7.decide(r,result6,plan7,r.get('confirm7'))
    assert json.loads(json.dumps([result7,why7],default=str))==r['v7']
    plan8=v8.plan(r,result7)
    assert json.loads(json.dumps(plan8,default=str))==r['v8_plan']
    for key in ('rows8','confirm8'):
        assert (key in r)==bool(plan8)
        if plan8:
            calls[key]=r[key]
            if archive:
                base=im
                image=v8.image_for(base,plan8[0]) if key=='rows8' else base
                assert sha(image.tobytes())==r[key]['pixels'] and list(image.size)==r[key]['size']
    result8,why8=v8.decide(r,result7,plan8,r.get('rows8'),r.get('confirm8'))
    assert json.loads(json.dumps([result8,why8],default=str))==r['v8']
    plan9=v9.plan(r,result8)
    assert json.loads(json.dumps(plan9,default=str))==r['v9_plan']
    for key in ('rows9','confirm9'):
        assert (key in r)==bool(plan9)
        if plan9:
            calls[key]=r[key]
            if archive:
                base=im
                image=v9.image_for(base,key=='confirm9')
                assert sha(image.tobytes())==r[key]['pixels'] and list(image.size)==r[key]['size']
    result9,why9=v9.decide(r,result8,plan9,r.get('rows9'),r.get('confirm9'))
    assert json.loads(json.dumps([result9,why9],default=str))==r['v9']
    plan10=v10.plan(r,result9)
    assert json.loads(json.dumps(plan10,default=str))==r['v10_plan']
    for key in ('rows10','confirm10'):
        assert (key in r)==bool(plan10)
        if plan10:
            calls[key]=r[key]
            if archive:
                base=im
                image=v10.image_for(base,key=='confirm10')
                assert sha(image.tobytes())==r[key]['pixels'] and list(image.size)==r[key]['size']
    result10,why10=v10.decide(r,result9,plan10,r.get('rows10'),r.get('confirm10'))
    assert json.loads(json.dumps([result10,why10],default=str))==r['v10']
    plan11=v11.plan(r,result10)
    assert json.loads(json.dumps(plan11,default=str))==r['v11_plan']
    assert v11.failures(r)==r['failed_before_v11']
    extra=[]
    for key,view,alt,prompt in v11.extra_specs(r,plan11):
        extra.append(key)
        calls[key]=r[key]
        assert r[key]['view']==view
        if archive:
            image=v11.image_for(im,view,alt)
            assert sha(image.tobytes())==r[key]['pixels'] and list(image.size)==r[key]['size']
    assert extra==[key for key in v11.KEYS if key in r]
    result11,why11=v11.finish(r,result10,plan11)
    assert json.loads(json.dumps([result11,why11],default=str))==r['v11']
    ref=amount(d['label'],ds)
    assert (ref is None)==d['condition'].startswith('missing')
    ident={k:d[k] for k in ('index','dataset','id','condition')}
    row=dict(**ident,v11=result11,v11_reason=why11,v11_trigger=plan11[0] if plan11 else None,
             failed_before_v11=' | '.join(r['failed_before_v11']),v11_extra_calls=len(extra),v11_extra_seconds=sum(r[k]['seconds'] for k in extra),
             v11_rows=r.get('retry_rows11',r.get('rows11',{})).get('answer'),v11_check=r.get('retry_confirm11',r.get('confirm11',{})).get('answer'),
             v10=result10,v10_reason=why10,v10_trigger=plan10[0] if plan10 else None,
             v10_rows=r.get("rows10",{}).get("answer"),v10_check=r.get("confirm10",{}).get("answer"),
             v9=result9,v9_reason=why9,v9_trigger=plan9[0] if plan9 else None,v9_rows=r.get("rows9",{}).get("answer"),v9_check=r.get("confirm9",{}).get("answer"),v8=result8,v8_reason=why8,v8_trigger=plan8[0] if plan8 else None,v8_rows=r.get("rows8",{}).get("answer"),v8_check=r.get("confirm8",{}).get("answer"),reference=ref,vanilla=amount(v['answer'],ds),v1=plan['old'],v2=pre,unguarded=previous,v3=v3,v4=y,v5=result5,v5_reason=why5,v5_trigger=' | '.join(r['v5_flags']),
             v6=result6,v6_reason=why6,v6_trigger=trigger6,v6_candidate=proposal6[0] if proposal6 else None,
             v6_confirm=r.get('confirm6',{}).get('answer'),
             v7=result7,v7_reason=why7,v7_trigger=plan7[0] if plan7 else None,
             v7_candidate=plan7[1] if plan7 else None,v7_read=r.get('confirm7',{}).get('answer'),
             contrast_read=r.get('enhanced',{}).get('answer'),
             v3_reason=why3,role_trigger=' | '.join(flags),role_rows=r.get('roles',{}).get('answer'),confirmation=r.get('confirm',{}).get('answer'),
             reason=reason,selection=plan['old_reason'],v2_reason=why,risk=' | '.join(plan['risk']),crop_trigger=' | '.join(tags),
             vanilla_raw=v['answer'],vanilla_min=verify.replay.confidence(v),structured=verify.obj(s).get('final_payable'),
             structured_label=verify.obj(s).get('final_payable_label'),audit=verify.obj(r.get('audit',{})).get('payable'),
             branch=r.get('branch',{}).get('answer'),sha256=d['sha256'])
    for k in ('vanilla','v1','v2','unguarded','v3','v4','v5','v6','v7','v8','v9','v10','v11'):row[k+'_status']=status(row[k],ref)
    row['transition']=row['vanilla_status']+' -> '+row['v11_status']
    row['transition_v10']=row['v10_status']+' -> '+row['v11_status']
    for k,call in calls.items():
        point=plan['branch'] if k=='branch' else None
        check_call(call,point)
        if k in views.PROMPTS:row[k+'_raw']=call['answer']
        for j,t in enumerate(call['tokens']):
            valid=math.isfinite(t['p'])
            ts.append(dict(**ident,call=k,position=j+1,forced=bool(point and j==point['position']),
                 token_id=t['id'],text=t['text'],probability=t['p'] if valid else None,
                 probability_status='valid' if valid else 'nonfinite',special=t['special'],
                 **{f'top{rank}_{field}':val if field!='p' or valid else None for rank,a in enumerate(t['top5'],1) for field,val in a.items()}))
    extras=[k for k in calls if k=='enhanced' or (k in ('roles','confirm') and not flags)]
    row.update(v4_calls=len(calls)-len(extras)-int('rounding_read' in calls)-int('confirm6' in calls)-int('confirm7' in calls)-int('rows8' in calls)-int('confirm8' in calls)-int('rows9' in calls)-int('confirm9' in calls)-int('rows10' in calls)-int('confirm10' in calls)-len(extra),v5_extra_calls=len(extras),v5_extra_seconds=sum(calls[k]['seconds'] for k in extras))
    added=[calls[k] for k in ('rounding_read','confirm6') if k in calls]
    row.update(v6_extra_calls=len(added),v6_extra_seconds=sum(c['seconds'] for c in added))
    row.update(v7_extra_calls=int(bool(plan7)),v7_extra_seconds=r.get('confirm7',{}).get('seconds',0))
    row.update(v8_extra_calls=2*int(bool(plan8)),v8_extra_seconds=sum(r.get(k,{}).get('seconds',0) for k in ('rows8','confirm8')))
    row.update(v9_extra_calls=2*int(bool(plan9)),v9_extra_seconds=sum(r.get(k,{}).get('seconds',0) for k in ('rows9','confirm9')))
    row.update(v10_extra_calls=2*int(bool(plan10)),v10_extra_seconds=sum(r.get(k,{}).get('seconds',0) for k in ('rows10','confirm10')))
    assert row['v4_calls']+sum(row['v%d_extra_calls'%i] for i in range(5,12))==len(calls)
    row.update(calls=len(calls),tokens=sum(len(c['tokens']) for c in calls.values()),vanilla_seconds=v['seconds'],
               seconds=round(sum(c['seconds'] for c in calls.values()),3))
    return row
def metrics(group,rows,base='vanilla',final='v11'):
    c=Counter((x[base+'_status'],x[final+'_status']) for x in rows)
    out=dict(group=group,baseline=base,method=final,n=len(rows),fixed=c['wrong','correct'],broken=c['correct','wrong'],
             good_reviewed=c['correct','review'],good_abstained=c['correct','abstain'],wrong_reviewed=c['wrong','review'],
             wrong_abstained=c['wrong','abstain'],recovered=c['abstain','correct'],new_wrong=c['abstain','wrong'],
             crops=sum(bool(x['crop_trigger']) for x in rows))
    for prefix,k in [('before',base),('after',final)]:
        counts=Counter(x[k+'_status'] for x in rows)
        n=counts['correct']+counts['wrong']
        for state in ['correct','wrong','review','abstain']:out[prefix+'_'+state]=counts[state]
        out[prefix+'_accuracy']=round(counts['correct']/n,6) if n else None
        out[prefix+'_coverage']=round(n/len(rows),6)
    for s in ['correct','wrong','abstain','review']:
        for t in ['correct','wrong','abstain','review']:out[s+'_to_'+t]=c[s,t]
    assert sum(c.values())==len(rows)
    return out
