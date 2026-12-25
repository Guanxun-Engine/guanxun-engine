"""Account-local, versioned caches. Keys contain digests, never prompts or credentials."""
from __future__ import annotations

import base64
from collections import Counter
from contextlib import closing, contextmanager
from contextvars import ContextVar
import hashlib
import json
import sqlite3
import threading
import time
import zlib

import runtime_paths

VERSION = "research/3"
_current = ContextVar("insight_task", default=None)
_last_model = ContextVar("insight_actual_model", default="")
MAX_ENTRY = 1024 * 1024
MAX_CACHE = 96 * 1024 * 1024


def digest(*items):
    raw = json.dumps(items, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def current():
    return _current.get()


def response_model(model=None):
    if model is not None:
        _last_model.set(str(model))
    return _last_model.get()


def record_usage(model, incoming, outgoing, total):
    ctx = current()
    if ctx:
        with ctx.lock:
            ctx.usage.setdefault(str(model), Counter()).update(
                input_tokens=incoming,output_tokens=outgoing,total_tokens=total,requests=1)


class PreviewReady(Exception):
    def __init__(self, payload):
        self.payload = payload


@contextmanager
def session(owner, *, preview=False):
    ctx = Space(owner, preview)
    token = _current.set(ctx)
    model = _last_model.set("")
    try:
        yield ctx
    finally:
        _last_model.reset(model)
        _current.reset(token)


class Space:
    def __init__(self, owner, preview=False):
        self.namespace = digest("owner",owner) if owner else ""
        self.preview = bool(preview)
        self.lock = threading.RLock()
        self.initialized = False
        self.counters = {}
        self.usage = {}
        self.errors = 0
        self.started = time.monotonic()
        self.path = runtime_paths.data_path("runtime_data", "article_memory.sqlite3")

    def summary(self):
        with self.lock:
            return dict(layers={k:dict(v) for k,v in self.counters.items()},
                        usage={k:dict(v) for k,v in self.usage.items()},
                        cache_errors=self.errors,seconds=round(time.monotonic()-self.started,2))

    def connect(self):
        if not self.initialized:
            self.path.parent.mkdir(exist_ok=True,parents=True)
        db=sqlite3.connect(self.path,timeout=1.8)
        try:
            with self.lock:
                if not self.initialized:
                    db.execute("PRAGMA journal_mode=WAL")
                    db.execute("""CREATE TABLE IF NOT EXISTS memory(
                        namespace TEXT NOT NULL, layer TEXT NOT NULL, code TEXT NOT NULL,
                        created INTEGER NOT NULL, bytes INTEGER NOT NULL, payload BLOB NOT NULL,
                        PRIMARY KEY(namespace,layer,code)) WITHOUT ROWID""")
                    db.execute("CREATE INDEX IF NOT EXISTS memory_age ON memory(created)")
                    self.initialized=True
            return db
        except Exception:
            db.close()
            raise

    def read(self, layer, keys):
        if not self.namespace or not keys or not self.path.is_file():
            return {}
        hits={}
        boundary=int(time.time())-86400*(14 if layer=="page" else 180)
        try:
            with closing(self.connect()) as db:
                for start in range(0,len(keys),400):
                    part=keys[start:start+400]
                    sql=("SELECT code,payload FROM memory WHERE namespace=? AND layer=? AND created>=? AND code IN ("
                         + ",".join("?" for _ in part)+")")
                    for code,data in db.execute(sql,[self.namespace,layer,boundary,*part]):
                        try:
                            inflater=zlib.decompressobj()
                            raw=inflater.decompress(data,MAX_ENTRY+1)
                            if not inflater.eof or len(raw)>MAX_ENTRY:
                                raise ValueError()
                            hits[code]=json.loads(raw)
                        except (ValueError,zlib.error,UnicodeError):
                            self.errors+=1
        except (OSError, sqlite3.Error):
            self.errors+=1
        return hits

    def write(self, layer, data):
        if self.preview or not self.namespace or not data:
            return
        now=int(time.time())
        records=[]
        try:
            for code,payload in data.items():
                raw=json.dumps(payload,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
                if len(raw)>MAX_ENTRY:
                    continue
                compressed=zlib.compress(raw,3)
                records.append((self.namespace,layer,code,now,len(compressed),compressed))
            if not records:
                return
            with closing(self.connect()) as db, db:
                db.executemany("INSERT OR REPLACE INTO memory VALUES (?,?,?,?,?,?)",records)
                if not getattr(self,"_pruned",False) or layer=="page":
                    self._pruned=True
                    # Only evict derived cache entries. Source articles, edits and reports are never touched.
                    db.execute("DELETE FROM memory WHERE created<?",(now-180*86400,))
                    size=db.execute("SELECT coalesce(sum(bytes),0) FROM memory").fetchone()[0]
                    if size > MAX_CACHE:
                        victims=[]
                        for ns,kind,key,n in db.execute("SELECT namespace,layer,code,bytes FROM memory ORDER BY created"):
                            if size<=MAX_CACHE*.86:break
                            size-=n
                            victims.append((ns,kind,key))
                        db.executemany("DELETE FROM memory WHERE namespace=? AND layer=? AND code=?",victims)
        except (ValueError,TypeError,sqlite3.Error,OSError):
            self.errors+=1

    def count(self,layer,total,hits):
        with self.lock:
            self.counters.setdefault(layer,Counter()).update(total=total,reused=hits,new=total-hits)


def lookup(layer, context, rows, signature, validate):
    """Return row-indexed hits and hashed identifiers. Batch ordering never enters a key."""
    ctx=current()
    if not ctx or not ctx.namespace:
        return {},{}
    prefix=digest(VERSION,layer,context)
    keys={idx:digest(prefix,signature(row)) for idx,row in rows}
    candidates=ctx.read(layer,list(keys.values()))
    hits={}
    for idx,key in keys.items():
        if key in candidates:
            try:
                if validate(candidates[key]):
                    hits[idx]=candidates[key]
            except (ValueError, KeyError, TypeError,AttributeError):
                ctx.errors+=1
    ctx.count(layer,len(keys),len(hits))
    return hits,keys


def put(layer,keys,values):
    ctx=current()
    if ctx and keys:
        ctx.write(layer,{keys[idx]:v for idx,v in values.items() if idx in keys})


def page_key(client,address):
    # Account-scoped HTTP revalidation, only for anonymous, non-personalized representations.
    if not current() or not current().namespace or current().preview:
        return ""
    if (getattr(client,"cookies",None) or getattr(client,'auth',None)
            or getattr(client,'_credential_origin',None) or getattr(client,'_credentials_applied',False)):
        return ""
    if any(k.lower() in ("authorization","cookie","x-api-key","proxy-authorization") for k in client.headers):
        return ""
    return digest(VERSION,"http",address,dict(client.headers))


def validators(key):
    if not key:return {},{}
    row=current().read("page",[key]).get(key)
    if not isinstance(row,dict):return {},{}
    result={}
    for name,k in (("If-None-Match","etag"),("If-Modified-Since","modified")):
        value=row.get(k)
        if isinstance(value,str) and value.isascii() and len(value)<=360 and value.strip() and not any(ord(x)<32 for x in value):
            result[name]=value
    return result,row


def restore_page(result,previous,limit):
    try:
        raw=base64.b64decode(previous["bytes"],validate=True)
        if not raw or len(raw)>limit:return False
        result._content=raw
        result._content_consumed=True
        result.status_code=200
        for k in ("Content-Type","ETag","Last-Modified"):
            if previous.get(k):result.headers.setdefault(k,previous[k])
        result.encoding=previous.get("encoding") or result.encoding
        current().count("page",1,1)
        return True
    except (KeyError,ValueError,TypeError):
        return False


def save_page(key,result):
    if not key:return
    current().count("page",1,0)
    h=result.headers
    if (not 200<=len(result.content)<=680*1024 or h.get("Set-Cookie") or
        any(s in h.get("Cache-Control","").lower() for s in ("private","no-store")) or
        "*" in h.get("Vary","") or "cookie" in h.get("Vary","").lower() or
        not (h.get("ETag") or h.get("Last-Modified"))):
        return
    current().write("page",{key:{"bytes":base64.b64encode(result.content).decode("ascii"),
       "etag":h.get("ETag"),"modified":h.get("Last-Modified"),"encoding":result.encoding,
       "Content-Type":h.get("Content-Type")}})
