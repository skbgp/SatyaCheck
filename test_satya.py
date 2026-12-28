"""Check the reported counts and decisions from recorded model responses."""
from collections import Counter
from decimal import Decimal
import gzip,json,unittest
from satya import DATA, verify_sources, output, evaluate

class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        verify_sources()
        cls.rows=[]
        cls.tokens=[]
        cls.docs=json.loads((DATA/'manifest.json').read_text())
        with gzip.open(DATA/'responses.jsonl.gz','rt') as stream:
            for doc,line in zip(cls.docs,stream,strict=True):
                raw=json.loads(line)
                row=evaluate.per_page(doc,raw,None,cls.tokens)
                assert output(raw)['status']=={'correct':'accept','wrong':'accept','review':'review','abstain':'abstain'}[row['v11_status']]
                cls.rows.append(row)

    def test_ledger(self):
        for doc in self.docs:
            if doc['dataset']!='india':continue
            book=doc['ledger']
            self.assertEqual(evaluate.sha((DATA/(doc['id']+'.png')).read_bytes()),doc['sha256'])
            if doc['condition'].startswith('missing'):
                self.assertIsNone(doc['label'])
                self.assertFalse(book['printed'])
            else:
                value=book['sign']*(sum(book['items'])-book['discount']+book['fee']+book['tax']+book['rounding'])
                self.assertEqual(value,100*Decimal(doc['label'].replace(',','')))

    def test_correct_wrong_review_abstain(self):
        for group,expected in [('wildreceipt',[(91,3,0,2),(91,3,2,0),(91,3,2,0)]),('india',[(62,22,0,12),(75,3,3,15),(78,0,3,15)])]:
            for method,counts in zip(('vanilla','v10','v11'),expected):
                results=Counter(r[method+'_status'] for r in self.rows if r['dataset']==group)
                self.assertEqual(tuple(results[k] for k in ('correct','wrong','review','abstain')),counts)

    def test_transitions(self):
        for base,expected in [('vanilla',(18,0,3,1)),('v10',(3,0,0,0))]:
            m=evaluate.metrics('all',self.rows,base,'v11')
            self.assertEqual(tuple(m[k] for k in ('fixed','broken','good_reviewed','new_wrong')),expected)

    def test_tokens(self):
        self.assertEqual(len(self.tokens),24256)
        missing=[t for t in self.tokens if t['probability'] is None]
        self.assertEqual(len(missing),640)
        self.assertEqual({t['id'] for t in missing},{'INK-06-05'})

if __name__=='__main__':unittest.main()
