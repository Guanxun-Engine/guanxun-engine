#pragma once
#include <vector>
#include <algorithm>
#include <utility>
#include <numeric>
#include <cmath>

// A postings list per brand sorted by date. Keep memory linear even if every
// story is a candidate: only one source row's neighbours are returned at once.
class ArticleIndex {
    using Entry = std::pair<int,int>;
    std::vector<std::vector<Entry>> buckets;
    std::vector<std::vector<int>> brands;
    std::vector<int> dates, seen, parent;
    int root(int i) {
        while (parent[i]!=i) {
            parent[i]=parent[parent[i]];
            i=parent[i];
        }
        return i;
    }
public:
    void reset(int n) {
        dates.resize(n);
        brands.resize(n);
        parent.resize(n);
        seen.assign(n,-1);
        std::iota(parent.begin(),parent.end(),0);
    }
    void insert(int row, int day, int brand) {
        if (size_t(brand)>=buckets.size()) buckets.resize(size_t(brand)+1);
        buckets[brand].emplace_back(day,row);
        brands[row].push_back(brand);
        dates[row]=day;
    }
    void finish() {
        for (auto& entries : buckets) std::sort(entries.begin(),entries.end());
    }
    std::vector<int> neighbours(int row,int window) {
        std::vector<int> out;
        const int day=dates[row];
        // Negative IDs stand for malformed dates. Only identical ones match.
        const long long radius=day>0 ? std::max(window,0) : 0;
        const long long low=day>0 ? std::max(1LL,day-radius) : day;
        for (int brand : brands[row]) {
            const auto& v=buckets[brand];
            auto it=std::lower_bound(v.begin(),v.end(),low,
                [](const Entry &e,long long d){ return e.first<d; });
            for (; it!=v.end() && it->first<=day+radius; ++it) {
                int other=it->second;
                if (other<=row || seen[other]==row) continue;
                seen[other]=row;
                out.push_back(other);
            }
        }
        std::sort(out.begin(),out.end());
        return out;
    }
    void join(int i,int j) {
        int x=root(i), y=root(j);
        if (x!=y) parent[y]=x;
    }
    std::vector<std::vector<int>> clusters() {
        std::vector<std::vector<int>> grouped;
        std::vector<int> slots(parent.size(),-1);
        for (int i=0;i<int(parent.size());++i) {
            int r=root(i);
            if (slots[r]==-1) {
                slots[r]=int(grouped.size());
                grouped.emplace_back();
            }
            grouped[slots[r]].push_back(i);
        }
        grouped.erase(std::remove_if(grouped.begin(),grouped.end(),
            [](const auto& g){return g.size()<2;}),grouped.end());
        return grouped;
    }
};

// Keep the first occurrence of equally ranked observations, matching Python's
// stable sort. Index vectors let the presentation layer keep original records.
struct Movements {
    std::vector<int> up, down;
};
static Movements movements(const std::vector<double>& gaps,double minimum,bool ordered_down) {
    Movements m;
    for (int i=0;i<int(gaps.size());++i) {
        if (gaps[i]>=minimum) m.up.push_back(i);
        if (gaps[i]<=-minimum) m.down.push_back(i);
    }
    std::stable_sort(m.up.begin(),m.up.end(),[&](int a,int b){return gaps[a]>gaps[b];});
    if (ordered_down)
        std::stable_sort(m.down.begin(),m.down.end(),[&](int a,int b){return gaps[a]<gaps[b];});
    return m;
}

struct SegmentResult {
    std::vector<int> indices;
    double mean=0;
    int left_worse=0;
};
static SegmentResult divergence(const std::vector<double>& a,const std::vector<double>& b,
                                double gap,double spread) {
    SegmentResult result;
    auto delta=[&](int i){return std::abs(a[i]-b[i]);};
    for (int i=0;i<int(a.size());++i)
        if (delta(i)>=spread && std::max(std::abs(a[i]),std::abs(b[i]))>=gap)
            result.indices.push_back(i);
    std::stable_sort(result.indices.begin(),result.indices.end(),
        [&](int i,int j){return delta(i)>delta(j);});
    Accumulator sum;
    for (int i:result.indices) {
        if (a[i]<b[i]) ++result.left_worse;
        sum.add(delta(i));
    }
    if (!result.indices.empty()) result.mean=sum.value()/result.indices.size();
    return result;
}

static std::vector<int> nps_extremes(const std::vector<double>& gaps,double min_gap) {
    if (gaps.size()<2) return {};
    int low=0, high=0;
    for (int i=1;i<int(gaps.size());++i) {
        if (gaps[i]<gaps[low]) low=i;
        if (gaps[i]>gaps[high]) high=i;
    }
    if (gaps[low]>=0 || gaps[high]<=0 || gaps[high]-gaps[low]<2*min_gap) return {};
    return {low,high};
}

static double score_cross(double weight,double spread,int count,int brands) {
    return weight*spread*(1+.15*(count-1))*(1+.1*(brands-2));
}
static double score_within(double weight,double magnitude,bool same,int count) {
    return weight*magnitude*(same?1.3:1.)*(1+.1*(count-1));
}
static double score_segment(double weight,double diff,int count) {
    return weight*diff/2*(1+.1*count);
}
static double score_broad(double weight,double mean,int count) {
    return weight*mean*(1+.1*count);
}
