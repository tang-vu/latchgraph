"""One durable local SQLite file per evaluation round. No chain writes."""
from contextlib import closing, contextmanager
import json
import sqlite3
from math import isfinite
from secrets import token_hex
from latchgraph import snapshot, integer, quantize


class RoundBook:
    def __init__(self, path, *, task=None):
        if task is not None and (not isinstance(task, str) or not task.strip() or len(task)>256):
            raise ValueError("task must identify one scoring version and input")
        self.task=task
        self.path = path
        with self.tx() as db:
            db.execute("CREATE TABLE IF NOT EXISTS meta(single INTEGER PRIMARY KEY CHECK(single=1), network TEXT, subnet INTEGER, genesis INTEGER, height INTEGER, state TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS jobs(uid INTEGER PRIMARY KEY, hotkey TEXT, birth INTEGER, ticket TEXT UNIQUE, score REAL, attempts INTEGER DEFAULT 0)")

            # Legacy files have no task provenance. They may only open in legacy mode.
            db.execute("CREATE TABLE IF NOT EXISTS binding(id INTEGER PRIMARY KEY CHECK(id=1), task TEXT)")
            if not db.execute("SELECT 1 FROM binding").fetchone():
                legacy=db.execute("SELECT 1 FROM meta").fetchone()
                db.execute("INSERT INTO binding VALUES(1,?)", (None if legacy else task,))
            self._bound(db)
            if 'deadline' not in [r[1] for r in db.execute("PRAGMA table_info(jobs)")]:
                db.execute("ALTER TABLE jobs ADD COLUMN deadline INTEGER")

    def _bound(self, db):
        row=db.execute("SELECT task FROM binding WHERE id=1").fetchone()
        if row is None or row[0]!=self.task:
            raise ValueError("task changed or unbound database: use a fresh file")

    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            with db:
                yield db

    def sync(self, network, subnet, genesis, height, rows):
        """Supply a trusted, complete, canonical metagraph before dispatch or release."""
        integer(height)
        integer(subnet, 65535)
        integer(genesis, height)
        if not isinstance(network, str) or not network.strip():
            raise ValueError("network required")
        table = snapshot(rows, height)
        if min(r[1] for r in table.values()) < genesis:
            raise ValueError("registration before network creation")
        with self.tx() as db:
            self._bound(db)
            prev = db.execute("SELECT * FROM meta").fetchone()
            canonical = json.dumps(sorted(table.items()), separators=(',', ':'))
            if prev:
                if tuple(prev)[1:4] != (network, subnet, genesis):
                    raise ValueError("different network or subnet registration")
                if height < prev['height'] or (height == prev['height'] and canonical != prev['state']):
                    raise ValueError("rollback or conflicting block")
            db.execute("REPLACE INTO meta VALUES(1,?,?,?,?,?)", (network, subnet, genesis, height, canonical))
            db.execute("UPDATE jobs SET ticket=NULL,deadline=NULL WHERE deadline<=?", (height,))
            for row in db.execute("SELECT * FROM jobs").fetchall():
                if table.get(row['uid']) != (row['hotkey'],row['birth']):
                    db.execute("DELETE FROM jobs WHERE uid=?", (row['uid'],))
            db.executemany("INSERT OR IGNORE INTO jobs(uid, hotkey, birth) VALUES(?,?,?)",
                           [(uid,*pair) for uid,pair in table.items()])
            return self._status(db)

    def lease(self, limit=1, *, ttl_blocks=None):
        """A deadline is exclusive, measured only on trusted sync checkpoints."""
        if not integer(limit, 65536):
            raise ValueError("positive worker capacity required")
        with self.tx() as db:
            self._bound(db)
            deadline=None
            if ttl_blocks is not None:
                meta=db.execute("SELECT height FROM meta").fetchone()
                if not meta or not integer(ttl_blocks):
                    raise ValueError("positive lease lifetime and initial sync required")
                deadline=integer(meta[0]+ttl_blocks)
            rows = db.execute("SELECT uid, hotkey, birth FROM jobs WHERE score IS NULL AND ticket IS NULL ORDER BY uid LIMIT ?", (limit,)).fetchall()
            tasks = []
            for row in rows:
                token = token_hex(16)
                db.execute("UPDATE jobs SET ticket=?, deadline=?, attempts=attempts+1 WHERE uid=?", (token,deadline,row['uid']))
                tasks.append(dict(row, ticket=token))
            return tasks

    def abandon(self, ticket):
        """Explicit retry after worker timeout. Old responses cannot complete a new lease."""
        with self.tx() as db:
            self._bound(db)
            return bool(db.execute("UPDATE jobs SET ticket=NULL,deadline=NULL WHERE ticket=?", (ticket,)).rowcount)

    def restart_workers(self):
        """After all workers stop, fence outstanding tickets before restarting."""
        with self.tx() as db:
            self._bound(db)
            return db.execute("UPDATE jobs SET ticket=NULL,deadline=NULL WHERE ticket IS NOT NULL").rowcount

    def finish(self, ticket, score):
        return self.finish_many([(ticket,score)])[0]

    def finish_many(self, results):
        """Commit one bounded batch. Invalid values abort it. Retired tickets return False."""
        checked=[]
        for ticket,score in results:
            if len(checked)>=65536:
                raise ValueError("too many results")
            if not isinstance(ticket,str) or not ticket or len(ticket)>128:
                raise ValueError("invalid ticket")
            if type(score) not in (float,int) or not 0<=score<=1.7976931348623157e308 or not isfinite(score):
                raise ValueError("invalid reward")
            checked.append((float(score), ticket))
        if not checked:
            return []
        with self.tx() as db:
            self._bound(db)
            update="UPDATE jobs SET score=?, ticket=NULL, deadline=NULL WHERE ticket=? AND score IS NULL"
            return [bool(db.execute(update, pair).rowcount) for pair in checked]

    def _status(self, db):
        jobs = db.execute("SELECT * FROM jobs ORDER BY uid").fetchall()
        todo = [r['uid'] for r in jobs if r['score'] is None]
        return dict(total=len(jobs), ready=len(jobs)-len(todo), pending=todo,
                    in_flight=[r['uid'] for r in jobs if r['ticket']])

    def status(self):
        with self.tx() as db:
            self._bound(db)
            return self._status(db)

    def release(self, network, subnet, genesis, height):
        """Return an atomic pre-clip preview only at the caller's exact synced checkpoint."""
        with self.tx() as db:
            self._bound(db)
            meta = db.execute("SELECT network,subnet,genesis,height FROM meta").fetchone()
            if not meta or tuple(meta) != (network,subnet,genesis,height):
                raise ValueError("sync this checkpoint first")
            if self._status(db)['pending']:
                raise ValueError("incomplete evaluation")
            weights = {r['uid']:r['score'] for r in db.execute("SELECT uid,score FROM jobs ORDER BY uid")}
            if not any(weights.values()):
                raise ValueError("all-zero scores")
            return dict(network=network, netuid=subnet, block=height, scores=weights, preview=quantize(weights))


def checkpoint(book, graph, network):
    """Direct adapter for a bittensor SDK Metagraph on a trusted chain."""
    return book.sync(network, int(graph.netuid), int(graph.network_registered_at),
                     int(graph.block), [[int(n.uid), n.hotkey, int(n.block_at_registration)] for n in graph.neurons])
