"""One durable local SQLite file per evaluation round. No chain writes."""
from contextlib import closing, contextmanager
import json
import sqlite3
from math import isfinite
from secrets import token_hex
from latchgraph import snapshot, integer, quantize


class RoundBook:
    def __init__(self, path):
        self.path = path
        with self.tx() as db:
            db.execute("CREATE TABLE IF NOT EXISTS meta(single INTEGER PRIMARY KEY CHECK(single=1), network TEXT, subnet INTEGER, genesis INTEGER, height INTEGER, state TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS jobs(uid INTEGER PRIMARY KEY, hotkey TEXT, birth INTEGER, ticket TEXT UNIQUE, score REAL, attempts INTEGER DEFAULT 0)")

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
            prev = db.execute("SELECT * FROM meta").fetchone()
            canonical = json.dumps(sorted(table.items()), separators=(',', ':'))
            if prev:
                if tuple(prev)[1:4] != (network, subnet, genesis):
                    raise ValueError("different network or subnet registration")
                if height < prev['height'] or (height == prev['height'] and canonical != prev['state']):
                    raise ValueError("rollback or conflicting block")
            db.execute("REPLACE INTO meta VALUES(1,?,?,?,?,?)", (network, subnet, genesis, height, canonical))
            for row in db.execute("SELECT * FROM jobs").fetchall():
                if table.get(row['uid']) != (row['hotkey'],row['birth']):
                    db.execute("DELETE FROM jobs WHERE uid=?", (row['uid'],))
            db.executemany("INSERT OR IGNORE INTO jobs(uid, hotkey, birth) VALUES(?,?,?)",
                           [(uid,*pair) for uid,pair in table.items()])
            return self._status(db)

    def lease(self, limit=1):
        if not integer(limit, 65536):
            raise ValueError("positive worker capacity required")
        with self.tx() as db:
            rows = db.execute("SELECT uid, hotkey, birth FROM jobs WHERE score IS NULL AND ticket IS NULL ORDER BY uid LIMIT ?", (limit,)).fetchall()
            tasks = []
            for row in rows:
                token = token_hex(16)
                db.execute("UPDATE jobs SET ticket=?, attempts=attempts+1 WHERE uid=?", (token,row['uid']))
                tasks.append(dict(row, ticket=token))
            return tasks

    def abandon(self, ticket):
        """Explicit retry after worker timeout. Old responses cannot complete a new lease."""
        with self.tx() as db:
            return bool(db.execute("UPDATE jobs SET ticket=NULL WHERE ticket=?", (ticket,)).rowcount)

    def restart_workers(self):
        """After all workers stop, fence outstanding tickets before restarting."""
        with self.tx() as db:
            return db.execute("UPDATE jobs SET ticket=NULL WHERE ticket IS NOT NULL").rowcount

    def finish(self, ticket, score):
        if type(score) not in (float,int) or not isfinite(score) or score < 0:
            raise ValueError("invalid reward")
        with self.tx() as db:
            return bool(db.execute("UPDATE jobs SET score=?, ticket=NULL WHERE ticket=? AND score IS NULL", (score,ticket)).rowcount)

    def _status(self, db):
        jobs = db.execute("SELECT * FROM jobs ORDER BY uid").fetchall()
        todo = [r['uid'] for r in jobs if r['score'] is None]
        return dict(total=len(jobs), ready=len(jobs)-len(todo), pending=todo,
                    in_flight=[r['uid'] for r in jobs if r['ticket']])

    def status(self):
        with self.tx() as db:
            return self._status(db)

    def release(self, network, subnet, genesis, height):
        """Return an atomic pre-clip preview only at the caller's exact synced checkpoint."""
        with self.tx() as db:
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
