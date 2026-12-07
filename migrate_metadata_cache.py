#!/usr/bin/env python3
"""Offline, one-time v0.1.158 -> v0.1.159 migration. Stop RESONANCE first."""
import argparse
from datetime import datetime, timezone
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3

from backend.library_schema import METADATA_SCHEMA
from backend.metadata_cache import MetadataCache, read_raw
from backend.extensions.organizer.apple import AppleMetadata
from backend.extensions.organizer.mora import parse_metadata
from backend.extensions.qobuz.catalog_cache import CatalogCache
from backend.extensions.qobuz.client import album_id

LIMIT = 16 * 1024 * 1024


def entries(root):
    for path in sorted(root.rglob('*')):
        if not path.is_file():
            continue
        parts = path.relative_to(root).parts
        ref = path.stem
        context = {}
        stamp = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        if (len(parts) == 3 and parts[:2] == ('apple','jp') or len(parts) == 4 and parts[:3] == ('apple','jp','en-US')) and re.fullmatch(r'[0-9]+\.json',path.name):
            raw = read_raw(path,LIMIT); data = json.loads(raw)
            locale = 'ja' if len(parts) == 3 else 'en-US'
            if locale == 'ja':
                AppleMetadata.summarize(ref,data,raw.decode('utf-8'))
            else:
                albums=data['data']
                if len(albums)!=1 or str(albums[0]['id'])!=ref or albums[0]['type']!='albums':
                    raise ValueError(f'无效 Apple 英文缓存：{path}')
            key=('apple',ref,'jp',locale)
        elif len(parts)==2 and parts[0]=='mora' and re.fullmatch(r'[0-9a-f]{32}\.jsonp',path.name):
            raw=read_raw(path,LIMIT); parse_metadata(raw.decode('utf-8'))
            key=('mora',ref,'','')
        elif len(parts)==3 and parts[0]=='qobuz' and (parts[1]=='history' or re.fullmatch(r'[0-9a-f]{64}',parts[1])) and path.suffix=='.json':
            if path.name.endswith('.meta.json'):
                if not path.with_name(path.name.removesuffix('.meta.json')+'.json').is_file():
                    raise ValueError(f'缺失 Qobuz 原始响应：{path}')
                continue
            ref=album_id(ref)
            _,raw,context=CatalogCache.read(path,ref)
            stamp=context['retrieved_at_utc']; datetime.fromisoformat(stamp)
            key=('qobuz',ref,parts[1],'')
        else:
            # Unexpected files remain in the archived directory. Never silently delete them.
            print(f'未导入非标准缓存文件（保留在备份中）：{path}')
            continue
        yield key,raw,context,stamp


def migrate(data_dir):
    data=Path(data_dir).expanduser().resolve(); db=data/'library.sqlite3'; old=data/'metadata_cache'
    if not db.is_file():
        raise FileNotFoundError(f'找不到现有数据库：{db}')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup=data/f'library.pre-v159.{stamp}.sqlite3'
    archive=data/f'metadata_cache.pre-v159.{stamp}'
    imported=retained=0
    c=sqlite3.connect(db.as_uri()+'?mode=rw',uri=True,timeout=30)
    try:
        with closing(sqlite3.connect(backup)) as dst:
            c.backup(dst)
        print(f'数据库备份：{backup}')
        c.executescript('BEGIN IMMEDIATE;\n'+METADATA_SCHEMA)
        try:
            for key,raw,context,when in entries(old):
                existing=c.execute('SELECT raw,context FROM metadata_cache WHERE provider=? AND product_ref=? AND scope=? AND locale=?',key).fetchone()
                if existing is not None:
                    retained+=1
                    continue
                MetadataCache.put(c,*key,raw,context,when,replace=False)
                stored=c.execute('SELECT raw,context FROM metadata_cache WHERE provider=? AND product_ref=? AND scope=? AND locale=?',key).fetchone()
                if stored[0]!=raw or json.loads(stored[1])!=context:
                    raise ValueError(f'迁移字节校验失败：{key}')
                imported+=1
            if c.execute('PRAGMA quick_check').fetchone()[0]!='ok':
                raise ValueError('SQLite quick_check 失败')
            c.commit()
        except BaseException:
            c.rollback(); raise
    finally:
        c.close()
    if old.exists():
        old.rename(archive)
        print(f'旧缓存原样归档：{archive}')
    print(f'迁移成功：新增 {imported} 条，保留数据库中已有 {retained} 条。')
    print('旧版没有商品关联记录，已获取过的商品需确认一次；无需重新下载命中的完整响应。')
    return imported,retained


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',default=os.environ.get('DATA_DIR','data'))
    args=parser.parse_args()
    migrate(args.data_dir)
