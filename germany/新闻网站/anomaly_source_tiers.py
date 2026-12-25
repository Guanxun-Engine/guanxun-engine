"""指标异动解释：各国新闻来源分级。A 官方，B 平台官方或行业协会、消费者组织，C 主流媒体。

domains 按域名（含子域名）判断；names 在来源名和标题里按子串判断，所以只放不容易误判的长名称。
墨西哥、日本和全球通用的分级仍在 anomaly_report.SOURCE_TIERS，导入时把这里的内容并进去。
"""
from __future__ import annotations

SOURCE_TIERS = {
    'es': {
        'domains': {
            'A': ['gob.es', 'cnmc.es', 'aepd.es', 'boe.es', 'ine.es'],
            'B': ['aboutamazon.es', 'ocu.org', 'facua.org', 'adigital.org'],
            'C': ['elpais.com', 'elmundo.es', 'expansion.com', 'eleconomista.es', 'lavanguardia.com', 'abc.es', 'elconfidencial.com',
                  '20minutos.es', 'rtve.es', 'europapress.es', 'xataka.com', 'elespanol.com'],
        },
        'names': {
            'A': ['cnmc', 'ministerio de consumo'],
            'B': ['facua'],
            'C': ['el país', 'el mundo', 'expansión', 'cinco días', 'el economista', 'la vanguardia', 'el confidencial', 'europa press', 'xataka'],
        },
    },
    'france': {
        'domains': {
            'A': ['gouv.fr', 'cnil.fr', 'arcom.fr', 'insee.fr', 'senat.fr', 'assemblee-nationale.fr'],
            'B': ['aboutamazon.fr', 'fevad.com', 'quechoisir.org', '60millions-mag.com'],
            'C': ['lemonde.fr', 'lefigaro.fr', 'lesechos.fr', 'liberation.fr', 'bfmtv.com', 'francetvinfo.fr', 'latribune.fr', 'leparisien.fr', 'capital.fr',
                  'lsa-conso.fr', 'ecommercemag.fr', 'journaldunet.com', '01net.com', 'numerama.com', 'ouest-france.fr', 'tf1info.fr', 'challenges.fr'],
        },
        'names': {
            'A': ['dgccrf'],
            'B': ['fevad', 'ufc-que choisir', '60 millions de consommateurs'],
            'C': ['le monde', 'le figaro', 'les echos', 'libération', 'bfmtv', 'franceinfo', 'la tribune', 'le parisien', 'journal du net', 'ouest-france'],
        },
    },
    'germany': {
        'domains': {
            'A': ['bund.de', 'bundeskartellamt.de', 'bundesnetzagentur.de', 'zoll.de', 'destatis.de', 'bundestag.de', 'bundesregierung.de'],
            'B': ['aboutamazon.de', 'verbraucherzentrale.de', 'vzbv.de', 'test.de', 'bevh.org', 'einzelhandel.de'],
            'C': ['spiegel.de', 'faz.net', 'sueddeutsche.de', 'handelsblatt.com', 'zeit.de', 'welt.de', 'tagesschau.de', 'wiwo.de', 'manager-magazin.de',
                  'heise.de', 't3n.de', 'golem.de', 'n-tv.de', 'focus.de', 'stern.de', 'lebensmittelzeitung.net', 'internetworld.de', 'onlinehaendler-news.de'],
        },
        'names': {
            'A': ['bundeskartellamt', 'bundesnetzagentur'],
            'B': ['verbraucherzentrale', 'stiftung warentest'],
            'C': ['der spiegel', 'frankfurter allgemeine', 'süddeutsche', 'handelsblatt', 'tagesschau', 'wirtschaftswoche', 'heise online'],
        },
    },
    'italy': {
        'domains': {
            'A': ['gov.it', 'agcm.it', 'garanteprivacy.it', 'agcom.it', 'istat.it'],
            'B': ['aboutamazon.it', 'altroconsumo.it', 'codacons.it', 'consorzionetcomm.it'],
            'C': ['corriere.it', 'repubblica.it', 'ilsole24ore.com', 'lastampa.it', 'ansa.it', 'ilfattoquotidiano.it', 'ilmessaggero.it', 'milanofinanza.it',
                  'wired.it', 'hdblog.it', 'adnkronos.com', 'tgcom24.mediaset.it', 'rainews.it'],
        },
        'names': {
            'A': ['agcm', 'garante privacy'],
            'B': ['altroconsumo', 'codacons', 'netcomm'],
            'C': ['corriere della sera', 'la repubblica', 'il sole 24 ore', 'la stampa', 'il fatto quotidiano', 'il messaggero', 'milano finanza', 'adnkronos'],
        },
    },
    'gb': {
        'domains': {
            'A': ['gov.uk', 'ofcom.org.uk', 'ico.org.uk', 'parliament.uk'],
            'B': ['aboutamazon.co.uk', 'which.co.uk', 'brc.org.uk', 'citizensadvice.org.uk', 'imrg.org'],
            'C': ['theguardian.com', 'telegraph.co.uk', 'thetimes.com', 'thetimes.co.uk', 'independent.co.uk', 'news.sky.com', 'standard.co.uk', 'cityam.com',
                  'retailgazette.co.uk', 'retail-week.com', 'thisismoney.co.uk', 'internetretailing.net', 'itv.com'],
        },
        'names': {
            'A': ['competition and markets authority', 'ofcom', 'trading standards'],
            'B': ['british retail consortium', 'citizens advice'],
            'C': ['the guardian', 'the telegraph', 'sky news', 'evening standard', 'retail gazette', 'retail week', 'this is money'],
        },
    },
    'us': {
        'domains': {
            'A': ['ftc.gov', 'cpsc.gov', 'cbp.gov', 'whitehouse.gov', 'congress.gov', 'commerce.gov', 'census.gov', 'justice.gov', 'usa.gov'],
            'B': ['aboutamazon.com', 'corporate.walmart.com', 'corporate.target.com', 'nrf.com', 'bbb.org', 'consumerreports.org'],
            'C': ['washingtonpost.com', 'cnn.com', 'nbcnews.com', 'cbsnews.com', 'abcnews.go.com', 'npr.org', 'usatoday.com', 'forbes.com', 'businessinsider.com',
                  'axios.com', 'fortune.com', 'modernretail.co', 'retaildive.com', 'digitalcommerce360.com', 'theinformation.com', 'wired.com', 'latimes.com', 'politico.com'],
        },
        'names': {
            'A': ['federal trade commission', 'consumer product safety commission', 'customs and border protection'],
            'B': ['national retail federation', 'better business bureau', 'consumer reports'],
            'C': ['washington post', 'nbc news', 'cbs news', 'abc news', 'usa today', 'business insider', 'modern retail', 'retail dive'],
        },
    },
    'br': {
        'domains': {
            'A': ['gov.br', 'camara.leg.br', 'senado.leg.br'],
            'B': ['aboutamazon.com.br', 'abcomm.org', 'reclameaqui.com.br'],
            'C': ['folha.uol.com.br', 'g1.globo.com', 'oglobo.globo.com', 'valor.globo.com', 'estadao.com.br', 'exame.com', 'infomoney.com.br', 'cnnbrasil.com.br',
                  'uol.com.br', 'poder360.com.br', 'ecommercebrasil.com.br', 'tecnoblog.net', 'bloomberglinea.com.br', 'neofeed.com.br', 'mercadoeconsumo.com.br'],
        },
        'names': {
            'A': ['receita federal', 'senacon'],
            'B': ['abcomm', 'reclame aqui'],
            'C': ['folha de s.paulo', 'o globo', 'valor econômico', 'estadão', 'infomoney', 'cnn brasil', 'poder360', 'e-commerce brasil', 'tecnoblog'],
        },
    },
    'nl': {
        'domains': {
            'A': ['rijksoverheid.nl', 'acm.nl', 'autoriteitpersoonsgegevens.nl', 'nvwa.nl', 'cbs.nl', 'belastingdienst.nl', 'douane.nl'],
            'B': ['consumentenbond.nl', 'thuiswinkel.org', 'aboutamazon.nl'],
            'C': ['nos.nl', 'nrc.nl', 'volkskrant.nl', 'fd.nl', 'telegraaf.nl', 'ad.nl', 'rtl.nl', 'nu.nl', 'retailtrends.nl', 'emerce.nl', 'tweakers.net', 'bnr.nl', 'trouw.nl'],
        },
        'names': {
            'A': ['autoriteit consument', 'autoriteit persoonsgegevens', 'rijksoverheid'],
            'B': ['consumentenbond', 'thuiswinkel'],
            'C': ['volkskrant', 'financieele dagblad', 'telegraaf', 'algemeen dagblad', 'rtl nieuws', 'emerce', 'retailtrends', 'tweakers'],
        },
    },
    'pl': {
        'domains': {
            'A': ['gov.pl', 'uokik.gov.pl', 'uodo.gov.pl', 'sejm.gov.pl'],
            'B': ['eizba.pl', 'federacja-konsumentow.org.pl'],
            'C': ['rp.pl', 'wyborcza.pl', 'wyborcza.biz', 'money.pl', 'bankier.pl', 'businessinsider.com.pl', 'pb.pl', 'forsal.pl', 'gazetaprawna.pl', 'onet.pl', 'wp.pl',
                  'wiadomoscihandlowe.pl', 'tvn24.pl', 'pap.pl', 'interia.pl', 'spidersweb.pl', 'dlahandlu.pl'],
        },
        'names': {
            'A': ['uokik', 'krajowa administracja skarbowa'],
            'B': ['izba gospodarki elektronicznej', 'federacja konsumentów'],
            'C': ['rzeczpospolita', 'gazeta wyborcza', 'money.pl', 'bankier.pl', 'puls biznesu', 'forsal', 'dziennik gazeta prawna', 'wirtualna polska', 'tvn24'],
        },
    },
    'tr': {
        'domains': {
            'A': ['gov.tr'],
            'B': ['tusiad.org', 'etid.org.tr', 'tobb.org.tr'],
            'C': ['hurriyet.com.tr', 'milliyet.com.tr', 'sabah.com.tr', 'sozcu.com.tr', 'dunya.com', 'aa.com.tr', 'ntv.com.tr', 'cnnturk.com', 'haberturk.com',
                  'bloomberght.com', 'ekonomim.com', 'webrazzi.com', 'cumhuriyet.com.tr', 'trthaber.com', 'dha.com.tr'],
        },
        'names': {
            'A': ['ticaret bakanlığı', 'rekabet kurumu', 'resmi gazete'],
            'B': ['tüsiad'],
            'C': ['hürriyet', 'milliyet', 'sözcü', 'anadolu ajansı', 'cnn türk', 'habertürk', 'bloomberg ht', 'webrazzi', 'cumhuriyet'],
        },
    },
    'kr': {
        'domains': {
            'A': ['go.kr', 'korea.kr'],
            'B': ['news.coupang.com', 'navercorp.com', 'kolsa.or.kr'],
            'C': ['yna.co.kr', 'chosun.com', 'joongang.co.kr', 'donga.com', 'hani.co.kr', 'khan.co.kr', 'mk.co.kr', 'hankyung.com', 'sedaily.com', 'mt.co.kr',
                  'edaily.co.kr', 'etnews.com', 'zdnet.co.kr', 'kbs.co.kr', 'sbs.co.kr', 'imbc.com', 'ytn.co.kr', 'koreaherald.com', 'koreatimes.co.kr',
                  'koreajoongangdaily.joins.com', 'newsis.com', 'news1.kr'],
        },
        'names': {
            'A': ['공정거래위원회', '한국소비자원', '개인정보보호위원회', '관세청', '방송통신위원회'],
            'B': ['한국온라인쇼핑협회'],
            'C': ['연합뉴스', '조선일보', '중앙일보', '동아일보', '한겨레', '경향신문', '매일경제', '한국경제', '서울경제', '머니투데이', '이데일리', '전자신문',
                  'yonhap', 'korea herald', 'korea times', '뉴시스', '뉴스1'],
        },
    },
    'cn': {
        'domains': {
            'A': ['gov.cn', 'cca.org.cn'],
            'B': ['alibabagroup.com', 'pddholdings.com', 'ir.jd.com', 'ir.kuaishou.com'],
            'C': ['xinhuanet.com', 'news.cn', 'people.com.cn', 'cctv.com', 'caixin.com', 'yicai.com', 'thepaper.cn', '21jingji.com', 'jiemian.com', 'eeo.com.cn', 'stcn.com',
                  'cls.cn', '36kr.com', 'ebrun.com', 'latepost.com', 'bjnews.com.cn', 'chinanews.com.cn', 'nbd.com.cn', 'cnr.cn', 'scmp.com', 'chinadaily.com.cn'],
        },
        'names': {
            'A': ['市场监管总局', '商务部', '网信办', '工信部', '消费者协会', '国家统计局'],
            'B': ['中国电子商务协会'],
            'C': ['新华社', '新华网', '人民日报', '人民网', '央视', '财新', '第一财经', '澎湃', '21世纪经济报道', '界面新闻', '经济观察报', '证券时报', '财联社', '36氪', '亿邦动力',
                  '新京报', '中新网', '中国新闻网', '每日经济新闻', '南华早报'],
        },
    },
    'id': {
        'domains': {
            'A': ['go.id'],
            'B': ['idea.or.id', 'ylki.or.id'],
            'C': ['kompas.com', 'kompas.id', 'tempo.co', 'detik.com', 'cnbcindonesia.com', 'cnnindonesia.com', 'bisnis.com', 'kontan.co.id', 'katadata.co.id', 'antaranews.com',
                  'thejakartapost.com', 'liputan6.com', 'tribunnews.com', 'kumparan.com', 'dailysocial.id', 'techinasia.com', 'jakartaglobe.id', 'republika.co.id'],
        },
        'names': {
            'A': ['kemendag', 'kementerian perdagangan', 'komdigi', 'kominfo', 'bea cukai'],
            'B': ['ylki'],
            'C': ['kompas', 'detikcom', 'cnbc indonesia', 'cnn indonesia', 'bisnis indonesia', 'kontan', 'katadata', 'jakarta post', 'liputan6', 'tribunnews', 'kumparan', 'tech in asia'],
        },
    },
    'th': {
        'domains': {
            'A': ['go.th', 'etda.or.th', 'pdpc.or.th'],
            'B': ['thaiecommerce.org', 'tcc.or.th'],
            'C': ['bangkokpost.com', 'nationthailand.com', 'thairath.co.th', 'matichon.co.th', 'prachachat.net', 'bangkokbiznews.com', 'thansettakij.com', 'posttoday.com',
                  'thestandard.co', 'brandinside.asia', 'marketingoops.com', 'khaosod.co.th', 'mgronline.com', 'thaipbs.or.th', 'pptvhd36.com', 'techsauce.co', 'kaohoon.com'],
        },
        'names': {
            'A': ['กรมศุลกากร', 'กระทรวงพาณิชย์', 'กระทรวงดิจิทัล'],
            'B': ['สมาคมผู้ประกอบการพาณิชย์อิเล็กทรอนิกส์ไทย', 'สภาผู้บริโภค', 'สภาองค์กรของผู้บริโภค'],
            'C': ['bangkok post', 'ไทยรัฐ', 'มติชน', 'ประชาชาติ', 'กรุงเทพธุรกิจ', 'ฐานเศรษฐกิจ', 'โพสต์ทูเดย์', 'the standard', 'brand inside', 'ข่าวสด', 'ผู้จัดการ', 'ไทยพีบีเอส'],
        },
    },
    'vn': {
        'domains': {
            'A': ['gov.vn', 'chinhphu.vn'],
            'B': ['vecom.vn'],
            'C': ['vnexpress.net', 'tuoitre.vn', 'thanhnien.vn', 'vietnamnet.vn', 'cafef.vn', 'vneconomy.vn', 'dantri.com.vn', 'vietnamnews.vn', 'vtv.vn', 'nld.com.vn',
                  'baodautu.vn', 'tienphong.vn', 'znews.vn', 'vietnamplus.vn', 'thesaigontimes.vn', 'laodong.vn', 'cafebiz.vn', 'vir.com.vn'],
        },
        'names': {
            'A': ['bộ công thương', 'tổng cục hải quan', 'cục thương mại điện tử'],
            'B': ['vecom', 'hiệp hội thương mại điện tử'],
            'C': ['vnexpress', 'tuổi trẻ', 'thanh niên', 'vietnamnet', 'cafef', 'vneconomy', 'dân trí', 'viet nam news', 'người lao động', 'báo đầu tư', 'tiền phong', 'vietnamplus'],
        },
    },
    'my': {
        'domains': {
            'A': ['gov.my'],
            'B': ['fomca.org.my', 'mdec.my'],
            'C': ['thestar.com.my', 'nst.com.my', 'malaymail.com', 'theedgemalaysia.com', 'bernama.com', 'freemalaysiatoday.com', 'malaysiakini.com', 'theborneopost.com',
                  'sinchew.com.my', 'hmetro.com.my', 'bharian.com.my', 'soyacincau.com', 'lowyat.net', 'thesun.my', 'businesstoday.com.my', 'astroawani.com', 'utusan.com.my'],
        },
        'names': {
            'A': ['royal malaysian customs', 'bank negara'],
            'B': ['fomca'],
            'C': ['new straits times', 'malay mail', 'the edge malaysia', 'bernama', 'free malaysia today', 'malaysiakini', 'borneo post', 'sin chew', 'harian metro', 'berita harian',
                  'soyacincau', 'lowyat', 'astro awani'],
        },
    },
    'sg': {
        'domains': {
            'A': ['gov.sg'],
            'B': ['case.org.sg'],
            'C': ['straitstimes.com', 'channelnewsasia.com', 'businesstimes.com.sg', 'todayonline.com', 'mothership.sg', 'zaobao.com.sg', 'techinasia.com', 'vulcanpost.com',
                  'asiaone.com', 'marketing-interactive.com', 'kr-asia.com', 'sbr.com.sg'],
        },
        'names': {
            'A': ['singapore police force', 'singapore customs'],
            'B': ['consumers association of singapore'],
            'C': ['straits times', 'channel newsasia', 'business times', 'mothership', '联合早报', 'zaobao', 'tech in asia', 'vulcan post', 'asiaone'],
        },
    },
    'ph': {
        'domains': {
            'A': ['gov.ph'],
            'B': ['philretailers.com'],
            'C': ['inquirer.net', 'philstar.com', 'rappler.com', 'mb.com.ph', 'gmanetwork.com', 'abs-cbn.com', 'bworldonline.com', 'businessmirror.com.ph', 'manilatimes.net',
                  'manilastandard.net', 'sunstar.com.ph', 'onenews.ph'],
        },
        'names': {
            'A': ['department of trade and industry', 'bureau of customs', 'national privacy commission'],
            'B': ['philippine retailers association'],
            'C': ['inquirer', 'philippine star', 'philstar', 'rappler', 'manila bulletin', 'gma news', 'abs-cbn', 'businessworld', 'businessmirror', 'manila times'],
        },
    },
    'au': {
        'domains': {
            'A': ['gov.au'],
            'B': ['aboutamazon.com.au', 'choice.com.au', 'retail.org.au', 'auspost.com.au'],
            'C': ['abc.net.au', 'smh.com.au', 'theage.com.au', 'afr.com', 'news.com.au', 'theaustralian.com.au', '9news.com.au', '7news.com.au', 'sbs.com.au',
                  'insideretail.com.au', 'smartcompany.com.au', 'itnews.com.au', 'ragtrader.com.au', 'powerretail.com.au', 'theguardian.com'],
        },
        'names': {
            'A': ['accc', 'esafety commissioner', 'scamwatch'],
            'B': ['australian retailers association', 'australia post'],
            'C': ['sydney morning herald', 'australian financial review', 'news.com.au', 'the australian', '9news', '7news', 'sbs news', 'inside retail', 'smartcompany', 'the guardian'],
        },
    },
}
