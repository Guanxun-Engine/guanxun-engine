#pragma once
#include "gx_text.hpp"

// Each feature has a sparse list of document frequencies. Compute document
// norms once and only visit matching postings for subsequent queries.
class Corpus {
    struct Posting { size_t document; double count; };
    struct Feature { double idf; std::vector<Posting> postings; };
    std::vector<Feature> features;
    std::vector<double> norms;
    Accumulator current;
public:
    void add(size_t term,double count,double weight) {
        if (term==features.size()) features.push_back({weight,{}});
        features.at(term).postings.push_back({norms.size(),count});
        const double weighted=count*weight;
        current.add(weighted*weighted);
    }
    void finish_document() {
        norms.push_back(std::sqrt(current.value()));
        current=Accumulator{};
    }
    std::vector<double> scores(const std::vector<int>& ids,
                               const std::vector<double>& counts,
                               const std::vector<double>& weights) const {
        std::vector<Accumulator> dots(norms.size());
        Accumulator norm;
        for (size_t j=0;j<ids.size();++j) {
            const double w=counts[j]*weights[j];
            norm.add(w*w);
            if (ids[j]<0) continue; // unseen query terms still affect its norm
            const Feature& term=features.at(ids[j]);
            const double squared=term.idf*term.idf;
            for (auto p:term.postings) dots[p.document].add(counts[j]*p.count*squared);
        }
        std::vector<double> result(norms.size(),0.);
        const double q=std::sqrt(norm.value());
        if (q>1e-9) {
            for (size_t i=0;i<result.size();++i)
                if (norms[i]>1e-9) result[i]=dots[i].value()/(q*norms[i]);
        }
        return result;
    }
};

// Preserve Python tuple hashing and Unicode equality. The output dict retains
// the first row's position for each key, including the None passthrough bucket.
static PyObject *group_articles(PyObject *rows,PyObject *key_function) {
    PyObject *groups=PyDict_New();
    if (!groups) return nullptr;
    const Py_ssize_t count=PyList_Size(rows);
    if (count<0) { Py_DECREF(groups); return nullptr; }
    for (Py_ssize_t i=0;i<count;++i) {
        PyObject *item=PyList_GetItem(rows,i);
        if (!item) { Py_DECREF(groups); return nullptr; }
        Py_INCREF(item);
        PyObject *key=PyObject_CallOneArg(key_function,item);
        if (!key) { Py_DECREF(item); Py_DECREF(groups); return nullptr; }
        PyObject *bucket=PyDict_GetItemWithError(groups,key);
        if (!bucket && !PyErr_Occurred()) {
            PyObject *created=PyList_New(0);
            if (created) {
                if (PyDict_SetItem(groups,key,created)==0) bucket=created;
                Py_DECREF(created);
            }
        }
        const bool ok=bucket && PyList_Append(bucket,item)==0;
        Py_DECREF(key);
        Py_DECREF(item);
        if (!ok) { Py_DECREF(groups); return nullptr; }
    }
    return groups;
}
