#!/usr/bin/env python3
"""Structural GLB checks; not the Khronos glTF Validator."""
import argparse,json,struct,sys,hashlib
from pathlib import Path
import numpy as np
import trimesh
p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--report',required=True);a=p.parse_args()
path=Path(a.input);raw=path.read_bytes();checks=[];errors=[]
def check(name,ok,detail):
 checks.append({'name':name,'status':'PASS' if ok else 'FAIL','detail':detail})
 if not ok:errors.append(name)
if len(raw)>=20:
 magic,version,total=struct.unpack_from('<4sII',raw,0);check('glb_header',magic==b'glTF' and version==2 and total==len(raw),{'magic':magic.decode('ascii','replace'),'version':version,'declared_length':total,'actual_length':len(raw)})
 off=12;chunks=[]
 try:
  while off<len(raw):
   n,typ=struct.unpack_from('<I4s',raw,off);off+=8;chunks.append({'length':n,'type':typ.decode('ascii','replace'),'offset':off});off+=n
  check('chunk_bounds',off==len(raw) and len(chunks)>=2 and chunks[0]['type']=='JSON' and chunks[1]['type'] in ('BIN','BIN\u0000'),chunks)
  doc=json.loads(raw[chunks[0]['offset']:chunks[0]['offset']+chunks[0]['length']]);bin_length=chunks[1]['length']
  check('embedded_resources',not any('uri' in x for x in doc.get('buffers',[])) and not any('uri' in x for x in doc.get('images',[])),{'buffers':len(doc.get('buffers',[])),'images':len(doc.get('images',[]))})
  check('buffer_bounds',all(x.get('byteLength',0)<=bin_length for x in doc.get('buffers',[])),{'binary_chunk_bytes':bin_length})
  check('standard_extensions',not doc.get('extensionsRequired'),{'extensionsUsed':doc.get('extensionsUsed',[]),'extensionsRequired':doc.get('extensionsRequired',[])})
 except Exception as e:doc={};check('glb_json_parse',False,str(e))
else:doc={};check('glb_header',False,'file shorter than GLB header')
try:
 s=trimesh.load(str(path),force='scene',process=False);geoms=list(s.geometry.values());tri=sum(len(m.faces) for m in geoms)
 finite=indices=areas=uv=normals=True;textures=[];bounds=[]
 for m in geoms:
  finite &= bool(np.isfinite(m.vertices).all())
  indices &= bool(m.faces.size==0 or (m.faces.min()>=0 and m.faces.max()<len(m.vertices)))
  areas &= bool(np.isfinite(m.area_faces).all() and np.all(m.area_faces>1e-12))
  mat=getattr(m.visual,'material',None);tex=getattr(mat,'baseColorTexture',None) if mat else None
  uv &= (tex is None or (m.visual.uv is not None and len(m.visual.uv)==len(m.vertices)))
  vn=np.asarray(m.vertex_normals);normals &= bool(np.isfinite(vn).all() and (len(vn)==0 or np.all(np.linalg.norm(vn,axis=1)>.5)))
  bounds.append(m.bounds.tolist())
  if tex is not None:textures.append(list(tex.size))
 check('geometry_finite',finite,'all positions finite')
 check('indices_in_range',indices,'all face indices valid')
 check('nondegenerate_triangles',areas,'all triangle areas > 1e-12')
 check('uv_channels',uv,'all textured meshes have UV coordinates')
 check('vertex_normals',normals,'all normals finite and normalized')
 check('mesh_count',len(geoms)==2,{'meshes':len(geoms),'triangles':tri,'bounds':bounds})
 check('triangle_budget',tri==34778,{'triangles':tri,'expected':34778})
 check('embedded_basecolor_textures',len(textures)>=1,{'texture_sizes':textures})
except Exception as e:
 tri=None;check('trimesh_load',False,repr(e))
report={'asset':'ZHUQUE-FEATHER-REFINE-X','file':path.name,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'triangle_count':tri,'checks':checks,'decision':'PASS_STRUCTURAL_ONLY' if not errors else 'FAIL','not_claimed':['Khronos glTF Validator','Three.js target-browser visual acceptance','real GPU/mobile performance','final art approval']}
Path(a.report).parent.mkdir(parents=True,exist_ok=True);Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False,indent=2));sys.exit(1 if errors else 0)
