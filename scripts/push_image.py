"""Daemonless image build: base python:3.12-slim (already in ACR as assistant:base) + one app layer.

usage: python push_image.py <registry> <refresh_token> <project_dir> <site_dir> <tag>
"""
import gzip, hashlib, io, json, sys, tarfile
from pathlib import Path

import httpx

reg, refresh, project, site, tag = sys.argv[1:6]
repo = "assistant"
base = f"https://{reg}"

tok = httpx.post(f"{base}/oauth2/token", data={
    "grant_type": "refresh_token", "service": reg,
    "scope": f"repository:{repo}:pull,push", "refresh_token": refresh,
}, timeout=60).raise_for_status().json()["access_token"]
c = httpx.Client(headers={"Authorization": f"Bearer {tok}"}, timeout=600)

OCI_M = "application/vnd.oci.image.manifest.v1+json"
ACCEPT = ",".join([OCI_M, "application/vnd.oci.image.index.v1+json",
                   "application/vnd.docker.distribution.manifest.v2+json",
                   "application/vnd.docker.distribution.manifest.list.v2+json"])

def manifest(ref):
    r = c.get(f"{base}/v2/{repo}/manifests/{ref}", headers={"Accept": ACCEPT}).raise_for_status()
    return r.json()

m = manifest("base")
if "manifests" in m:  # index: pick linux/amd64
    d = next(x["digest"] for x in m["manifests"]
             if x.get("platform", {}).get("os") == "linux" and x["platform"].get("architecture") == "amd64")
    m = manifest(d)
cfg = c.get(f"{base}/v2/{repo}/blobs/{m['config']['digest']}", follow_redirects=True).raise_for_status().json()

# app layer
raw = io.BytesIO()
def add(tf, src: Path, arc: str):
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if any(part in ("__pycache__", "bin") for part in rel.parts[:1]) or "__pycache__" in rel.parts:
            continue
        ti = tf.gettarinfo(str(p), arcname=f"{arc}/{rel.as_posix()}")
        ti.uid = ti.gid = 0; ti.uname = ti.gname = ""; ti.mtime = 0
        ti.mode = 0o755 if p.is_dir() else 0o644
        with (open(p, "rb") if p.is_file() else io.BytesIO()) as f:
            tf.addfile(ti, f if p.is_file() else None)
with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tf:
    add(tf, Path(site), "usr/local/lib/python3.12/site-packages")
    for d in ("app", "data"):
        add(tf, Path(project) / d, f"app/{d}")
raw_b = raw.getvalue()
gz_b = gzip.compress(raw_b, mtime=0)
diff_id = "sha256:" + hashlib.sha256(raw_b).hexdigest()

cfg["rootfs"]["diff_ids"].append(diff_id)
cfg.setdefault("history", []).append({"created_by": "app layer"})
cc = cfg["config"]
cc.update({"WorkingDir": "/app", "User": "10001", "ExposedPorts": {"8000/tcp": {}},
           "Cmd": ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]})
cc.pop("Entrypoint", None)
cfg_b = json.dumps(cfg, separators=(",", ":")).encode()

def upload(data: bytes) -> str:
    dg = "sha256:" + hashlib.sha256(data).hexdigest()
    if c.head(f"{base}/v2/{repo}/blobs/{dg}").status_code == 200:
        return dg
    loc = c.post(f"{base}/v2/{repo}/blobs/uploads/").raise_for_status().headers["Location"]
    url = loc if loc.startswith("http") else base + loc
    c.put(url, params={"digest": dg}, content=data,
          headers={"Content-Type": "application/octet-stream"}).raise_for_status()
    return dg

layer_dg = upload(gz_b)
cfg_dg = upload(cfg_b)
layers = [{**l, "mediaType": l["mediaType"].replace("vnd.docker.image.rootfs.diff.tar.gzip", "vnd.oci.image.layer.v1.tar+gzip")} for l in m["layers"]]
layers.append({"mediaType": "application/vnd.oci.image.layer.v1.tar+gzip", "digest": layer_dg, "size": len(gz_b)})
new = {"schemaVersion": 2, "mediaType": OCI_M,
       "config": {"mediaType": "application/vnd.oci.image.config.v1+json", "digest": cfg_dg, "size": len(cfg_b)},
       "layers": layers}
c.put(f"{base}/v2/{repo}/manifests/{tag}", content=json.dumps(new).encode(),
      headers={"Content-Type": OCI_M}).raise_for_status()
print(f"pushed {reg}/{repo}:{tag} layer {len(gz_b)/1e6:.1f} MB")
