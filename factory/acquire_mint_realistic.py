import concurrent.futures,hashlib,json,pathlib,struct,time,urllib.parse,urllib.request
OUT=pathlib.Path("mint-realistic-output");OUT.mkdir(exist_ok=True)
SLUGS=["chinese-dragon","fire-phoenix-bird","sulcata-tortoise"]
ALLOWED_CDN={"cdn.mint.gg"}
def get(url,hosts,limit):
 p=urllib.parse.urlsplit(url)
 if p.scheme!="https" or p.hostname not in hosts or p.username or p.password or p.port not in (None,443):raise ValueError("unapproved URL "+url)
 req=urllib.request.Request(url,headers={"User-Agent":"FourSigns-MintCC0-Audit/1.0","Accept-Encoding":"identity"})
 with urllib.request.urlopen(req,timeout=25) as r:
  q=urllib.parse.urlsplit(r.geturl())
  if q.scheme!="https" or q.hostname not in hosts:raise ValueError("redirect host rejected "+r.geturl())
  n=int(r.headers.get("Content-Length","0") or 0)
  if n>limit:raise ValueError("too large")
  b=r.read(limit+1)
  if len(b)>limit or (n and len(b)!=n):raise ValueError("size mismatch")
  return b,r.geturl()
def sha(b):return hashlib.sha256(b).hexdigest()
def validate(b):
 if len(b)<28:raise ValueError("short GLB")
 magic,ver,total=struct.unpack_from("<4sII",b,0)
 if magic!=b"glTF" or ver!=2 or total!=len(b):raise ValueError("bad GLB header")
 jl,jt=struct.unpack_from("<II",b,12)
 if jt!=0x4e4f534a or jl%4:raise ValueError("bad JSON chunk")
 d=json.loads(b[20:20+jl]);off=20+jl;bl,bt=struct.unpack_from("<II",b,off)
 if bt!=0x004e4942 or off+8+bl!=len(b):raise ValueError("bad BIN chunk")
 if any("uri" in x for x in d.get("buffers",[])+d.get("images",[])):raise ValueError("external resource")
 tris=0
 for m in d.get("meshes",[]):
  for p in m.get("primitives",[]):
   if "indices" in p:tris+=d["accessors"][p["indices"]]["count"]//3
   else:tris+=d["accessors"][p["attributes"]["POSITION"]]["count"]//3
 return {"bytes":len(b),"triangles":tris,"meshes":len(d.get("meshes",[])),"materials":len(d.get("materials",[])),"textures":len(d.get("textures",[])),"images":len(d.get("images",[]))}
def main():
 readme,_=get("https://raw.githubusercontent.com/mintdotgg/free-3d-models/main/README.md",{"raw.githubusercontent.com"},1024*1024)
 if b"CC0" not in readme.upper():raise ValueError("official repo README has no CC0 declaration")
 cat,_=get("https://raw.githubusercontent.com/mintdotgg/free-3d-models/main/catalog.json",{"raw.githubusercontent.com"},12*1024*1024)
 rows=json.loads(cat);(OUT/"catalog.json").write_bytes(cat);(OUT/"repo-README.md").write_bytes(readme)
 def one(slug):
  row=next((x for x in rows if x.get("slug")==slug),None)
  if not row:raise ValueError("slug missing from official catalog: "+slug)
  if row.get("style")!="realistic":raise ValueError("not marked realistic")
  url=row["glbUrl"];p=urllib.parse.urlsplit(url)
  if p.hostname not in ALLOWED_CDN or not p.path.startswith("/owned-artifacts/"):raise ValueError("catalog URL outside approved CDN")
  data,final=get(url,ALLOWED_CDN,20*1024*1024);facts=validate(data)
  if len(data)!=int(row["glbBytes"]) or facts["triangles"]!=int(row["triangles"]):raise ValueError("catalog geometry/byte mismatch")
  folder=OUT/slug;folder.mkdir(exist_ok=True);(folder/(slug+".glb")).write_bytes(data)
  rec={"slug":slug,"name":row["name"],"license":"CC0 1.0 per official Mint model catalog/repository","style":row["style"],"description":row["description"],"source":row["url"],"download_url":final,"catalog_sha256":sha(cat),"sha256":sha(data),"facts":facts,"catalog":{k:row.get(k) for k in ["triangles","glbBytes","dimensionsMeters","textures","materials"]}}
  (folder/"manifest.json").write_text(json.dumps(rec,ensure_ascii=False,indent=2))
  print(json.dumps(rec,ensure_ascii=False),flush=True);return rec
 start=time.time()
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:result=list(ex.map(one,SLUGS))
 (OUT/"receipt.json").write_text(json.dumps({"elapsed_seconds":round(time.time()-start,2),"assets":result},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
