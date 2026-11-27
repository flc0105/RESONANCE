"""Owner's original mora rules, evaluated without writing anything."""
from .reader import tags,streaminfo
MARKER='45b1d925-1448-5784-b4da-b89901050a13'
LAST=('50dbf5a2-f864-5c17-be00-c36dfd3df7b4','ff8ca75f-2d68-52eb-85d6-1580486025a4')
BASES=(8244,8258,8288,8302)
def mora(s):
    _,rows=tags(s); values=[v for k,v in rows if k.lower()==MARKER]
    if not values or values[0]!='10006001': return {'applicable':False}
    n=len(s.blocks[-1].data); duration=streaminfo(s.blocks[0])['duration']; expected=[40,*[int(b+(duration//10)*18) for b in BASES]]
    codes=[b.code for b in s.blocks[:4]]; first,last=rows[0][0],rows[-1][0]
    checks=[dict(name='Padding length',passed=n in expected,actual=n,expected=expected),dict(name='Tag order',passed=first=='ARTIST' and last in LAST,actual=[first,last],expected=['ARTIST',*LAST]),dict(name='Metadata block order',passed=codes==[0,4,6,1],actual=codes,expected=[0,4,6,1])]
    return {'applicable':True,'passed':all(c['passed'] for c in checks),'checks':checks}
