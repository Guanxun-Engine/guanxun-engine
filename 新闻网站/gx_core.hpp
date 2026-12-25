#pragma once
#include <math.h>
#include <stdlib.h>
#include <stdint.h>

// Keep rounding in Python to retain its tie-to-even semantics.
static double variance(double x, bool nps) {
    x /= 100.;
    if (nps) { double v = 1. - x*x; return v < .05 ? .05 : v; }
    x = x < .001 ? .001 : (x > .999 ? .999 : x);
    return x*(1.-x);
}
static double standard_error(double a,double b,double na,double nb,bool nps) {
    return sqrt(variance(a,nps)/na + variance(b,nps)/nb)*100.;
}
static bool duplicate(double ratio, double primary, int shared, int total, int overlap, bool title) {
    const double j = total ? double(shared)/total : 0.;
    if (title) {
        const double r = ratio > primary ? ratio : primary;
        return r >= .86 || primary >= .76 || (r >= .74 && j >= .55) || j >= .82;
    }
    return ratio >= .88 || (overlap >= 3 && shared >= 4) || (overlap >= 2 && shared >= 5)
        || (ratio >= .8 && j >= .48) || (j >= .68 && shared >= 6);
}
static double relevance(int terms,int focus,double cosine,double bm,double peak,double brand,
                        int position,bool boiler,double dense) {
    const double lexical = fmin(4.,terms*.65) + fmin(3.,focus*1.1);
    const double lead = position == 0 ? .45 : (position == 1 ? .15 : 0.);
    return lexical + cosine*2. + 2.5*fmax(0.,bm)/peak + brand + lead
        + (boiler ? -1.4 : 0.) + fmax(0.,dense-.65)*15.;
}
struct Evidence { double score; int hits; Py_ssize_t index; };
static int compare_evidence(const void *a,const void *b) {
    const auto &x=*static_cast<const Evidence*>(a), &y=*static_cast<const Evidence*>(b);
    if (x.score != y.score) return x.score > y.score ? -1 : 1;
    if (x.hits != y.hits) return x.hits > y.hits ? -1 : 1;
    return (x.index > y.index) - (x.index < y.index);
}
static void rank_evidence(Evidence *rows,Py_ssize_t n) {
    qsort(rows,n,sizeof(Evidence),compare_evidence);
}
