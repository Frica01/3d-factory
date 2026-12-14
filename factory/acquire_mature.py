import concurrent.futures, hashlib, json, re, struct, urllib.request, urllib.parse, pathlib
from html.parser import HTMLParser
O=pathlib.Path('mature-output'); O.mkdir(exist_ok=True)
S={'qinglong':('chinese-dragon',None),'baihu':('white-tiger','dd1b743b6dea0cbe3a15bfca59d196c17d67ec603ec23a41dab27aa9d0682e8a'),'zhuque':('flying-bald-eagle',None),'xuanwu-turtle':('alligator-snapping-turtle','339b4c38fd2c51f565758be7fb2e3b7095cf90212f54b4dc29caa8b87ab6dd41'),'xuanwu-snake':('sidewinder-rattlesnake','2b7acf37dbf68ebd3ba862be34005936be5e6adcdc45a9f6ed9c203f229d446a')}
def check(u):
 p=urllib.parse.urlsplit(u)
 if p.scheme!='https' or p.hostname not in {'mint.gg','www.mint.gg','cdn.mint.gg'} or p.username or p.password or p.port not in (None,443): raise ValueError('unapproved URL')
class Redirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  check(newurl);return super().redirect_request(req,fp,code,msg,headers,newurl)
def get(u,limit):
 check(u)
 with urllib.request.build_opener(Redirect()).open(urllib.request.Request(u,headers={'User-Agent':'FourSignsAssetReview/1.0','Accept-Encoding':'identity'}),timeout=18) as r:
  check(r.geturl())
  if int(r.headers.get('Content-Length','0'))>limit:raise ValueError('too large')
  b=r.read(limit+1)
  if len(b)>limit:raise ValueError('too large')
  return b,r.geturl()
class Page(HTMLParser):
 def __init__(self):super().__init__();self.urls=[];self.words=[]
 def handle_starttag(self,t,a):
  if t=='model-viewer':
   u=dict(a).get('src','')
   if re.fullmatch(r'https://cdn\.mint\.gg/owned-artifacts/[a-f0-9]{64}',u):self.urls.append(u)
 def handle_data(self,d):self.words.append(d)
def sha(b):return hashlib.sha256(b).hexdigest()
def job(item):
 name,(slug,pin)=item;url='https://mint.gg/free-3d-models/'+slug;r={'id':name,'source':url}
 if not pin:return dict(r,status='held',error='no independently verified direct URL; no retry')
 try:
  html,actual=get(url,2*1024**2);p=Page();p.feed(html.decode('utf8','replace'))
  if not re.search(r'CC0\s*1\.0',' '.join(p.words),re.I):raise ValueError('missing CC0 1.0 declaration')
  urls=['https://cdn.mint.gg/owned-artifacts/'+pin] if pin else []
  r['url_evidence']='publisher indexed model-viewer URL, fixed pin; current source page CC0 checked'
  if len(urls)!=1:raise ValueError('unique approved asset not found')
  b,final=get(urls[0],4*1024**2)
  if len(b)<28 or struct.unpack_from('<4sII',b)!=(b'glTF',2,len(b)):raise ValueError('not GLB2')
  n,k=struct.unpack_from('<II',b,12)
  if k!=0x4e4f534a or n%4 or n+28>len(b):raise ValueError('bad JSON chunk')
  j=json.loads(b[20:20+n]);size,kind=struct.unpack_from('<II',b,20+n)
  if kind!=0x004e4942 or 28+n+size!=len(b):raise ValueError('bad BIN chunk')
  if len(j.get('buffers',[]))!=1 or 'uri' in j['buffers'][0] or not 0<=size-j['buffers'][0]['byteLength']<=3:raise ValueError('external buffer')
  if any('uri' in x or 'bufferView' not in x for x in j.get('images',[])):raise ValueError('external image')
  if not j.get('meshes'):raise ValueError('no mesh')
  for v in j.get('bufferViews',[]):
   if v.get('buffer')!=0 or v.get('byteOffset',0)<0 or v['byteLength']<0 or v.get('byteOffset',0)+v['byteLength']>j['buffers'][0]['byteLength']:raise ValueError('invalid view')
  (O/(name+'.glb')).write_bytes(b);(O/(name+'-source.html')).write_bytes(html)
  r.update(status='candidate',license_claim='publisher CC0 1.0',sha256=sha(b),page_sha256=sha(html),bytes=len(b),asset_url=final,images=len(j.get('images',[])),extensions=j.get('extensionsRequired',[]))
 except Exception as e:r.update(status='blocked',error=str(e))
 print(json.dumps(r),flush=True);return r
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(job,S.items()))
(O/'receipt.json').write_text(json.dumps(rows,indent=2))
