"""Hugging Face Hub: list models, download them, and list the ones you have.
No GTK here.

A model on Hugging Face comes in one of two formats, and each runs on the
server it was built for (the panel never serves a model on the other):
- GGUF files, built for llama.cpp, which Ollama runs. They download through
  Ollama itself (`hf.co/<repo>:<quantization>`) and show up with your other
  Ollama models.
- Transformers weights (safetensors), built for Hugging Face's Transformers
  library. They download into Hugging Face's own cache
  (~/.cache/huggingface/hub, the layout every Hugging Face tool reads) and
  run on the Hugging Face server (`transformers serve`).

Gated models (whose makers ask you to accept a license on huggingface.co
first) need a Hugging Face sign-in, which the panel doesn't do yet: they're
listed, but can't be downloaded here.
"""
import json
import os
import re
import shutil
import urllib.parse
import urllib.request

import catalog
import origins

HUB = "https://huggingface.co"
CACHE = os.path.join(os.environ.get("HF_HOME") or os.path.join(
    os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "huggingface"), "hub")
LIST_TTL = 6 * 3600
LIST_LIMIT = 300
UA = "ai-control-panel"
# Quantizations, best default first: Q4_K_M is the usual balance of size and quality.
GGUF_PREFERRED = ["Q4_K_M", "Q4_K_S", "IQ4_XS", "Q4_0", "Q5_K_M", "Q6_K", "Q8_0", "Q3_K_M", "Q3_K_L"]
# Bytes per parameter for each weight type of a Transformers model.
DTYPE_BYTES = {"F64": 8, "F32": 4, "BF16": 2, "F16": 2, "F8_E4M3": 1, "F8_E5M2": 1, "I8": 1,
               "U8": 1, "I32": 4, "I64": 8, "I16": 2}
TASKS = ("text-generation", "image-text-to-text")
# Files a Transformers model needs; weights in other formats are skipped.
_SKIP = re.compile(r"(^|/)(onnx|openvino|coreml|runs|original|gguf)/|\.(gguf|bin|pt|pth|h5|msgpack|"
                   r"onnx|ot|tflite|mlmodel|ckpt|png|jpg|jpeg|gif|mp4|pdf)$", re.I)


def _get(path, timeout=20):
    req = urllib.request.Request(HUB + path, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _params(m):
    if m.get("gguf", {}).get("total"):
        return m["gguf"]["total"]
    return (m.get("safetensors") or {}).get("total")


def _row(m):
    """One listing entry, in the shape the Models page uses."""
    tags = m.get("tags") or []
    fmt = "gguf" if "gguf" in tags or m.get("gguf") else (
        "transformers" if m.get("safetensors") or m.get("library_name") == "transformers" else None)
    params = _params(m)
    if fmt == "gguf":
        size = params * 0.6 if params else None        # about Q4_K_M: 4.8 bits a parameter
    elif fmt == "transformers" and m.get("safetensors"):
        p = m["safetensors"].get("parameters") or {}
        size = sum(n * DTYPE_BYTES.get(t, 2) for t, n in p.items()) or None
    else:
        size = None
    caps = []
    if m.get("pipeline_tag") == "image-text-to-text":
        caps.append("vision")
    if "conversational" in tags:
        caps.append("chat")
    return {"repo": m["id"], "format": fmt, "params": params, "size": size,
            "downloads": m.get("downloads", 0), "likes": m.get("likes", 0),
            "gated": bool(m.get("gated")), "tags": tags, "capabilities": caps,
            "context": (m.get("gguf") or {}).get("context_length"),
            "license": next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), None),
            "origin": origins.hf_origin(m["id"], tags)}


def listing(search="", force=False):
    """The most downloaded chat models on Hugging Face (or those matching
    `search`) in a format the panel can serve. Cached for LIST_TTL."""
    key = "hf-list-" + (re.sub(r"[^a-z0-9]+", "-", search.lower()).strip("-") or "top") + ".json"
    cached = None if force else catalog._cache_get(key, LIST_TTL)
    if cached is None:
        found = {}
        for task in TASKS:
            q = {"pipeline_tag": task, "sort": "downloads", "direction": "-1",
                 "limit": str(LIST_LIMIT if not search else 100)}
            if search:
                q["search"] = search
            url = "/api/models?" + urllib.parse.urlencode(q) + "".join(
                f"&expand[]={e}" for e in ("downloads", "likes", "gguf", "safetensors", "gated",
                                           "tags", "library_name", "pipeline_tag"))
            for m in _get(url, timeout=30):
                if m["id"] not in found:
                    if m.get("gguf"):     # drop the chat template, it's large
                        m["gguf"] = {k: m["gguf"].get(k) for k in ("total", "context_length",
                                                                    "architecture")}
                    found[m["id"]] = m
        cached = sorted(found.values(), key=lambda m: -m.get("downloads", 0))
        catalog._cache_put(key, cached)
        origins.remember_hf({m["id"]: m.get("tags") or [] for m in cached})
    return [r for r in (_row(m) for m in cached) if r["format"]]


def files(repo):
    """[{"path", "size", "oid", "sha256"}] for the repo's main branch, and its commit."""
    info = _get(f"/api/models/{repo}/revision/main")
    tree = _get(f"/api/models/{repo}/tree/main?recursive=true")
    out = [{"path": f["path"], "size": (f.get("lfs") or {}).get("size", f.get("size", 0)),
            "oid": f.get("oid"), "sha256": (f.get("lfs") or {}).get("oid")}
           for f in tree if f.get("type") == "file"]
    return out, info.get("sha"), bool(info.get("gated"))


