import json
from pathlib import Path
from urllib.parse import urlsplit


def test_bundled_source_registries():
    root = Path(__file__).resolve().parents[1]
    configs = json.loads((root / 'country_configs_custom.json').read_text('utf8'))['countries']
    counts = dict(japan=44, france=26, germany=19, es=24, italy=5, gb=79, us=61,
                  br=44, mx=40, nl=0, pl=0, my=4, sg=3, vn=3, kr=0, au=0,
                  tr=0, cn=2, id=7, th=5, ph=4)
    assert set(configs) | {'japan', 'france'} == set(counts)
    for code, count in counts.items():
        path = f'country_data/{code}/extra_sources.json'
        if code in configs:
            assert configs[code]['extra_sources_path'] == path
        if not count:
            continue
        rows = json.loads((root / path).read_text('utf8'))
        assert len(rows) == len({r['source_url'] for r in rows}) == count
        for row in rows:
            assert set(row) == {'platform', 'side', 'source_url', 'domain', 'active'}
            url = urlsplit(row['source_url'])
            assert url.scheme in ('http', 'https') and url.hostname == row['domain']
            assert not url.username and not url.password and not url.hostname.endswith('.feishu.cn')
            assert row['active'] and row['side'] in ('buyer', 'seller', 'media')
