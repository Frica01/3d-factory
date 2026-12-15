import trimesh,numpy as np,hashlib,json,os,math
from scipy.spatial import cKDTree
from PIL import Image
from trimesh.visual.material import PBRMaterial
import argparse
from pathlib import Path
parser=argparse.ArgumentParser(description='Build an experimental layered-feather phoenix GLB from the retained CC0 Mint asset.')
parser.add_argument('--input',required=True);parser.add_argument('--output',required=True);parser.add_argument('--report',required=True);parser.add_argument('--manifest',default=None)
args=parser.parse_args();SRC=str(Path(args.input));OUT=str(Path(args.output));REPORT=str(Path(args.report))
Path(OUT).parent.mkdir(parents=True,exist_ok=True);Path(REPORT).parent.mkdir(parents=True,exist_ok=True)
MANIFEST=Path(args.manifest) if args.manifest else Path(SRC).parent/'manifest.json'
manifest=json.loads(MANIFEST.read_text())
source_sha=hashlib.sha256(Path(SRC).read_bytes()).hexdigest()
if manifest.get('sha256')!=source_sha: raise SystemExit('source GLB SHA256 does not match retained manifest')
if 'CC0' not in manifest.get('license',''): raise SystemExit('retained source manifest does not declare CC0')
base=next(iter(trimesh.load(SRC,force='scene',process=False).geometry.values())).copy();base.visual.material.doubleSided=True;V0=base.vertices;N0=base.vertex_normals
BV=[];BF=[];BUV=[];count=0;skip=0
W=256;H=256;arr=np.zeros((H,W,3),dtype=np.uint8)
for y in range(H):
 t=y/(H-1)
 if t<.55:col=np.array([125,30,22])*(1-t/.55)+np.array([205,72,27])*(t/.55)
 else:col=np.array([205,72,27])*(1-(t-.55)/.45)+np.array([255,178,63])*((t-.55)/.45)
 for x in range(W):
  u=x/(W-1);v=abs(u-.5)*2;phase=(t-.20*v)/.085
  barb=-.035 if abs((phase%1)-.5)<.04 else 0
  rachis=.10*math.exp(-((v/.055)**2));edge=1-.10*v
  arr[y,x]=np.clip(col*(edge+rachis+barb),0,255)
tex=Image.fromarray(arr,'RGB')

def blade(path,normals,width,T=10,C=7):
 global count
 path=np.asarray(path);normals=np.asarray(normals);cross=np.linspace(-1,1,C);o=len(BV);top=[];bot=[]
 for i,t in enumerate(np.linspace(0,1,T)):
  tan=path[min(i+1,T-1)]-path[max(i-1,0)];tan/=max(np.linalg.norm(tan),1e-9);n=normals[i];n=n/max(np.linalg.norm(n),1e-9);lat=np.cross(n,tan);lat=lat/max(np.linalg.norm(lat),1e-9)
  profile=0.04+0.96*min(1.0,(max(t,0)**.34)*(max(1-t,0)**.82)*2.0)
  w=width*profile
  for u in cross:
   p=path[i]+lat*(u*w)
   h=.004+.009*profile*(1-.42*abs(u))+.0015*math.exp(-(u/.18)**2)*profile
   top.append(p+n*h);bot.append(p-n*.0015);BUV.append([(u+1)/2,t])
 BV.extend(top);BV.extend(bot);BUV.extend([[(u+1)/2,t] for t in np.linspace(0,1,T) for u in cross])
 for i in range(T-1):
  for j in range(C-1):
   a=o+i*C+j;b=a+1;c=a+C;d=c+1;BF.extend([[a,c,d],[a,d,b]])
   ab=o+T*C+i*C+j;bb=ab+1;cb=ab+C;db=cb+1;BF.extend([[ab,db,cb],[ab,bb,db]])
 for i in range(T-1):
  for edge in [0,C-1]:
   a=o+i*C+edge;b=o+(i+1)*C+edge;ab=o+T*C+i*C+edge;bb=o+T*C+(i+1)*C+edge;BF.extend([[a,ab,bb],[a,bb,b]])
 for et in [0,T-1]:
  row=o+et*C;br=o+T*C+et*C
  for j in range(C-1):BF.extend([[row+j,row+j+1,br+j+1],[row+j,br+j+1,br+j]])
 count+=1

