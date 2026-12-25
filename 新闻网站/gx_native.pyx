# distutils: language = c++
from cpython.mem cimport PyMem_Malloc, PyMem_Free
from datetime import datetime

cdef extern from "gx_core.hpp":
    double standard_error(double,double,double,double,bint)
    bint duplicate(double,double,int,int,int,bint)
    double relevance(int,int,double,double,double,double,int,bint,double)
    cdef struct Evidence:
        double score
        int hits
        Py_ssize_t index
    void rank_evidence(Evidence*,Py_ssize_t) noexcept nogil

def significance(double a,double b,double na,double nb,bint nps):
    if na<=0 or nb<=0: return None,None
    se=standard_error(a,b,na,nb,nps)
    if se<=0: return None,None
    return round(float((b-a)/se),2),round(float(1.96*se),1)

def is_duplicate(r,p,shared,total,overlap,title):
    return duplicate(r,p,shared,total,overlap,title)

def score(terms,focus,cosine,bm,peak,brand,position,boiler,dense):
    return relevance(terms,focus,cosine,bm,peak,brand,position,boiler,0. if dense is None else dense)

def ranked(list rows):
    cdef Py_ssize_t n=len(rows),i
    if n<2: return rows
    cdef Evidence *buf=<Evidence*>PyMem_Malloc(n*sizeof(Evidence))
    if buf==NULL: raise MemoryError()
    try:
        for i in range(n):
            buf[i].score=rows[i]['hybrid_score']
            buf[i].hits=rows[i]['lexical_hits']
            buf[i].index=i
        with nogil:
            rank_evidence(buf,n)
        return [rows[buf[i].index] for i in range(n)]
    finally:
        PyMem_Free(buf)

from libcpp.vector cimport vector
from libc.stdint cimport uint32_t
from cpython.unicode cimport PyUnicode_AsUCS4Copy
from collections import Counter

cdef extern from "gx_text.hpp":
    cdef cppclass Span:
        size_t begin, end
        uint32_t kind
    bint rust_enabled
    vector[Span] token_runs(const uint32_t*,size_t) except + nogil
    double text_ratio(const uint32_t*,Py_ssize_t,const uint32_t*,Py_ssize_t,bint) except + nogil
    cdef cppclass Cosine:
        void query(double,double)
        void passage(double,double,double)
        double result()

cdef extern from "gx_batch.hpp":
    cdef cppclass ArticleIndex:
        void reset(int) except +
        void insert(int,int,int) except +
        void finish() except + nogil
        vector[int] neighbours(int,int) except + nogil
        void join(int,int)
        vector[vector[int]] clusters() except +
    cdef cppclass Movements:
        vector[int] up, down
    cdef cppclass SegmentResult:
        vector[int] indices
        double mean
        int left_worse
    Movements movements(const vector[double]&,double,bint) except + nogil
    SegmentResult divergence(const vector[double]&,const vector[double]&,double,double) except + nogil
    vector[int] nps_extremes(const vector[double]&,double) except +
    double score_cross(double,double,int,int)
    double score_within(double,double,bint,int)
    double score_segment(double,double,int)
    double score_broad(double,double,int)

HAS_RUST = bool(rust_enabled)

def ratio(str a, str b, bint autojunk=True):
    cdef Py_ssize_t m=len(a), n=len(b)
    cdef uint32_t *x=NULL
    cdef uint32_t *y=NULL
    if a==b: return 1.
    if not m or not n: return 0.
    try:
        x=<uint32_t*>PyUnicode_AsUCS4Copy(a)
        y=<uint32_t*>PyUnicode_AsUCS4Copy(b)
        with nogil:
            result=text_ratio(x,m,y,n,autojunk)
        return result
    finally:
        PyMem_Free(x)
        PyMem_Free(y)

def ngrams(str text):
    if not rust_enabled:
        raise RuntimeError("Rust tokenizer not enabled")
    cdef Py_ssize_t n=len(text), i, first, last
    cdef uint32_t* buf=<uint32_t*>PyUnicode_AsUCS4Copy(text)
    cdef vector[Span] runs
    cdef Span span
    try:
        with nogil:
            runs=token_runs(buf,n)
    finally:
        PyMem_Free(buf)
    cdef dict freq={}
    # Preserve Counter insertion order for BM25 and deterministic tie breaks.
    for span in runs:
        if span.kind!=1: continue
        first=span.begin
        last=span.end
        key='w:'+text[first:last]
        freq[key]=freq.get(key,0)+2
        if last-first>=4:
            for i in range(first,last-2):
                key='c3:'+text[i:i+3]
                freq[key]=freq.get(key,0)+1
    for span in runs:
        if span.kind!=2: continue
        first=span.begin
        last=span.end
        for i in range(first,last-1):
            key='z2:'+text[i:i+2]
            freq[key]=freq.get(key,0)+2
        for i in range(first,last-2):
            key='z3:'+text[i:i+3]
            freq[key]=freq.get(key,0)+2
    return Counter(freq)

