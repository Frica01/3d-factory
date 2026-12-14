"""Four Signs: pinned TripoSR CPU reconstruction, four images, one model load."""
import hashlib, json, sys, os, types, time, traceback, zipfile
from pathlib import Path
R=Path(__file__).resolve().parent.parent
E=R/"outputs";E.mkdir(exist_ok=True)
IDS=("qinglong","baihu","zhuque","xuanwu")
INPUT_SHA={"qinglong":"edd84c6b3f20a17a12d0bec6f5e113d011207a59e974a7de9680af94a5420150","baihu":"04687162102654c8d0b9309df2785976e079c7a9da1fef8afc272bd00a3e6a6c","zhuque":"993aeec8c581fa46a4b1d6cbc2107c803fc69fdfb32ea4ef37fc176a62da90ff","xuanwu":"3ebd3f9a2466211ed34a6c1092f7a644f8988f64728fee5b71ee72af0477cbfa"}
ZIP_SHA="95ba56e0a44e0e84e5afdecee67738854f9e74e6abc17df5621233ea55a878d0"
REV="5b521936b01fbe1890f6f9baed0254ab6351c04a"
DINO="f205d5d8e640a89a2b8ef0369670dfc37cc07fc2"
CODE="107cefdc244c39106fa830359024f6a2f1c78871"
LOCK={"model.ckpt":"429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee","config.yaml":"74ca708ce086bf68e97709ea6b3d91f14717921c04691e84043f0eb8fcc68e62","dino-config.json":"b87c0270b97db085fd82cf114a761fd0f62ae7914fbd407c752a2260646b689c"}
report={"status":"started","device":"cpu","model_revision":REV,"code_revision":CODE,"dino_revision":DINO,"assets":[]}
def sha(p):
 h=hashlib.sha256()
 with open(p,"rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def check(p,expected):
 if sha(p)!=expected:raise ValueError("SHA256 mismatch: "+str(p))
def save():
 (E/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False))
def inputs():
 from PIL import Image
 import io
 p=R/"four-signs-inputs.zip";check(p,ZIP_SHA)
 result={}
 with zipfile.ZipFile(p) as z:
  expected={"inputs/"+n+".png" for n in IDS}|{"inputs.json"}
  assert len(z.infolist())==5 and set(z.namelist())==expected
  assert sum(i.file_size for i in z.infolist())<2*1024*1024
  for n in IDS:
   b=z.read("inputs/"+n+".png")
   assert hashlib.sha256(b).hexdigest()==INPUT_SHA[n]
   im=Image.open(io.BytesIO(b));assert im.size==(512,512) and im.mode=="RGB"
   result[n]=im.copy()
 report["inputs_sha256"]=INPUT_SHA;report["input_archive_sha256"]=ZIP_SHA;save()
 return result
