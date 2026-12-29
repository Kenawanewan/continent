"""Import public RSS metadata only; the publisher serves the full articles."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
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

def main():
    with urlopen(Request(FEED,headers={'User-Agent':'ContinentPersonalReader/1.0 (RSS metadata only)','Accept':'application/rss+xml, application/xml, text/xml, */*'}),timeout=30) as resp:
        data=resp.read(10_000_001)
    if len(data)>10_000_000: raise RuntimeError('Feed too large')
    items=parse_feed(data)
    (SITE/'feed.js').write_text('window.CONTINENT_FEED='+json.dumps({'demo':False,'updated':datetime.now(timezone.utc).isoformat(),'items':items},ensure_ascii=False)+';\n',encoding='utf-8')
    for n in (192,512): icon(n)
    print(f'{len(items)} publications')

if __name__=='__main__': main()
