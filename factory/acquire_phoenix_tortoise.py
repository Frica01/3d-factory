import concurrent.futures, hashlib, json, pathlib, re, struct, time, urllib.parse, urllib.request
from html.parser import HTMLParser
OUT=pathlib.Path("phoenix-tortoise-output");OUT.mkdir(exist_ok=True)
SOURCES={
 "phoenix":{"page":"https://stuffin3d.com/en/model/phoenix-rising","host":"stuffin3d.com","expected_triangles":29804,"label":"Rising Phoenix · CC0 · 2K PBR"},
 "tortoise":{"page":"https://www.innerscene.com/tools/library/3d-parts/tortoise-3617729e","host":"www.innerscene.com","expected_triangles":None,"label":"Tortoise · CC0"}
}
def safe(u,host):
 p=urllib.parse.urlsplit(u)
 if p.scheme!="https" or p.hostname!=host or p.username or p.password or p.port not in (None,443):raise ValueError("unapproved host/url: "+u)
 return u
class Links(HTMLParser):
 def __init__(self):super().__init__();self.links=[];self.text=[];self.attrs=[]
 def handle_starttag(self,t,a):
  d=dict(a); self.attrs.append(d)
  for k,v in d.items():
   if isinstance(v,str) and any(x in v.lower() for x in (".glb","download","tortoise","phoenix")): self.links.append((t,k,v))
 def handle_data(self,d):self.text.append(d)
class Redirect(urllib.request.HTTPRedirectHandler):
 def __init__(self,host):super().__init__();self.host=host
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  safe(newurl,self.host);return super().redirect_request(req,fp,code,msg,headers,newurl)
def get(url,host,limit):
 safe(url,host)
 op=urllib.request.build_opener(Redirect(host))
 req=urllib.request.Request(url,headers={"User-Agent":"FourSigns-CC0-Asset-Audit/1.0","Accept-Encoding":"identity"})
 with op.open(req,timeout=25) as r:
  safe(r.geturl(),host);n=int(r.headers.get("Content-Length","0") or 0)
  if n>limit:raise ValueError("too large")
  b=r.read(limit+1)
  if len(b)>limit or (n and len(b)!=n):raise ValueError("size mismatch/too large")
  return b,r.geturl()
def sha(b):return hashlib.sha256(b).hexdigest()
def facts(b):
 if len(b)<28:raise ValueError("short GLB")
 magic,ver,total=struct.unpack_from("<4sII",b)
 if magic!=b"glTF" or ver!=2 or total!=len(b):raise ValueError("bad GLB header")
 jl,jt=struct.unpack_from("<II",b,12)
 if jt!=0x4e4f534a or jl%4:raise ValueError("bad JSON chunk")
 d=json.loads(b[20:20+jl]);bo=20+jl
 bl,bt=struct.unpack_from("<II",b,bo)
 if bt!=0x004e4942 or bo+8+bl!=len(b):raise ValueError("bad BIN chunk")
 if any("uri" in x for x in d.get("buffers",[])+d.get("images",[])):raise ValueError("external resource")
 tri=0
 for m in d.get("meshes",[]):
  for p in m.get("primitives",[]):
   if "indices" in p:tri+=d["accessors"][p["indices"]]["count"]//3
   else:tri+=d["accessors"][p["attributes"]["POSITION"]]["count"]//3
 return {"version":ver,"bytes":len(b),"triangles":tri,"meshes":len(d.get("meshes",[])),"materials":len(d.get("materials",[])),"textures":len(d.get("textures",[])),"images":len(d.get("images",[]))}
def extract_candidate(html,host,kind,parser):
 c=[]
 # URLs embedded directly in HTML/JSON
 for raw in re.findall(r'https?[^\\"\'\\s<>]+',html):
  u=raw.replace('\\u0026','&').replace('\\/','/')
  if '.glb' in u.lower():
   try:c.append(safe(u,host))
   except:pass
 for t,k,v in parser.links:
  low=v.lower()
  if '.glb' in low or 'download' in low:
   if v.startswith('/'):v='https://'+host+v
   try:c.append(safe(v,host))
   except:pass
 # JSON data attributes and common API keys
 for key in ['downloadUrl','download_url','glbUrl','glb_url','fileUrl','file_url','originalUrl','original_url']:
  for v in re.findall(r'["\\']'+key+r'["\\']\\s*:\\s*["\\']([^"\\']+)["\\']',html):
   v=v.replace('\\u0026','&').replace('\\/','/')
   if v.startswith('/'):v='https://'+host+v
   try:c.append(safe(v,host))
   except:pass
 c=list(dict.fromkeys(c))
 # Prefer direct .glb, and for phoenix HD/original version.
 c=[u for u in c if '.glb' in u.lower()]
 if kind=='phoenix':
  c=sorted(c,key=lambda u:(0 if 'hd' in u.lower() or 'original' in u.lower() else 1,len(u)))
 return c
def one(item):
 kind,s=SOURCES[item];r={"id":kind,"page":s["page"],"status":"failed"}
 try:
  html,_=get(s["page"],s["host"],4*1024*1024);text=html.decode("utf-8","replace");p=Links();p.feed(text)
  if "CC0" not in text.upper():raise ValueError("page does not declare CC0")
  candidates=extract_candidate(text,s["host"],kind,p);r["candidate_urls"]=candidates[:20]
  if not candidates:raise ValueError("no direct GLB link found in source HTML")
  errors=[]
  for u in candidates[:8]:
   try:
    data,final=get(u,s["host"],40*1024*1024);f=facts(data)
    if f["triangles"]<5000:raise ValueError("unexpected low triangle count")
    if s["expected_triangles"] and abs(f["triangles"]-s["expected_triangles"])>20:raise ValueError("triangle count differs from publisher page")
    folder=OUT/kind;folder.mkdir(exist_ok=True);(folder/(kind+".glb")).write_bytes(data);(folder/"source-page.html").write_bytes(html)
    r.update(status="verified-candidate",license="CC0 (publisher page declaration)",download_url=final,sha256=sha(data),glb=f,bytes=len(data));break
   except Exception as e:errors.append(str(e))
  if r["status"]=="failed":raise ValueError("; ".join(errors))
 except Exception as e:r["error"]=repr(e)
 print(json.dumps(r,ensure_ascii=False),flush=True);return r
start=time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:rows=list(ex.map(one,SOURCES))
(OUT/"receipt.json").write_text(json.dumps({"elapsed_seconds":round(time.time()-start,2),"assets":rows},ensure_ascii=False,indent=2))
if any(x["status"]!="verified-candidate" for x in rows):raise SystemExit(2)
