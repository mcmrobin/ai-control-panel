"""Models: Ollama's library, what's installed, and whether each fits here.

Read-only except pull() and delete(), which talk to the local Ollama server
over its HTTP API (no sudo). Runs as you.

ollama.com has no public catalog API, so the library is read from its web
pages (like Android Studio's download page in versions.py) and cached in
~/.cache/ai-control-panel. If the site's layout changes the Models page says
the library couldn't be read; installed models keep working.
"""
import html
import json
import os
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import hardware

GB = 1e9
USER_AGENT = "ai-control-panel"
# servers.apply() points this at the server chosen on the Services page.
OLLAMA_API = "http://127.0.0.1:11434"
LIBRARY_URL = "https://ollama.com/library"
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                         "ai-control-panel")
LIBRARY_TTL = 24 * 3600
TAGS_TTL = 7 * 24 * 3600
# Exact sizes are fetched up front for this many of the most popular models;
# the rest are estimated until you open them.
PREFETCH = 80

CAPABILITIES = ["tools", "thinking", "vision", "embedding", "audio"]


# --------------------------------------------------------------- cache ----

def _cache_path(name):
    return os.path.join(CACHE_DIR, name)


def _cache_get(name, ttl):
    p = _cache_path(name)
    try:
        if time.time() - os.path.getmtime(p) < ttl:
            with open(p) as f:
                return json.load(f)
    except (OSError, ValueError):
        pass
    return None


def _cache_put(name, data):
    p = _cache_path(name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, p)


def _fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


# ------------------------------------------------------ library pages ----