# 12 carefully spaced wing feathers per wing and per visible side.
for side in [-1,1]:
 for face_sign in [1,-1]:
  mask=(N0[:,2]*face_sign>.38)&(V0[:,0]*side>.24)&(V0[:,1]>-.20)&(V0[:,1]<.90);ids=np.flatnonzero(mask)
  if len(ids)<100:continue
  tree=cKDTree(V0[ids][:,:2])
  anchors=[]
  for x in [.48,.60,.72,.82]:
   for y in [.15,.35]:anchors.append((x,y,.16,.024,.78,.62))
  for x in [.36,.50,.64,.76]:
   for y in [-.06,.08]:anchors.append((x,y,.13,.020,.70,-.71))
  for ai,(x,y,length,width,dx,dy) in enumerate(anchors):
   d0,ii=tree.query([side*x,y],k=1)
   if d0>.055:skip+=1;continue
   root=V0[ids[ii]].copy();direction=np.array([side*dx,dy]);direction/=np.linalg.norm(direction)
   fan=((ai%4)-1.5)*.03;c,s=math.cos(fan),math.sin(fan);direction=np.array([c*direction[0]-s*direction[1],s*direction[0]+c*direction[1]])
   target=root[:2]+direction*length;_,it=tree.query(target,k=1);tip=V0[ids[it]].copy()
   if np.linalg.norm(tip[:2]-root[:2])<.05:skip+=1;continue
   path=[]
   for t in np.linspace(0,1,10):
    pxy=root[:2]*(1-t)+tip[:2]*t;_,j=tree.query(pxy,k=1);vid=ids[j];p=V0[vid].copy();p[:2]=pxy;p[2]+=face_sign*.026;path.append(p)
   path=np.asarray(path)
   for k in range(1,9):path[k]=.2*path[k-1]+.6*path[k]+.2*path[k+1]
   blade(path,np.tile([0.,0.,float(face_sign)],(10,1)),width)
# Five curved tail plumes with varied length/shape.
for i,tipx in enumerate([-.30,-.16,0,.16,.30]):
 root=np.array([tipx*.18,-.34,.19]);control=np.array([tipx*.52,-.53,.20]);tip=np.array([tipx,-(.78 if abs(tipx)>.2 else .86),.15])
 path=[]
 for t in np.linspace(0,1,12):path.append((1-t)**2*root+2*(1-t)*t*control+t*t*tip)
 blade(np.asarray(path),np.tile([0.,0.,1.],(12,1)),.040 if i==2 else .034,T=12,C=7)

vanes=trimesh.Trimesh(vertices=np.asarray(BV),faces=np.asarray(BF),process=False);vanes.visual=trimesh.visual.TextureVisuals(uv=np.asarray(BUV,dtype=np.float32),material=PBRMaterial(name='phoenix-individual-feathers',baseColorTexture=tex,baseColorFactor=[255,255,255,255],metallicFactor=.01,roughnessFactor=.82,doubleSided=True));vanes.vertex_normals=np.asarray(vanes.vertex_normals,dtype=np.float32)
scene=trimesh.Scene();scene.add_geometry(base,geom_name='original-fire-phoenix',node_name='phoenix-body-and-wings');scene.add_geometry(vanes,geom_name='individual-3d-feathers',node_name='wing-and-tail-feathers')
out=OUT;scene.export(out,file_type='glb');loaded=trimesh.load(out,force='scene',process=False)
r={'candidate':'ZHUQUE-FEATHER-REFINE-X','source_sha256':source_sha,'source_manifest':str(MANIFEST.name),'source_manifest_license':manifest.get('license'),'source_geometry_sha256':hashlib.sha256(np.asarray(base.vertices).tobytes()+np.asarray(base.faces).tobytes()).hexdigest(),'source_license':'CC0-1.0','source_artifact_run_id':49359075963,'material_correction':'doubleSided=true, matching retained exhibition baseline','output_sha256':hashlib.sha256(open(out,'rb').read()).hexdigest(),'bytes':os.path.getsize(out),'source_triangles':len(base.faces),'feather_triangles':len(vanes.faces),'total_triangles':sum(len(m.faces) for m in loaded.geometry.values()),'feather_count':count,'skipped':skip,'tail_plumes':5,'design':'asymmetric feather profile, restrained vane barbs, five curved tail plumes; no bright wire-ribbon details','limitations':['visual candidate; software render only','target browser/mobile GPU and final art acceptance not measured']}
open(REPORT,'w').write(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps(r,ensure_ascii=False,indent=2))