def main():
 images=inputs()
 if "--check-inputs" in sys.argv:
  report["status"]="inputs_verified";save();return
 import numpy as np, torch, trimesh, fast_simplification
 from skimage.measure import marching_cubes
 from huggingface_hub import hf_hub_download
 from omegaconf import OmegaConf
 torch.set_num_threads(min(4,os.cpu_count() or 1));report["torch"]=torch.__version__
 cfg=Path(hf_hub_download("stabilityai/TripoSR","config.yaml",revision=REV))
 wt=Path(hf_hub_download("stabilityai/TripoSR","model.ckpt",revision=REV))
 dino=Path(hf_hub_download("facebook/dino-vitb16","config.json",revision=DINO))
 for p,k in [(cfg,"config.yaml"),(wt,"model.ckpt"),(dino,"dino-config.json")]:check(p,LOCK[k])
 report["verified_model_files"]=LOCK;save()
 def unused(*a,**k):raise RuntimeError("unused optional extension in CPU path")
 stub=types.ModuleType("torchmcubes");stub.marching_cubes=unused;sys.modules["torchmcubes"]=stub
 stub=types.ModuleType("rembg");stub.remove=unused;stub.new_session=unused;sys.modules["rembg"]=stub
 sys.path.insert(0,str(R/"_triposr"))
 from tsr.system import TSR
 import tsr.models.tokenizers.image as tokenizer_image
 tokenizer_image.hf_hub_download=lambda **k:str(dino) if k=={"repo_id":"facebook/dino-vitb16","filename":"config.json"} else unused()
 config=OmegaConf.load(cfg);OmegaConf.resolve(config);model=TSR(config)
 ckpt=torch.load(wt,map_location="cpu",weights_only=True,mmap=True)
 model.load_state_dict(ckpt,strict=True,assign=True);del ckpt
 model.eval();model.renderer.set_chunk_size(4096)
 n=96;rad=float(model.renderer.cfg.radius);a=torch.linspace(-rad,rad,n);grid=torch.cartesian_prod(a,a,a)
 for name,im in images.items():
  rec={"id":name,"status":"started"};report["assets"].append(rec);save();start=time.monotonic()
  try:
   with torch.inference_mode():
    codes=model([im],device="cpu");assert torch.isfinite(codes).all()
    dens=model.renderer.query_triplane(model.decoder,grid,codes[0])["density_act"].reshape(n,n,n).cpu().numpy()
    assert np.isfinite(dens).all() and dens.min()<25<dens.max()
    v,f,_,_=marching_cubes(dens,25.,spacing=(2*rad/(n-1),)*3,allow_degenerate=False);v-=rad
    mesh=trimesh.Trimesh(vertices=v,faces=f,process=True)
    def export(m,label):
     if m.volume<0:m.invert()
     col=model.renderer.query_triplane(model.decoder,torch.tensor(m.vertices.copy(),dtype=torch.float32),codes[0])["color"].cpu().numpy()
     assert np.isfinite(col).all()
     m.visual.vertex_colors=np.column_stack([np.clip(col,0,1)*255,np.ones(len(col))*255]).astype(np.uint8)
     p=E/(name+"-"+label+".glb");p.write_bytes(m.export(file_type="glb"))
     try:
      s=trimesh.load(p,force="scene");re=next(iter(s.geometry.values()))
      assert len(re.faces)==len(m.faces) and np.isfinite(re.vertices).all() and re.area_faces.min()>0 and len(re.visual.vertex_colors)==len(re.vertices)
     except Exception:p.unlink(missing_ok=True);raise
     return {"sha256":sha(p),"bytes":p.stat().st_size,"triangles":len(m.faces),"vertices":len(m.vertices),"bounds":m.bounds.tolist(),"watertight":bool(m.is_watertight),"winding":bool(m.is_winding_consistent)}
    rec["master"]=export(mesh,"MASTER");save()
    try:
     if len(mesh.faces)>12000:
      v2,f2=fast_simplification.simplify(mesh.vertices.copy(),mesh.faces.copy(),target_count=12000)
      light=trimesh.Trimesh(vertices=v2,faces=f2,process=True)
     else:light=mesh.copy()
     rec["light"]=export(light,"LIGHT")
    except Exception as e:rec["light_error"]=str(e)
    rec["status"]="generated_pending_art_review"
  except Exception as e:
   rec.update(status="failed",error=str(e));(E/(name+"-traceback.txt")).write_text(traceback.format_exc())
  rec["seconds"]=time.monotonic()-start;save();print(name,rec["status"],flush=True)
 report["status"]="generated_pending_art_review" if all(a["status"]=="generated_pending_art_review" for a in report["assets"]) and len(report["assets"])==4 else "partial_or_failed";save()
 if report["status"]=="partial_or_failed":raise RuntimeError("Some beasts failed; retain artifact")
if __name__=="__main__":
 try:main()
 except Exception as e:
  if report["status"]!="partial_or_failed":report.update(status="blocked_or_failed",error=str(e))
  (E/"traceback.txt").write_text(traceback.format_exc());save();raise