def _text(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", s)).strip()


def _count(s):
    """"49.7M" -> 49700000."""
    m = re.match(r"([\d.]+)\s*([KMB]?)", s.strip())
    if not m:
        return 0
    return int(float(m.group(1)) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[m.group(2)])


def parse_library(page):
    """Models from ollama.com/library, most popular first (the page's order)."""
    models = []
    blocks = re.split(r'<a href="/library/', page)[1:]
    for b in blocks:
        m = re.match(r'([a-z0-9._-]+)" class="group w-full', b)
        if not m:
            continue
        b = b[:b.find("</a>")]
        name = m.group(1)
        desc = re.search(r"<p class=\"max-w-lg[^\"]*\">(.*?)</p>", b, re.S)
        caps = re.findall(r"text-indigo-600[^>]*>\s*([^<]+?)\s*<", b)
        sizes = re.findall(r"text-blue-600[^>]*>\s*([^<]+?)\s*<", b)
        pulls = re.search(r"<span\s*>([\d.]+[KMB]?)</span>\s*<span[^>]*>&nbsp;Pulls", b)
        updated = re.search(r'title="([A-Z][a-z]{2} \d+, \d{4})[^"]*">\s*<span[^>]*>Updated', b)
        models.append({
            "name": name,
            "description": _text(desc.group(1)) if desc else "",
            "capabilities": [c for c in caps if c],
            "sizes": sizes,
            "pulls": _count(pulls.group(1)) if pulls else 0,
            "updated": updated.group(1) if updated else "",
        })
    return models


def parse_tags(name, page):
    """Every tag on a model's tags page: {"tag", "size", "context", "input"}.

    An alias that covers several builds shows a range ("4.6GB - 7.5GB"); the
    smaller one is the build Ollama pulls on Linux.
    """
    tags, seen = [], set()
    pat = re.compile(
        r'href="/library/' + re.escape(name) + r':([^"]+)" class="md:hidden(?:(?!href=).)*?'
        r'font-mono">\s*\w+\s*</span>\s*•\s*([\d.]+)\s*([KMGT]?B)(?:\s*-\s*[\d.]+\s*[KMGT]?B)?\s*•\s*([\w.]+)\s+context window'
        r'(?:\s*•\s*(?:<[^>]+>\s*)*([A-Za-z, ]+?) input)?', re.S)
    for m in pat.finditer(page):
        tag = m.group(1)
        if tag in seen:
            continue
        seen.add(tag)
        mult = {"B": 1, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12}[m.group(3)]
        tags.append({"tag": tag, "size": int(float(m.group(2)) * mult),
                     "context": m.group(4), "input": (m.group(5) or "Text").strip()})
    return tags


def library(force=False):
    """The library list, from cache when fresh. Raises if it can't be read."""
    if not force:
        cached = _cache_get("library.json", LIBRARY_TTL)
        if cached:
            return cached
    models = parse_library(_fetch(LIBRARY_URL))
    if len(models) < 20:
        raise RuntimeError("ollama.com/library didn't look as expected")
    _cache_put("library.json", models)
    return models


def tags(name, force=False):
    """Exact tags for one model (cached for a week).

    Dropped: cloud tags (run on ollama.com, not here) and MLX builds
    (mlx, mxfp8, nvfp4), which only Ollama on Apple Silicon runs.
    """
    key = f"tags/{name}.json"
    if not force:
        cached = _cache_get(key, TAGS_TTL)
        if cached is not None:
            return cached
    result = [t for t in parse_tags(name, _fetch(f"{LIBRARY_URL}/{name}/tags"))
              if not re.search(r"cloud|mlx|mxfp|nvfp", t["tag"])]
    _cache_put(key, result)
    return result


def cached_tags(name):
    return _cache_get(f"tags/{name}.json", TAGS_TTL)


def prefetch_tags(models, limit=PREFETCH, workers=4):
    """Fetch exact sizes for the most popular models not cached yet."""
    todo = [m["name"] for m in models[:limit] if cached_tags(m["name"]) is None]
    if not todo:
        return 0

    def one(n):
        for attempt in range(2):
            try:
                tags(n)
                return 1
            except Exception:
                time.sleep(1)
        return 0
    with ThreadPoolExecutor(workers) as ex:
        return sum(ex.map(one, todo))


# ----------------------------------------------------- sizes and fit ----

def params_from_label(label):
    """"7b" -> 7e9, "22m" -> 22e6, "8x7b" -> ~45e9, "e4b" -> None (unknown)."""
    m = re.fullmatch(r"(?:(\d+)x)?([\d.]+)([bm])", label.lower())
    if not m:
        return None
    n = float(m.group(2)) * (1e9 if m.group(3) == "b" else 1e6)
    if m.group(1):  # mixture of experts: experts share some weights
        n *= int(m.group(1)) * 0.8
    return n


def estimate_size(label):
    """Rough download size of the default (4-bit) build, from the size label."""
    p = params_from_label(label)
    if p is None:
        return None
    return int(p * 0.62 + 0.05 * GB)


def is_moe(tag):
    """Tags like "30b-a3b": 30B weights, ~3B used per word (much faster)."""
    return bool(re.search(r"(?:^|-)a[\d.]+b(?:-|$)", tag)) or bool(re.match(r"\d+x", tag))


def need_memory(size):
    """Memory to run a model of this download size at Ollama's default
    context: the weights plus the conversation cache and working buffers."""
    return size * 1.05 + 0.5 * GB


# Fit levels, best first. The Models page shows these as badges.
FIT_LABELS = {
    "gpu": "Fast",       # all on the GPU
    "ok": "Runs",        # some or all on the CPU, still comfortable
    "slow": "Slow",      # fits, but most of it on the CPU
    "big": "Too big",    # more than this machine's memory
    "disk": "No space",  # fits in memory, not on disk
}


def fit(size, hw, moe=False):
    """How a model of `size` bytes runs here: (level, one-line reason)."""
    if not size:
        return ("ok", "size unknown: open it to see exact sizes")
    b = hw["budget"]
    need = need_memory(size)
    if need > b["total"]:
        return ("big", f"needs about {hardware.human(need)}; this machine has "
                       f"{hardware.human(b['total'])} for models")
    if size > hw["storage"]["free"]:
        return ("disk", f"{hardware.human(size)} download, "
                        f"{hardware.human(hw['storage']['free'])} free")
    if b["gpu"] and need <= b["gpu"]:
        return ("gpu", "fits entirely on your GPU")
    on_cpu = need - b["gpu"]
    where = "part on your GPU, the rest on the CPU" if b["gpu"] else "on the CPU"
    # Speed on the CPU is limited by memory bandwidth: every word reads all
    # the weights there, except for mixture-of-experts models.
    if moe or on_cpu <= 5 * GB:
        return ("ok", f"runs {where}" + (" (mixture of experts, so quicker than its size)" if moe else ""))
    return ("slow", f"runs {where}; expect a few words per second")


def rows(models, hw):
    """One row per model and size label, with size (exact when known) and fit."""
    out = []
    for rank, m in enumerate(models):
        exact = {t["tag"]: t for t in (cached_tags(m["name"]) or [])}
        labels = m["sizes"] or ["latest"]
        for label in labels:
            t = exact.get(label) or (exact.get("latest") if len(labels) == 1 else None)
            size = t["size"] if t else estimate_size(label)
            moe = is_moe(label) or any(is_moe(k) and k.startswith(label + "-") for k in exact)
            level, why = fit(size, hw, moe)
            out.append({
                "model": m["name"], "label": label, "tag": f"{m['name']}:{label}",
                "size": size, "exact": bool(t), "moe": moe, "fit": level, "why": why,
                "rank": rank, "pulls": m["pulls"], "description": m["description"],
                "capabilities": m["capabilities"], "context": t["context"] if t else None,
            })
    return out


# --------------------------------------------------------- Ollama API ----

def _api(path, body=None, method=None, timeout=10):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(OLLAMA_API + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw.strip() else {}


def running():
    try:
        _api("/api/version", timeout=2)
        return True
    except Exception:
        return False


def installed():
    """Installed models: name, size, parameter size, quantization, loaded."""
    models = _api("/api/tags").get("models", [])
    loaded = {m["name"]: m for m in _api("/api/ps").get("models", [])}
    out = []
    for m in models:
        d = m.get("details") or {}
        ps = loaded.get(m["name"])
        gpu_share = None
        if ps and ps.get("size"):
            gpu_share = ps.get("size_vram", 0) / ps["size"]
        out.append({"name": m["name"], "size": m.get("size", 0),
                    "params": d.get("parameter_size", ""), "quant": d.get("quantization_level", ""),
                    "family": d.get("family", ""), "loaded": bool(ps), "gpu_share": gpu_share})
    return out


def delete(name):
    _api("/api/delete", {"model": name}, method="DELETE")


def pull(name, progress, cancel):
    """Download a model, calling progress(done_bytes, total_bytes, status).

    Stops early when cancel (a threading.Event) is set; Ollama keeps the
    finished parts, so pulling again resumes.
    """
    req = urllib.request.Request(OLLAMA_API + "/api/pull",
                                 data=json.dumps({"model": name, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    layers = {}
    with urllib.request.urlopen(req, timeout=60) as r:
        for line in r:
            if cancel.is_set():
                return False
            if not line.strip():
                continue
            ev = json.loads(line)
            if ev.get("error"):
                raise RuntimeError(ev["error"])
            if ev.get("digest") and ev.get("total"):
                layers[ev["digest"]] = (ev.get("completed", 0), ev["total"])
            done = sum(c for c, _ in layers.values())
            total = sum(t for _, t in layers.values())
            progress(done, total, ev.get("status", ""))
            if ev.get("status") == "success":
                return True
    return True


if __name__ == "__main__":
    hw = hardware.detect()
    lib = library()
    print(len(lib), "models;", prefetch_tags(lib), "tag pages fetched")
    for r in rows(lib, hw)[:40]:
        print(f"{r['tag']:28} {hardware.human(r['size']):>9}{'' if r['exact'] else '~'} "
              f"{FIT_LABELS[r['fit']]:8} {r['why']}")