def gguf_quants(file_list):
    """{quantization: size} for a GGUF repo's single-file builds."""
    quants = {}
    for f in file_list:
        m = re.search(r"[.-]((?:I?Q\d[\w]*|F16|BF16|F32))\.gguf$", f["path"], re.I)
        if m and "/" not in f["path"] and "mmproj" not in f["path"].lower():
            quants[m.group(1).upper()] = f["size"]
    return quants


def default_quant(quants):
    return next((q for q in GGUF_PREFERRED if q in quants), min(quants, key=quants.get, default=None))


def ollama_name(repo, quant):
    """The name Ollama pulls a GGUF build from Hugging Face by."""
    return f"hf.co/{repo}:{quant}"


def transformers_files(file_list):
    """The files a Transformers model needs: config, tokenizer, safetensors weights."""
    has_st = any(f["path"].endswith(".safetensors") for f in file_list)
    return [f for f in file_list
            if not _SKIP.search(f["path"]) and not (has_st and f["path"].endswith(".bin"))
            and not f["path"].startswith(".")]


# -------------------------------------------------------------- downloads ----

def _repo_dir(repo):
    return os.path.join(CACHE, "models--" + repo.replace("/", "--"))


def download(repo, progress, cancel):
    """Download a Transformers model into Hugging Face's cache, calling
    progress(done_bytes, total_bytes, status). Resumes partial files; stops
    early when cancel is set. Returns True when complete."""
    file_list, commit, gated = files(repo)
    if gated:
        raise RuntimeError(f"{repo} is gated: its maker asks you to accept a license on "
                           "huggingface.co and sign in, which the panel doesn't do yet.")
    if not commit:
        raise RuntimeError(f"Couldn't read {repo}'s files")
    want = transformers_files(file_list)
    if not any(f["path"].endswith(".safetensors") for f in want):
        raise RuntimeError(f"{repo} has no safetensors weights for the Hugging Face server")
    total = sum(f["size"] for f in want)
    root = _repo_dir(repo)
    blobs, snap = os.path.join(root, "blobs"), os.path.join(root, "snapshots", commit)
    os.makedirs(blobs, exist_ok=True)
    os.makedirs(snap, exist_ok=True)
    done = 0
    for f in want:
        blob = os.path.join(blobs, f["sha256"] or f["oid"])
        if not (os.path.exists(blob) and os.path.getsize(blob) == f["size"]):
            part = blob + ".incomplete"
            have = os.path.getsize(part) if os.path.exists(part) else 0
            url = f"{HUB}/{repo}/resolve/{commit}/{urllib.parse.quote(f['path'])}"
            req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                       **({"Range": f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab" if have else "wb") as out:
                if have and r.status != 206:         # the server ignored the range: start over
                    out.truncate(0)
                    have = 0
                got = have
                while True:
                    if cancel.is_set():
                        return False
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
                    got += len(chunk)
                    progress(done + got, total, f"downloading {f['path']}")
            if os.path.getsize(part) != f["size"]:
                raise RuntimeError(f"{f['path']} didn't download completely; try again to resume")
            os.replace(part, blob)
        link = os.path.join(snap, f["path"])
        os.makedirs(os.path.dirname(link), exist_ok=True)
        if not os.path.lexists(link):
            os.symlink(os.path.relpath(blob, os.path.dirname(link)), link)
        done += f["size"]
        progress(done, total, "downloading")
    os.makedirs(os.path.join(root, "refs"), exist_ok=True)
    with open(os.path.join(root, "refs", "main"), "w") as fh:
        fh.write(commit)
    progress(total, total, "success")
    return True


def installed():
    """Transformers models in Hugging Face's cache: [{"repo", "size", "complete"}]."""
    out = []
    try:
        entries = os.listdir(CACHE)
    except OSError:
        return out
    for d in sorted(entries):
        if not d.startswith("models--"):
            continue
        root = os.path.join(CACHE, d)
        blobs = os.path.join(root, "blobs")
        size = 0
        try:
            size = sum(os.path.getsize(os.path.join(blobs, b)) for b in os.listdir(blobs))
        except OSError:
            pass
        snaps = os.path.join(root, "snapshots")
        weights = False
        for dirpath, _dirs, names in os.walk(snaps):
            weights = weights or any(n.endswith(".safetensors") for n in names)
        out.append({"repo": d[len("models--"):].replace("--", "/", 1), "size": size,
                    "complete": os.path.exists(os.path.join(root, "refs", "main")) and weights})
    return out


def delete(repo):
    root = _repo_dir(repo)
    if os.path.dirname(os.path.abspath(root)) != os.path.abspath(CACHE):
        raise ValueError(f"Not a model in Hugging Face's cache: {repo}")
    shutil.rmtree(root)


if __name__ == "__main__":
    rows = listing()
    print(len(rows), "models")
    for r in rows[:25]:
        print(f"{r['origin']['flag']:4} {r['format']:12} {catalog.hardware.human(r['size']):>9} "
              f"{'gated ' if r['gated'] else ''}{r['repo']}")
    print(installed())
