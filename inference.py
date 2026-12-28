"""Patram inference helpers from the frozen Kaggle run. Model files never go in published outputs."""
import os, sys, json, hashlib, time, subprocess, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

def verify(file,meta):
    n=file.stat().st_size
    if n!=meta['size']:
        raise ValueError(f'Wrong size: {file.name}')
    sha=meta['sha256']
    digest=hashlib.sha256() if sha else hashlib.sha1(f'blob {n}\0'.encode())
    with file.open('rb') as stream:
        for block in iter(lambda:stream.read(4<<20),b''):
            digest.update(block)
    if digest.hexdigest()!=(sha or meta['git']):
        raise ValueError(f'File mismatch: {file.name}')

def fetch(root,lock):
    import requests
    root.mkdir()
    def one(name):
        dst=root/name
        url=f"https://huggingface.co/{lock['source']}/resolve/{lock['commit']}/{name}"
        for attempt in range(4):
            try:
                with requests.get(url,stream=True,timeout=(20,100)) as res:
                    res.raise_for_status()
                    with dst.open('wb') as stream:
                        for block in res.iter_content(2<<20):
                            stream.write(block)
                break
            except requests.RequestException as exc:
                print('Retry',name,type(exc).__name__,flush=True)
                if attempt==3: raise RuntimeError('Cannot fetch '+name) from None
                time.sleep(2**attempt)
        verify(dst,lock['files'][name])
        if dst.suffix=='.safetensors': print('Verified',name,flush=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one,sorted(lock['files'],key=lambda f:-lock['files'][f]['size'])))

