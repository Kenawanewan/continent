"""Import public RSS metadata only; the publisher serves the full articles."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse, urljoin
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
import re
import json, xml.etree.ElementTree as ET
import struct, zlib, math

FEED = 'https://legrandcontinent.eu/fr/feed/'
SITE = Path(__file__).resolve().parents[1]/'site'

def valid_url(url):
    p = urlparse(url or '')
    return p.scheme == 'https' and p.hostname == 'legrandcontinent.eu'

def parse_feed(raw):
    root = ET.fromstring(raw)
    items = []
    for node in root.findall('./channel/item'):
        title = (node.findtext('title') or '').strip()
        link = (node.findtext('link') or '').strip()
        if not title or not valid_url(link):
            continue
        try:
            date = parsedate_to_datetime(node.findtext('pubDate')).astimezone(timezone.utc).isoformat()
        except (ValueError, TypeError, AttributeError):
            continue
        row = dict(title=title, url=link, date=date, categories=[c.text.strip() for c in node.findall('category') if c.text])
        for child in node:
            if child.tag in ('{http://search.yahoo.com/mrss/}thumbnail','{http://search.yahoo.com/mrss/}content','enclosure'):
                url = child.get('url','')
                if valid_url(url) and (child.tag.endswith('thumbnail') or child.get('medium')=='image' or child.get('type','').startswith('image/')):
                    row['image'] = url
                    break
        items.append(row)
    if not items:
        raise RuntimeError('No valid RSS entries; keep previous deployment')
    return items

def icon(n):
    def chunk(t, data):
        return struct.pack('>I',len(data))+t+data+struct.pack('>I',zlib.crc32(t+data)&0xffffffff)
    rows=[]
    for y in range(n):
        row=bytearray([0])
        for x in range(n):
            dx=x/n-.47;dy=y/n-.49
            r=math.hypot(dx,dy)
            a=abs(math.atan2(dy,dx))
            c=(246,243,235) if (.145<r<.215 and a>.65) or math.hypot(x/n-.71,y/n-.675)<.035 else (50,90,75)
            row.extend(c)
        rows.append(row)
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',n,n,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows)))+chunk(b'IEND',b'')
    (SITE/f'icon-{n}.png').write_bytes(png)

BASE='https://legrandcontinent.eu/fr/'
SECTIONS={
    'Régions': {'Europe':'geo/europe/'},
    'Thèmes': {'Politique':'themes/politique/','Économie':'themes/economie/'},
    'Formats': {'Entretiens':'entretiens/','Études':'etudes/','Dimanches':'dimanches/'}
}
REGIONS={'Afriques Subsahariennes','Amériques','Asie Intermédiaire','Asie Orientale','Asie septentrionale','Bulles','Centres','Europe','Indo-Pacifique','Méditerranée','Monde','Nordiques'}
THEMES={'Anthropologie','Arts','Démographie','Doctrines de la Chine de Xi Jinping','Données qui changent la donne','Droit','Économie','Élections','Énergie et environnement','Genre','Guerre','Histoire','In Memoriam','Livres','Numérique','Politique','Religion','Santé publique','Science','Sécurité','Sport','Suds','Urbanisme'}
FORMATS={'Pièces de doctrines','Brèves','Perspectives sur l’actualité','Études','Entretiens','Archives et discours','Comptes-rendus','Histoire en images','Dimanches'}
def article_url(u):
    return valid_url(u) and re.match(r'^/fr/\d{4}/\d{2}/\d{2}/[^/]+/?
    with urlopen(Request(FEED,headers={'User-Agent':'ContinentPersonalReader/1.0 (RSS metadata only)','Accept':'application/rss+xml, application/xml, text/xml, */*'}),timeout=30) as resp:
        data=resp.read(10_000_001)
    if len(data)>10_000_000: raise RuntimeError('Feed too large')
    rss=parse_feed(data)
    merged={}
    for row in rss:
        if article_url(row['url']):
            row['url']='https://legrandcontinent.eu'+urlparse(row['url']).path.rstrip('/')+'/'
        merged[row['url']]=row
    home=safe_listing(BASE); discover(home); add_listing(merged,home)
    selected=[(label,urljoin(BASE,SECTIONS[group][label])) for group,label in [('Régions','Europe'),('Thèmes','Politique'),('Thèmes','Économie'),('Formats','Entretiens'),('Formats','Études'),('Formats','Dimanches')]]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for (label,url),links in zip(selected,pool.map(safe_listing,[u for _,u in selected])):
            add_listing(merged,links,label)
    items=sorted(merged.values(),key=lambda row:row['date'],reverse=True)[:100]
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(enrich,[row for row in items if not row.get('image')][:36]))
    sections={group:[{'name':label,'url':urljoin(BASE,path)} for label,path in entries.items()] for group,entries in SECTIONS.items()}
    (SITE/'feed.js').write_text('window.CONTINENT_FEED='+json.dumps({'demo':False,'updated':datetime.now(timezone.utc).isoformat(),'items':items,'sections':sections},ensure_ascii=False)+';\n',encoding='utf-8')
    for n in (192,512): icon(n)
    print(f'{len(items)} publications')

if __name__=='__main__': main()
,urlparse(u).path)
def image_url(u):
    return valid_url(u) and '/wp-content/uploads/' in urlparse(u).path
def clean(s): return ' '.join(s.split())
class Listing(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.a=None; self.head=0; self.links=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='a':
            self.a={'url':urljoin(BASE,a.get('href','')),'text':[],'heading':[],'image':None}; self.head=0
        elif self.a:
            if tag in ('h1','h2','h3','h4'): self.head+=1
            if tag=='img':
                for key in ('data-src','data-lazy-src','src'):
                    u=urljoin(BASE,a.get(key,''))
                    if image_url(u): self.a['image']=u; break
    def handle_data(self,d):
        if self.a:
            self.a['text'].append(d)
            if self.head: self.a['heading'].append(d)
    def handle_endtag(self,tag):
        if self.a and tag in ('h1','h2','h3','h4'): self.head=max(0,self.head-1)
        if tag=='a' and self.a:
            self.links.append(self.a); self.a=None; self.head=0
class HeadImage(HTMLParser):
    def __init__(self): super().__init__(); self.image=None
    def handle_starttag(self,tag,attrs):
        if tag=='meta':
            a=dict(attrs)
            if a.get('property')=='og:image' or a.get('name')=='twitter:image':
                u=urljoin(BASE,a.get('content',''))
                if image_url(u) and not self.image: self.image=u
def public_page(url):
    with urlopen(Request(url,headers={'User-Agent':'ContinentPersonalReader/1.1 (public metadata only)'}),timeout=12) as res:
        return res.read(2_000_000).decode('utf-8','replace')
def listing(url):
    parser=Listing(); parser.feed(public_page(url)); return parser.links
def discover(links):
    for a in links:
        label=clean(' '.join(a['text'])); u=a['url']; path=urlparse(u).path
        if not valid_url(u) or article_url(u) or not path.startswith('/fr/'): continue
        group='Régions' if label in REGIONS else 'Thèmes' if label in THEMES else 'Formats' if label in FORMATS else None
        if group and path!='/fr/': SECTIONS[group][label]=path.removeprefix('/fr/')
def add_listing(items, links, section=None):
    for a in links:
        u=a['url']
        if not article_url(u): continue
        u='https://legrandcontinent.eu'+urlparse(u).path.rstrip('/')+'/'
        title=clean(' '.join(a['heading'] or a['text']))
        if u not in items:
            if len(title)<12 or len(title)>220 or title.lower() in ('lire la suite','lire plus'): continue
            d=urlparse(u).path.split('/')[2:5]
            try: day=datetime.strptime('-'.join(d),'%Y-%m-%d').replace(tzinfo=timezone.utc).isoformat()
            except ValueError: continue
            items[u]={'url':u,'title':title,'date':day,'categories':[]}
        row=items[u]
        if section and section not in row['categories']: row['categories'].append(section)
        if a['image'] and not row.get('image'): row['image']=a['image']
def enrich(row):
    if row.get('image'): return
    try:
        # Only parse public preview metadata, never save article text.
        parser=HeadImage(); parser.feed(public_page(row['url']).split('</head>',1)[0])
        if parser.image: row['image']=parser.image
    except Exception as e: print('Image unavailable:',row['url'],type(e).__name__)
def safe_listing(url):
    try: return listing(url)
    except Exception as e: print('Listing unavailable:',url,type(e).__name__); return []
def main():
    with urlopen(Request(FEED,headers={'User-Agent':'ContinentPersonalReader/1.0 (RSS metadata only)','Accept':'application/rss+xml, application/xml, text/xml, */*'}),timeout=30) as resp:
        data=resp.read(10_000_001)
    if len(data)>10_000_000: raise RuntimeError('Feed too large')
    items=parse_feed(data)
    (SITE/'feed.js').write_text('window.CONTINENT_FEED='+json.dumps({'demo':False,'updated':datetime.now(timezone.utc).isoformat(),'items':items},ensure_ascii=False)+';\n',encoding='utf-8')
    for n in (192,512): icon(n)
    print(f'{len(items)} publications')

if __name__=='__main__': main()