def cosine(a,b,dict idf):
    cdef Cosine acc
    if not a or not b: return 0.
    for k,v in a.items():
        acc.query(v,idf.get(k,1.))
    for k,v in b.items():
        acc.passage(a.get(k,0),v,idf.get(k,1.))
    return acc.result()

cdef class Index:
    cdef ArticleIndex data
    cdef int n
    def __init__(self,rows,brands,date_key):
        self.n=len(rows)
        self.data.reset(self.n)
        cache={}
        ids={}
        cdef int i
        for i in range(self.n):
            row=rows[i]
            d=date_key(row)
            if not d: continue
            if d not in cache:
                try: cache[d]=datetime.fromisoformat(d[:10]).toordinal()
                except ValueError: cache[d]=-len(cache)-1
            for tag in brands(row):
                self.data.insert(i,cache[d],ids.setdefault(tag,len(ids)))
        with nogil:
            self.data.finish()

    def pairs(self,int window):
        cdef int i,j
        cdef vector[int] matches
        for i in range(self.n):
            with nogil:
                matches=self.data.neighbours(i,window)
            for j in matches:
                yield i,j

    def grouped(self,rows,int window,similar):
        cdef int i,j
        for i,j in self.pairs(window):
            if similar(rows[i],rows[j]):
                self.data.join(i,j)
        return self.data.clusters()

def candidate_pairs(rows,brands,date_key,window):
    return Index(rows,brands,date_key).pairs(window)

def clusters(rows,brands,date_key,window,similar):
    return Index(rows,brands,date_key).grouped(rows,window,similar)

def split_moves(items,double threshold,bint ordered_down=True):
    cdef vector[double] gaps=[r.gap for r in items]
    cdef Movements result
    with nogil:
        result=movements(gaps,threshold,ordered_down)
    return [items[i] for i in result.up],[items[i] for i in result.down]

def segment_differences(pairs,double gap,double spread):
    cdef vector[double] a=[p[0].gap for p in pairs]
    cdef vector[double] b=[p[1].gap for p in pairs]
    cdef SegmentResult result
    with nogil:
        result=divergence(a,b,gap,spread)
    return [pairs[i] for i in result.indices],result.left_worse,result.mean

def extremes(items,threshold):
    cdef vector[double] gaps=[r.gap for r in items]
    return [items[i] for i in nps_extremes(gaps,threshold)]

def cross_score(weight,spread,count,brands):
    return score_cross(weight,spread,count,brands)

def within_score(weight,magnitude,same,count):
    return score_within(weight,magnitude,same,count)

def segment_score(weight,diff,count):
    return score_segment(weight,diff,count)

def broad_score(weight,mean,count):
    return score_broad(weight,mean,count)


cdef extern from "gx_corpus.hpp":
    object group_articles(object,object)
    cdef cppclass Corpus:
        void add(size_t,double,double) except +
        void finish_document() except +
        vector[double] scores(const vector[int]&,const vector[double]&,const vector[double]&) except + nogil

def group_rows(rows,key):
    return group_articles(rows if type(rows) is list else list(rows),key)

cdef class PassageIndex:
    cdef Corpus data
    cdef dict ids, weights
    def __init__(self,documents,dict idf):
        self.ids={}
        self.weights=idf.copy()
        for doc in documents:
            for term,count in doc.items():
                self.data.add(self.ids.setdefault(term,len(self.ids)),count,idf.get(term,1.))
            self.data.finish_document()

    def similarities(self,query):
        cdef vector[int] ids
        cdef vector[double] counts,weights,result
        for term,count in query.items():
            ids.push_back(self.ids.get(term,-1))
            counts.push_back(count)
            weights.push_back(self.weights.get(term,1.))
        with nogil:
            result=self.data.scores(ids,counts,weights)
        return result
