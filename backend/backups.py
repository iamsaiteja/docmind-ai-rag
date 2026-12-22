"""Consistent logical snapshots of a single DocMind instance. Restore offline only."""
import asyncio
import json
import logging
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path

from accounts import database

COLLECTION = 'account_documents_v1'


def snapshot(folder, get_collection, index_lock):
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / f'docmind-{time.time_ns()}.zip'
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        workspace = Path(tmp)
        archive = workspace / 'snapshot.zip'
        with index_lock, zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as output:
            collection = get_collection()
            copy = sqlite3.connect(workspace / 'accounts.db')
            try:
                with database() as db:
                    db.backup(copy)
                copy.execute('DELETE FROM sessions')
                copy.execute('DELETE FROM resets')
                copy.commit()
                copy.execute('VACUUM')
            finally:
                copy.close()
            output.write(workspace / 'accounts.db', 'accounts.db')
            count = collection.count()
            output.writestr('count', str(count))
            for i in range(0, count, 128):
                batch = collection.get(limit=128, offset=i, include=['documents', 'metadatas', 'embeddings'])
                rows = {k: batch[k] for k in ('ids', 'documents', 'metadatas')}
                rows['embeddings'] = [list(map(float, v)) for v in batch['embeddings']]
                output.writestr(f'{i}.json', json.dumps(rows))
        archive.chmod(0o600)
        archive.replace(target)
    for old in sorted(folder.glob('docmind-[0-9]*.zip'))[:-7]:
        if old.stem.removeprefix('docmind-').isdigit():
            old.unlink()
    return target


def restore(archive, target):
    import chromadb
    target = Path(target)
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    with zipfile.ZipFile(archive) as src:
        with src.open('accounts.db') as raw, (target / 'docmind.sqlite3').open('xb') as f:
            shutil.copyfileobj(raw, f)
        db = sqlite3.connect(target / 'docmind.sqlite3')
        try:
            if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Invalid account database')
        finally:
            db.close()
        coll = chromadb.PersistentClient(path=str(target / 'chroma')).get_or_create_collection(COLLECTION)
        count = int(src.read('count'))
        for i in range(0, count, 128):
            coll.add(**json.loads(src.read(f'{i}.json')))
        if coll.count() != count:
            raise ValueError('Incomplete Chroma restore')


def lifespan_for(get_collection, lock):
    @asynccontextmanager
    async def lifespan(app):
        directory = os.getenv('DOCMIND_BACKUP_DIR')
        stop = asyncio.Event()

        async def schedule():
            while not stop.is_set():
                delay = 3600
                try:
                    last = max((p.stat().st_mtime for p in Path(directory).glob('docmind-[0-9]*.zip')), default=0)
                    if time.time() - last >= 86400:
                        await asyncio.to_thread(snapshot, directory, get_collection, lock)
                except Exception:
                    logging.getLogger(__name__).exception('Daily backup failed')
                try:
                    await asyncio.wait_for(stop.wait(), timeout=delay)
                except TimeoutError:
                    pass
        task = asyncio.create_task(schedule()) if directory else None
        try:
            yield
        finally:
            stop.set()
            if task:
                await task
    return lifespan


if __name__ == '__main__':
    import argparse
    cli = argparse.ArgumentParser(description='Restore a trusted backup into a NEW directory')
    cli.add_argument('archive')
    cli.add_argument('target')
    args = cli.parse_args()
    restore(args.archive, args.target)
