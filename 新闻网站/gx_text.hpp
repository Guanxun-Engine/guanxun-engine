#pragma once
#include <algorithm>
#include <cstdint>
#include <cmath>
#include <vector>
#include <unordered_map>
#include <limits>
#include <stdexcept>

struct Span { size_t begin, end; uint32_t kind; };
#ifdef GX_RUST
extern "C" size_t gx_scan(const uint32_t*, size_t, Span*, size_t);
static constexpr bool rust_enabled = true;
#else
static constexpr bool rust_enabled = false;
#endif

static std::vector<Span> token_runs(const uint32_t* text, size_t n) {
    std::vector<Span> spans;
#ifdef GX_RUST
    spans.resize(n/2);
    if (n < 2) return spans;
    size_t count = gx_scan(text, n, spans.data(), spans.size());
    if (count > spans.size()) throw std::runtime_error("invalid token span count");
    spans.resize(count);
#endif
    return spans;
}

// Match the longest common contiguous block, preferring earlier left then
// earlier right offsets. Subranges on either side are processed independently.
namespace gx {
using Pos = Py_ssize_t;
struct Range { Pos a, end_a, b, end_b; };
struct Block { Pos a, b, length; };

class TextMatcher {
    const uint32_t *a, *b;
    std::unordered_map<uint32_t,std::vector<Pos>> positions;
    std::vector<Pos> stamp, length;
    Pos generation = 0;

    Block longest(Range r) {
        Block best{r.a, r.b, 0};
        ++generation; // never chain matches from a different subrange
        for (Pos i = r.a; i < r.end_a; ++i) {
            ++generation;
            const auto it = positions.find(a[i]);
            if (it == positions.end()) continue;
            const auto& offsets = it->second;
            auto first = std::lower_bound(offsets.begin(),offsets.end(),r.b);
            auto last = std::lower_bound(first,offsets.end(),r.end_b);
            // Descending offsets leave the preceding row at j-1 untouched.
            while (last != first) {
                const Pos j = *--last;
                const Pos k = (j > r.b && stamp[j-1] == generation-1) ? length[j-1]+1 : 1;
                stamp[j] = generation;
                length[j] = k;
                if (k > best.length || (k == best.length && i-k+1 == best.a && j-k+1 < best.b))
                    best = {i-k+1,j-k+1,k};
            }
        }
        // Popular symbols may extend a match even when excluded as anchors.
        while (best.a > r.a && best.b > r.b && a[best.a-1] == b[best.b-1]) {
            --best.a; --best.b; ++best.length;
        }
        while (best.a+best.length < r.end_a && best.b+best.length < r.end_b &&
               a[best.a+best.length] == b[best.b+best.length]) ++best.length;
        return best;
    }
public:
    TextMatcher(const uint32_t *x,const uint32_t *y,Pos n,bool autojunk): a(x),b(y),stamp(n),length(n) {
        for (Pos j=0; j<n; ++j) positions[b[j]].push_back(j);
        if (autojunk && n >= 200) {
            const size_t threshold = n/100 + 1;
            for (auto it=positions.begin(); it!=positions.end();) {
                if (it->second.size() > threshold) it=positions.erase(it);
                else ++it;
            }
        }
    }
    double ratio(Pos m,Pos n) {
        std::vector<Range> stack{{0,m,0,n}};
        Pos matched=0;
        while (!stack.empty()) {
            const auto r=stack.back();
            stack.pop_back();
            const auto v=longest(r);
            if (!v.length) continue;
            matched+=v.length;
            if (v.a>r.a && v.b>r.b) stack.push_back({r.a,v.a,r.b,v.b});
            const Pos x=v.a+v.length, y=v.b+v.length;
            if (x<r.end_a && y<r.end_b) stack.push_back({x,r.end_a,y,r.end_b});
        }
        return m+n ? 2.0*matched/(m+n) : 1.;
    }
};
}
static double text_ratio(const uint32_t *a,Py_ssize_t m,const uint32_t *b,Py_ssize_t n,bool autojunk) {
    return gx::TextMatcher(a,b,n,autojunk).ratio(m,n);
}

// Neumaier summation keeps sparse vectors with very different weights stable.
struct Accumulator {
    double total=0, correction=0;
    void add(double value) {
        double next=total+value;
        correction+=std::abs(total)>=std::abs(value) ? (total-next)+value : (value-next)+total;
        total=next;
    }
    double value() const { return total+correction; }
};
struct Cosine {
    Accumulator dot, left, right;
    void query(double a,double idf) {
        const double w=a*idf;
        left.add(w*w);
    }
    void passage(double a,double b,double idf) {
        const double w=b*idf;
        right.add(w*w);
        if (a!=0) dot.add(a*b*(idf*idf));
    }
    double result() const {
        double x=std::sqrt(left.value()),y=std::sqrt(right.value());
        return x<=1e-9 || y<=1e-9 ? 0. : dot.value()/(x*y);
    }
};
