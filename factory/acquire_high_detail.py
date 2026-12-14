import concurrent.futures, hashlib, json, os, pathlib, re, struct, time, urllib.parse, urllib.request
OUT=pathlib.Path("high-detail-output"); OUT.mkdir(exist_ok=True)
MODELS={"qinglong":"chinese-dragon","baihu":"white-tiger","zhuque":"eagle","xuanwu-turtle":"sea-turtle","xuanwu-snake":"snake"}
ALLOWED={"grab3d.com","www.grab3d.com"}
def safe_url(url,slug=None):
 p=urllib.parse.urlsplit(url)
 if p.scheme!="https" or p.hostname not in ALLOWED or p.username or p.password or p.port not in (None,443): raise ValueError("unapproved URL: "+url)
 if slug and not p.path.startswith("/dl/"+slug+"/"): raise ValueError("unexpected download path")
 return url
class Redirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  p=urllib.parse.urlsplit(newurl)
  if p.scheme!="https" or p.hostname not in ALLOWED or p.port not in (None,443): raise ValueError("redirect outside approved Grab3D hosts: "+newurl)
  return super().redirect_request(req,fp,code,msg,headers,newurl)
OPENER=urllib.request.build_opener(Redirect())
def get(url,limit,slug=None):
 safe_url(url,slug)
 req=urllib.request.Request(url,headers={"User-Agent":"FourSigns-CC0-Asset-Audit/1.0","Accept":"application/json, model/gltf-binary, */*","Accept-Encoding":"identity"})
 with OPENER.open(req,timeout=30) as r:
  safe_url(r.geturl(),slug)
  n=int(r.headers.get("Content-Length","0") or 0)
  if n>limit: raise ValueError("content-length exceeds limit")
  data=r.read(limit+1)
  if len(data)>limit: raise ValueError("download exceeds limit")
  if n and len(data)!=n: raise ValueError("short read")
  return data,r.geturl()
def sha(b): return hashlib.sha256(b).hexdigest()
def validate_glb(data):
 if len(data)<28: raise ValueError("short GLB")
 magic,version,total=struct.unpack_from("<4sII",data,0)
 if magic!=b"glTF" or version!=2 or total!=len(data): raise ValueError("invalid GLB header")
 jlen,jtype=struct.unpack_from("<II",data,12)
 if jtype!=0x4E4F534A or jlen%4 or 20+jlen+8>len(data): raise ValueError("invalid JSON chunk")
 doc=json.loads(data[20:20+jlen].decode("utf-8"))
 blen,btype=struct.unpack_from("<II",data,20+jlen)
 if btype!=0x004E4942 or 28+jlen+blen!=len(data): raise ValueError("invalid BIN chunk")
 if any("uri" in x for x in doc.get("buffers",[])): raise ValueError("external buffer reference")
 if any("uri" in x for x in doc.get("images",[])): raise ValueError("external image reference")
 if not doc.get("meshes"): raise ValueError("no mesh")
 tri=0
 for mesh in doc["meshes"]:
  for prim in mesh.get("primitives",[]):
   if "indices" in prim:
    ai=doc["accessors"][prim["indices"]]
    if ai.get("type")!="SCALAR" or ai["count"]%3: raise ValueError("non-triangle index stream")
    tri+=ai["count"]//3
   else:
    ai=doc["accessors"][prim["attributes"]["POSITION"]]
    tri+=ai["count"]//3
 for bv in doc.get("bufferViews",[]):
  off=bv.get("byteOffset",0); ln=bv["byteLength"]
  if bv.get("buffer",0)!=0 or off<0 or ln<0 or off+ln>doc["buffers"][0]["byteLength"]: raise ValueError("invalid bufferView")
 return {"version":version,"bytes":len(data),"triangles":tri,"meshes":len(doc["meshes"]),"materials":len(doc.get("materials",[])),"textures":len(doc.get("textures",[])),"images":len(doc.get("images",[])),"extensionsRequired":doc.get("extensionsRequired",[])}
def one(item):
 name,slug=item; rec={"id":name,"slug":slug,"status":"failed"}
 try:
  api,apiurl=get("https://grab3d.com/api/v1/models/"+slug+".json",2*1024*1024)
  model=json.loads(api.decode("utf-8")); license=model.get("license")
  if license not in ("CC0-1.0","CC0 1.0","CC0"): raise ValueError("license is not explicitly CC0: "+str(license))
  if model.get("tier")!="high-detail": raise ValueError("model tier is not high-detail")
  specs=model.get("specs") or {}
  if int(specs.get("texturePx",0))<4096: raise ValueError("model does not declare 4K textures")
  files=model.get("files") or []
  matches=[f for f in files if f.get("format")=="glb" and f.get("variant")=="full"]
  if len(matches)!=1: raise ValueError("expected exactly one full GLB")
  f=matches[0]; url=safe_url(f["url"],slug)
  data,final=get(url,55*1024*1024,slug)
  facts=validate_glb(data)
  if int(f.get("bytes",0)) and len(data)!=int(f["bytes"]): raise ValueError("API byte count mismatch")
  if facts["triangles"]<250000: raise ValueError("unexpectedly low triangle count")
  folder=OUT/name; folder.mkdir(exist_ok=True)
  (folder/(slug+".glb")).write_bytes(data)
  (folder/"model-api.json").write_bytes(api)
  manifest=None; license_text=None
  for fn,lim in [("manifest.json",1024*1024),("LICENSE.txt",256*1024)]:
   try:
    d,_=get("https://grab3d.com/dl/"+slug+"/"+fn,lim,slug)
    (folder/fn).write_bytes(d)
    if fn=="manifest.json": manifest=json.loads(d.decode("utf-8"))
    else: license_text=d.decode("utf-8","replace")
   except Exception as e:
    (folder/(fn+".fetch-error.txt")).write_text(str(e))
  if license_text and "CC0" not in license_text.upper(): raise ValueError("license text does not contain CC0")
  rec.update(status="verified-candidate",license=license,source=model.get("page"),origin=model.get("origin"),tier=model.get("tier"),specs=specs,download_url=final,sha256=sha(data),api_sha256=sha(api),glb=facts,manifest_verified=manifest is not None,license_text_verified=bool(license_text and "CC0" in license_text.upper()),bytes=len(data))
 except Exception as e: rec["error"]=repr(e)
 print(json.dumps(rec,ensure_ascii=False),flush=True); return rec
start=time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex: rows=list(ex.map(one,MODELS.items()))
receipt={"provider":"Grab3D static JSON API v1","policy":"Only explicit CC0-1.0, high-detail, >=4K full GLB assets; source URLs and redirects restricted to grab3d.com","elapsed_seconds":round(time.time()-start,2),"assets":rows}
(OUT/"receipt.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
failed=[r for r in rows if r["status"]!="verified-candidate"]
print("RESULT",sum(r["status"]=="verified-candidate" for r in rows),"/",len(rows),"verified")
if failed: raise SystemExit(2)
