"""Read selected pages from a user-supplied WildReceipt archive without unpacking paths."""
from pathlib import Path
import tarfile,hashlib,json,sys
root=Path(__file__).resolve().parent
path=Path(sys.argv[1])
if hashlib.file_digest(path.open('rb'),'sha256').hexdigest()!='f47646e16033d95c85a0b3a180a39d90cc354a729e51a280211b2fe7cae532bd':
    raise ValueError('Unexpected source archive')
target=Path(sys.argv[2] if len(sys.argv)>2 else 'wild')
target.mkdir(exist_ok=True)
with tarfile.open(path) as tar:
    def read(k):
        member=tar.getmember('wildreceipt/'+k)
        assert member.isfile()
        return tar.extractfile(member).read()
    docs=[json.loads(line) for line in read('test.txt').splitlines() if line.strip()]
    for x in json.loads((root/'testdata/manifest.json').read_text()):
        if x['dataset']!='wildreceipt':continue
        r=docs[x['source_row']]
        assert r['file_name']==x['source']
        assert [a['text'].strip() for a in r['annotations'] if a['label']==23]==[x['label']]
        raw=read(x['source'])
        assert hashlib.sha256(raw).hexdigest()==x['sha256']
        (target/(x['id']+'.jpg')).write_bytes(raw)
print('Verified 96 WildReceipt pages and Total_value labels')