def load(root,torch):
    from transformers import AutoModelForImageTextToText,AutoProcessor
    kwargs=dict(trust_remote_code=True,local_files_only=True)
    processor=AutoProcessor.from_pretrained(str(root),**kwargs)
    n=json.loads((root/'config.json').read_text())['text_config']['num_hidden_layers']
    prefix='model.language_model.'
    placement={'model.vision_tower':0,'model.adapter':0,prefix+'embed_tokens':0,
               prefix+'rotary_embs':0,prefix+'norm':1,'lm_head':1}
    placement.update({prefix+f'layers.{i}':int(i>=n//2) for i in range(n)})
    model=AutoModelForImageTextToText.from_pretrained(str(root),dtype=torch.float16,
        device_map=placement,attn_implementation='sdpa',**kwargs).eval()
    @torch.inference_mode()
    def read(image,prompt,limit,point=None):
        content=[{'type':'image'},{'type':'text','text':prompt}]
        text=processor.tokenizer.apply_chat_template([dict(role='user',content=content)],
                tokenize=False,add_generation_prompt=True)
        batch=processor(text=text,images=[image.convert('RGB')],return_tensors='pt').to('cuda:0')
        processors=[]
        if point:
            offset=batch.input_ids.shape[1]+point['position']
            def force_once(input_ids,scores):
                if input_ids.shape[1]!=offset:
                    return scores
                forced=torch.full_like(scores,float('-inf'))
                forced[:,point['token_id']]=0
                return forced
            processors.append(force_once)
        out=model.generate(**batch,max_new_tokens=limit,do_sample=False,return_dict_in_generate=True,
                           output_logits=True,logits_processor=processors)
        ids=out.sequences[:,batch.input_ids.shape[1]:]
        answer=processor.post_process_image_text_to_text(ids)[0].strip()
        logits=torch.stack([t[0].float() for t in out.logits])
        probs=logits.softmax(dim=-1)
        vals,indices=probs.topk(5,dim=-1)
        chosen=ids[0].tolist()
        chosen_probs=probs.gather(1,ids[0].to(probs.device)[:,None]).flatten().tolist()
        tokens=[]
        tok=processor.tokenizer
        for idx,p,alternatives,scores in zip(chosen,chosen_probs,indices.tolist(),vals.tolist(),strict=True):
            tokens.append(dict(id=idx,text=tok.decode([idx]),p=p,special=idx in tok.all_special_ids,
                top5=[dict(id=j,text=tok.decode([j]),p=q) for j,q in zip(alternatives,scores)]))
        return answer,tokens
    return read


def predict(data,ds,reader,i=0):
    """Run the original per-image loop on supplied bytes. No references enter this function."""
    import io,torch,verify,views,gate,candidate,roles,v5,v6,v7,v8,v9,v10,v11
    from PIL import Image
    src=Path(__file__).resolve().parent
    prompts=[json.loads((src/k).read_text())['prompt'] for k in ['vanilla-run.json','run.json']]
    expected=hashlib.sha256(data).hexdigest()
    im=Image.open(io.BytesIO(data)).convert('RGB')
    row=dict(index=i,sha256=expected)
    for key,prompt,limit in zip(['v','s'],prompts,[32,256]):
        tick=time.monotonic()
        answer,tokens=reader(im,prompt,limit)
        row[key]=dict(answer=answer,tokens=tokens,seconds=round(time.monotonic()-tick,3))
    row['v']['dataset']=ds
    v,s=row['v'],row['s']
    plan=verify.plan(v,s)
    if plan['risk']:
        tick=time.monotonic()
        answer,tokens=reader(im,verify.AUDIT_PROMPT,320)
        row['audit']=dict(answer=answer,tokens=tokens,seconds=round(time.monotonic()-tick,3))
    if plan['branch']:
        tick=time.monotonic()
        answer,tokens=reader(im,prompts[0],32,plan['branch'])
        row['branch']=dict(answer=answer,tokens=tokens,seconds=round(time.monotonic()-tick,3))
    row['decision']=verify.finish(v,s,row.get('audit'),row.get('branch'))

    tags,inp=gate.screen(v,s,row['decision'][0])
    row['tags']=tags
    if tags:
        crop=dict(size=im.size)
        for key,prompt in views.PROMPTS.items():
            box=None
            if key=='locate':image=views.ruler(im)
            elif key=='full':image=im
            else:
                box=views.bounds(im,crop['anchors'],key)
                image=views.crop(im,box)
            tick=time.monotonic()
            answer,tokens=reader(image,prompt,80 if key=='locate' else 32)
            crop[key]=dict(answer=answer,tokens=tokens,box=box,size=image.size,
                 seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
            if key=='locate':crop['anchors']=views.anchors(answer)
        row['crop']=crop
        z3=candidate.decide(inp,crop)
        row['final']=[z3['candidate'],z3['candidate_reason']]
    else:row['final']=row['decision']

    row['v3']=row.pop('final')
    flags=roles.screen(row,row['v3'][0])
    row['flags']=flags
    if flags or v5.screen(row,row["v3"][0]):
        for key,prompt,limit in [('roles',roles.PROMPT,320),('confirm',roles.READ,32)]:
            box=None if key=='roles' else roles.bounds(im,row['roles'],ds)
            image=views.ruler(im) if box is None else views.crop(im,box)
            tick=time.monotonic()
            answer,tokens=reader(image,prompt,limit)
            row[key]=dict(answer=answer,tokens=tokens,box=box,size=image.size,
                seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
    row['final']=roles.decide(row,*row['v3'],flags)

    y4=row['final'][0]
    row['v5_flags']=v5.screen(row,y4)
    if y4=='review':
        tick=time.monotonic()
        image=v5.contrast(im)
        answer,tokens=reader(image,v5.READ,32)
        row['enhanced']=dict(answer=answer,tokens=tokens,size=image.size,
            seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
    row['v5']=v5.safe_decide(row,y4)
    y5=row['v5'][0]
    reason6=v6.plan(row,y5)
    row['v6_trigger']=reason6
    if reason6 and y5!='review':
        tick=time.monotonic()
        image,box=v6.rounding_image(im)
        answer,tokens=reader(image,v6.ROUND_READ,310)
        row['rounding_read']=dict(answer=answer,tokens=tokens,box=box,size=image.size,
            seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
    proposal6=v6.propose(row,y5,row.get('rounding_read')) if reason6 else None
    row['v6_proposal']=proposal6
    if proposal6:
        tick=time.monotonic()
        image,box=im,None
        answer,tokens=reader(image,v6.CONFIRM_READ[proposal6[1]],32)
        row['confirm6']=dict(answer=answer,tokens=tokens,box=box,size=image.size,
            seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
    row['v6']=v6.finish(row,y5,proposal6,row.get('confirm6'))
    y6=row['v6'][0]
    plan7=v7.plan(row,y6)
    row['v7_plan']=plan7
    if plan7:
        tick=time.monotonic()
        image=v7.image_for(im,plan7[0])
        answer,tokens=reader(image,v7.PROMPTS[plan7[0]],260)
        row['confirm7']=dict(answer=answer,tokens=tokens,size=image.size,
            seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
    row['v7']=v7.decide(row,y6,plan7,row.get('confirm7'))
    y7=row['v7'][0]
    plan8=v8.plan(row,y7)
    row['v8_plan']=plan8
    if plan8:
        tick=time.monotonic()
        kind=plan8[0]
        image=v8.image_for(im,kind)
        answer,tokens=reader(image,v8.PROMPTS[kind],320)
        row['rows8']=dict(answer=answer,tokens=tokens,size=image.size,
            seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
        tick=time.monotonic()
        answer,tokens=reader(im,v8.READ[kind],32)
        row['confirm8']=dict(answer=answer,tokens=tokens,size=im.size,
            seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(im.tobytes()).hexdigest())
    row['v8']=v8.decide(row,y7,plan8,row.get('rows8'),row.get('confirm8'))
    y8=row['v8'][0]
    plan9=v9.plan(row,y8)
    row['v9_plan']=plan9
    if plan9:
        kind=plan9[0]
        for key,alternate,prompt in [('rows9',False,v9.PROMPTS[kind]),('confirm9',True,v9.READ[kind])]:
            tick=time.monotonic()
            image=v9.image_for(im,alternate)
            limit=320 if not alternate or kind=='repeated tender' else 32
            answer,tokens=reader(image,prompt,limit)
            row[key]=dict(answer=answer,tokens=tokens,size=image.size,
                seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
    row['v9']=v9.decide(row,y8,plan9,row.get('rows9'),row.get('confirm9'))
    y9=row['v9'][0]
    plan10=v10.plan(row,y9)
    row['v10_plan']=plan10
    if plan10:
        kind=plan10[0]
        for key,alternate,prompt in [('rows10',False,v10.PROMPTS[kind]),('confirm10',True,v10.READ[kind])]:
            tick=time.monotonic()
            image=v10.image_for(im,alternate)
            answer,tokens=reader(image,prompt,32 if alternate else 320)
            row[key]=dict(answer=answer,tokens=tokens,size=image.size,
                seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
    row['v10']=v10.decide(row,y9,plan10,row.get('rows10'),row.get('confirm10'))
    y10=row['v10'][0]
    plan11=v11.plan(row,y10)
    row['v11_plan']=plan11
    row['failed_before_v11']=v11.failures(row)
    for key,view,alt,prompt in v11.extra_specs(row,plan11):
        tick=time.monotonic()
        image=v11.image_for(im,view,alt)
        flag=torch.backends.cuda.matmul.allow_fp16_reduced_precision_reduction
        try:
            if view==v11.RETRY:
                torch.backends.cuda.matmul.allow_fp16_reduced_precision_reduction=False
            answer,tokens=reader(image,prompt,32 if alt else 320)
        finally:
            torch.backends.cuda.matmul.allow_fp16_reduced_precision_reduction=flag
        row[key]=dict(answer=answer,tokens=tokens,size=image.size,view=view,
            seconds=round(time.monotonic()-tick,3),pixels=hashlib.sha256(image.tobytes()).hexdigest())
    row['v11']=v11.finish(row,y10,plan11)







    return json.loads(json.dumps(row,default=str))
