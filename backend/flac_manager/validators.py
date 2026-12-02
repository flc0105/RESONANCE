"""mora metadata profile, shared by single-file and batch validation."""
from collections import Counter
from .reader import comments, streaminfo

MARKER='45b1d925-1448-5784-b4da-b89901050a13'
LAST=('50dbf5a2-f864-5c17-be00-c36dfd3df7b4','ff8ca75f-2d68-52eb-85d6-1580486025a4')
BASES=(8244,8258,8288,8302)
PREFIX=tuple('ARTIST TITLE ALBUM ALBUMARTIST GENRE GENRENUMBER DATE COMPOSER DISCNUMBER TRACKNUMBER COPYRIGHT ORGANIZATION COMMENT PERFORMER MOOD'.split())
TRACK='be242671-3d48-5ac8-b762-7d2db4f584b8'
ISRC='93a74bea-ce97-5571-a56a-c5084dba9873'
PRODUCT='8e90f26b-372a-5c8c-bb05-1ec0f36ee60c'
OTHER='07f42305-3c75-529c-ba48-09435e88980d'
ORDER_A=PREFIX+(MARKER,TRACK,LAST[1],ISRC,PRODUCT,OTHER,LAST[0])
ORDER_B=PREFIX+(TRACK,ISRC,PRODUCT,OTHER,LAST[0],MARKER,LAST[1])
LAYOUT=(0,4,6,1)


def padding_lengths(samples,rate):
    if samples<=0 or rate<=0: return [40]
    increment=18*((samples-1)//(rate*10))
    return [40,*(base+increment for base in BASES)]


def validate_mora(blocks):
    comment_blocks=[comments(b.data)[1] for b in blocks if b.code==4]
    rows=[row for block in comment_blocks for row in block]
    values=[v for k,v in rows if k.lower()==MARKER]
    if not values or values[0]!='10006001': return {'applicable':False}
    keys=tuple(k for k,v in rows); codes=tuple(b.code for b in blocks)
    pads=[b for b in blocks if b.code==1]; streams=[b for b in blocks if b.code==0]
    expected=None; actual=None; padding_passed=None
    if len(pads)==1 and len(streams)==1 and len(streams[0].data)==34:
        info=streaminfo(streams[0]); expected=padding_lengths(info['total_samples'],info['sample_rate'])
        actual=pads[0].length
        padding_passed=actual in expected if info['total_samples']>0 and info['sample_rate']>0 or actual==40 else None
    template='A' if keys==ORDER_A else 'B' if keys==ORDER_B else None
    tag_passed=template is not None if len(comment_blocks)==1 else None
    # Exact sequence is the single tag predicate. Differences are diagnostic only.
    missing=list((Counter(ORDER_A)-Counter(keys)).elements()); extra=list((Counter(keys)-Counter(ORDER_A)).elements())
    checks=[dict(name='Tag structure',passed=tag_passed,actual=list(keys),expected=[list(ORDER_A),list(ORDER_B)],missing=missing,extra=extra,template=template),
            dict(name='Padding length',passed=padding_passed,actual=actual,expected=expected),
            dict(name='Metadata block order',passed=codes==LAYOUT,actual=list(codes),expected=list(LAYOUT))]
    passed=False if any(c['passed'] is False for c in checks) else None if any(c['passed'] is None for c in checks) else True
    return {'applicable':True,'passed':passed,'checks':checks}


def mora(s):
    return validate_mora(s.blocks)
