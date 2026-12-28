"""Exploratory amendment after the 29 controls. No labels, IDs or document origins used."""
import policy
def decide(inputs,record,guard=True,release=True):
    out=policy.decide(inputs,record)
    a=out['old']
    amount=lambda k:policy.amount(record[k]['answer'],inputs['dataset'])
    pay,change=amount('payment'),amount('change')
    i,j,k=[record['anchors'][x] for x in ('bill','payment','change')]
    net=None
    if i and j and k and i<j<k and pay is not None and change is not None and pay>change>0:
        net=pay-change
    y,why=out['final'],out['reason']
    if guard and why=='strong crop token' and not (net==y==out['bill']):
        y,why=a,'retain original on unsupported broad override'
    if release and y=='review' and net==a:
        if why=='both fresh scores below cutoff' and out['full']==out['broad']==a and out['bill'] in (a,None):
            y,why=a,'net paid confirms both weak reads'
        elif why=='stronger narrow token without structured support' and out['bill']==a and out['full']==out['broad']==change:
            y,why=a,'net paid confirms bill and fresh reads selected change'
    return dict(out,net=net,candidate=y,candidate_reason=why)
