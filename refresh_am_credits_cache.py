#!/usr/bin/env python3
"""在 Resonance 根目录运行：./.venv/bin/python refresh_am_credits_cache.py
先停止 Resonance 服务。仅刷新 identifiers 关联的 Apple JP 原始缓存。
不改 album_meta / track_meta、sources、identifiers、Provider 配置或音频 Tag。
"""
import json
import logging
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError

from dev import ROOT, load_local_env
from backend.extensions.apple_catalog import AppleTransportError
from backend.extensions.catalog.apple import AppleMetadata, CACHE_SCOPE, LOCALES
from backend.extensions.catalog.apple_credits import album_songs, localized_credits
from backend.extensions.catalog.identifiers import apple_album_id
from backend.extensions.metadata_cache import MetadataCache

# 一次性脚本配置：默认处理所有关联商品。调试时可设为 1。
MAX_PRODUCTS = None
PREVIEW_ONLY = False  # True：只列计划，不请求、不备份、不写数据库
PAUSE_SECONDS = 1.0  # 商品之间的间隔；不并发
MAX_ATTEMPTS = 2  # 每种语言对临时网络/服务端错误最多尝试两次
LOG = logging.getLogger('refresh_am_credits_cache')


def readonly(path):
    return sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=30)


def products(path):
    """以专辑 identifiers 为准，不遍历历史孤立缓存，不重新搜索商品。"""
    result, invalid = {}, []
    with closing(readonly(path)) as c:
        for album_id, raw in c.execute('SELECT album_id, identifiers FROM album_meta ORDER BY album_id'):
            try:
                identifiers = json.loads(raw)
                if 'apple' not in identifiers:
                    continue
                apple = identifiers['apple']
                if not isinstance(apple, dict) or apple.get('storefront') != CACHE_SCOPE:
                    raise ValueError('不是当前 Provider 支持的 JP storefront')
                aid = apple_album_id(apple['id'])
                result.setdefault(aid, []).append(album_id)
            except (ValueError, TypeError, KeyError, AttributeError) as exc:
                invalid.append((album_id, str(exc)))
    return dict(sorted(result.items(), key=lambda item: (len(item[0]), item[0]))), invalid


def backup_database(path, destination):
    # SQLite Backup API 会纳入已提交的 WAL 内容，不能只复制主文件。
    with destination.open('xb'):
        pass
    with closing(readonly(path)) as src, closing(sqlite3.connect(destination)) as dst:
        src.backup(dst)
        if dst.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise RuntimeError(f'备份完整性检查失败：{destination}；尚未刷新缓存')


def retry_delay(exc):
    if isinstance(exc, HTTPError) and exc.code == 429:
        value = exc.headers.get('Retry-After') if exc.headers else None
        if value:
            try:
                return max(2.0, float(value))
            except ValueError:
                try:
                    return max(2.0, parsedate_to_datetime(value).timestamp() - time.time())
                except (ValueError, TypeError, OverflowError):
                    pass
        return 30.0
    return 3.0


def fetch_locale(adapter, aid, locale):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            # 沿用项目的 Token、include[songs]=credits、分页和响应大小限制。
            return adapter.candidate(aid, locale=locale)['raw']
        except (HTTPError, AppleTransportError) as exc:
            temporary = (isinstance(exc, HTTPError) and exc.code in (408, 429, 500, 502, 503, 504)) or (
                isinstance(exc, AppleTransportError) and exc.code in ('timeout', 'network_error'))
            if temporary and (attempt < MAX_ATTEMPTS or isinstance(exc, HTTPError) and exc.code == 429):
                delay = retry_delay(exc)
                LOG.warning('%s %s 请求失败：%s；%g 秒冷却（%s）', aid, locale, exc, delay,
                            '重试' if attempt < MAX_ATTEMPTS else '本商品失败后继续')
                time.sleep(delay)
            if not temporary or attempt == MAX_ATTEMPTS:
                raise
    raise RuntimeError('没有可用的请求尝试次数')


def validate_pair(aid, raws):
    """完整性门槛：双语曲目一致，逐曲 Credits 可由现有 Apple 解析器关联。"""
    data = {locale: json.loads(raws[locale]) for locale in LOCALES}
    songs = {locale: album_songs(aid, data[locale]) for locale in LOCALES}
    all_ids = {}
    for locale in LOCALES:
        album = data[locale]['data'][0]
        rows = album['relationships']['tracks']['data']
        ids = [(r['type'], r['id']) for r in rows]
        if len(set(ids)) != len(ids):
            raise ValueError(f'{locale} 曲目 ID 重复')
        all_ids[locale] = set(ids)
        declared = album['attributes'].get('trackCount')
        if not isinstance(declared, int) or declared != len(rows):
            raise ValueError(f'{locale} 曲目数不完整：声明 {declared}，返回 {len(rows)}')
    ja, en = (songs[locale] for locale in LOCALES)
    if not ja or ja.keys() != en.keys() or all_ids[LOCALES[0]] != all_ids[LOCALES[1]]:
        raise ValueError('日英曲目身份集合不一致或没有歌曲')
    populated = set()
    for tid, song in ja.items():
        try:
            for localized in (song, en[tid]):
                rel = localized.get('relationships', {}).get('credits')
                if not isinstance(rel, dict) or not isinstance(rel.get('data'), list):
                    raise ValueError('未返回完整 credits relationship（不是明确的空名单）')
            if localized_credits(song, en[tid]):
                populated.add(tid)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            title = song.get('attributes', {}).get('name', '')
            raise ValueError(f'歌曲 {tid} {title}：{exc}') from exc
    if not populated:
        raise ValueError('整张专辑没有任何可解析的详细 Credits')
    return ja.keys(), populated


