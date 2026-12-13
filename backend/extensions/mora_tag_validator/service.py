"""Read-only mora profile scan; no audio decoding or image payload reads."""
from ..scan import Scanner
from backend.media.flac.reader import Conflict, read_metadata
from backend.media.flac.reader import track_snapshot
from .validators import validate_mora


def scan_track(library, track):
    row={key:track[key] for key in ('id','title','rel','source')}
    row.update(status='skipped',tags='skipped',padding='skipped',layout='skipped',detail=[])
    if track['codec']!='FLAC': return row
    try:
        blocks=read_metadata(library.settings.path(track), {0,4})
        check=validate_mora(blocks)
        if not check['applicable']: return row
        for key,c in zip(('tags','padding','layout'),check['checks']):
            row[key]='passed' if c['passed'] is True else 'failed' if c['passed'] is False else 'not_applicable' if key=='tags' or c['expected'] is None else 'unknown'
            if key=='tags' and c['passed'] is not None:
                row['detail'].append(f"标签数量：{len(c['actual'])} / {len(c['expected'][0])}")
                if c['template']: row['detail'].append(f"标签模板：{c['template']}")
                else:
                    if c['missing']: row['detail'].append('缺失字段：'+', '.join(c['missing']))
                    if c['extra']: row['detail'].append('额外字段：'+', '.join(c['extra']))
                    if not c['missing'] and not c['extra']: row['detail'].append('字段顺序不匹配 A / B 模板')
                    row['detail'].append('实际标签顺序：'+' → '.join(c['actual']))
            elif key=='padding' and c['expected'] is not None:
                row['detail'].append(f"Padding：{c['actual']} B；允许："+', '.join(map(str,c['expected']))+' B')
            elif key=='layout':
                row['detail'].append('块布局：'+' → '.join(map(str,c['actual']))+'；预期：'+' → '.join(map(str,c['expected'])))
        if row['padding']=='unknown': row['detail'].append('STREAMINFO 缺少有效采样率或总采样数，无法确定动态 Padding 长度')
        row['status']='passed' if check['passed'] is True else 'failed' if check['passed'] is False else 'warning'
    except (OSError,ValueError,KeyError) as exc:
        row.update(status='warning',tags='unknown',padding='unknown',layout='unknown',detail=[str(exc)])
    return row


class MoraScanner(Scanner):
    def __init__(self, library):
        super().__init__(library)
        self.actions['structure.validate'] = self.validate_action

    def validate_action(self, params):
        track_id, token = params.get('trackId'), params.get('token')
        if not isinstance(track_id, str) or not track_id or not isinstance(token, str) or not token:
            raise ValueError('Select a FLAC snapshot')
        _, snapshot = track_snapshot(self.library, track_id)
        if snapshot.token != token:
            raise Conflict('File changed; reload')
        return validate_mora(snapshot.blocks)

    def scan_tracks(self, scan, tracks):
        for track in tracks:
            if scan.cancelled(): break
            scan.add(scan_track(self.library,track))


create = MoraScanner