def protect_old_credits(c, aid, new_ids, populated):
    """避免成功响应实际丢失旧曲目或将已有详细 Credits 整体变空。"""
    for locale, raw in c.execute('SELECT locale, raw FROM metadata_cache WHERE provider=? AND product_ref=? AND scope=? AND locale IN (?,?)',
                                 ('apple', aid, CACHE_SCOPE, *LOCALES)):
        try:
            old = album_songs(aid, json.loads(raw))
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            raise ValueError(f'旧 {locale} 缓存无法安全核验：{exc}') from exc
        missing = set(old) - new_ids
        if missing:
            raise ValueError(f'新响应缺少旧 {locale} 歌曲 ID：{", ".join(sorted(missing))}')
        for tid, song in old.items():
            if song.get('relationships', {}).get('credits', {}).get('data') and tid not in populated:
                raise ValueError(f'歌曲 {tid} 的旧 {locale} Credits 非空，但新 Credits 为空')


def refresh_product(adapter, cache, aid):
    raws = {}
    for locale in LOCALES:
        try:
            raws[locale] = fetch_locale(adapter, aid, locale)
        except Exception as exc:
            raise RuntimeError(f'{locale} 获取失败 [{type(exc).__name__}]：{exc}') from exc
    new_ids, populated = validate_pair(aid, raws)
    # 两份都验证成功才打开写事务。任意一条写失败会由 cache.db 回滚两条。
    with cache.db() as c:
        c.execute('BEGIN IMMEDIATE')
        protect_old_credits(c, aid, new_ids, populated)
        for locale in LOCALES:
            cache.put(c, 'apple', aid, CACHE_SCOPE, locale, raws[locale])
    return len(new_ids), len(populated)


def main():
    if Path.cwd().resolve() != ROOT.resolve():
        raise SystemExit('请把脚本放在 Resonance 项目根目录，并在该目录执行。')
    load_local_env()
    path = Path(os.environ.get('DATA_DIR', str(ROOT / 'data'))).expanduser().resolve() / 'library.sqlite3'
    if not path.is_file():
        raise SystemExit(f'数据库不存在：{path}（请检查 .env / DATA_DIR）')
    with closing(readonly(path)) as c:
        if c.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            raise SystemExit('原数据库完整性检查失败，未执行刷新。')
        # 不允许 MetadataCache 因缺表而创建新结构。
        c.execute('SELECT provider, product_ref, scope, locale, raw, context, retrieved_at FROM metadata_cache LIMIT 0')
    plan, invalid = products(path)
    selected = list(plan)[:MAX_PRODUCTS]
    print(f'数据库：{path}\nApple JP 关联商品：{len(plan)}；本次处理：{len(selected)}；无效关联：{len(invalid)}', flush=True)
    for album_id, reason in invalid:
        print(f'[跳过无效关联] {album_id}：{reason}', flush=True)
    if PREVIEW_ONLY:
        for aid in selected:
            print(f'{aid} → {", ".join(plan[aid])}')
        return 0
    if not selected:
        return 1 if invalid else 0
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    backup = path.with_name(f'{path.name}.pre-am-credits-{stamp}.bak')
    log_path = path.with_name(f'am-credits-refresh-{stamp}.log')
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(), logging.FileHandler(log_path, encoding='utf-8')])
    LOG.info('开始备份：%s', backup)
    backup_database(path, backup)
    LOG.info('备份完整性通过；日志：%s', log_path)
    cache, adapter = MetadataCache(path.parent), AppleMetadata()
    succeeded, failed = 0, []
    interrupted = False
    try:
        for i, aid in enumerate(selected, 1):
            LOG.info('[%d/%d] Apple JP %s（关联本地专辑 %d 张）', i, len(selected), aid, len(plan[aid]))
            try:
                total, credited = refresh_product(adapter, cache, aid)
            except Exception as exc:
                reason = f'{type(exc).__name__}: {exc}'
                if exc.__cause__ and not isinstance(exc, RuntimeError):
                    reason += f'；底层：{exc.__cause__}'
                failed.append((aid, reason))
                LOG.error('[失败/旧缓存保留] %s：%s', aid, reason)
            else:
                succeeded += 1
                LOG.info('[成功] %s：ja + en-US 已更新；详细 Credits %d/%d 首（其余为明确空名单）', aid, credited, total)
            if i < len(selected):
                time.sleep(PAUSE_SECONDS)
    except KeyboardInterrupt:
        interrupted = True
        LOG.warning('用户中断；已经提交的商品保留，未完成事务自动回滚。')
    finally:
        LOG.info('汇总：成功 %d，失败 %d，未完成 %d，无效关联 %d', succeeded, len(failed), len(selected)-succeeded-len(failed), len(invalid))
        for aid, reason in failed:
            LOG.info('失败商品 %s：%s', aid, reason)
        for album_id, reason in invalid:
            LOG.info('无效关联 %s：%s', album_id, reason)
        LOG.info('备份：%s；日志：%s', backup, log_path)
    return 130 if interrupted else 1 if failed or invalid else 0


if __name__ == '__main__':
    raise SystemExit(main())
