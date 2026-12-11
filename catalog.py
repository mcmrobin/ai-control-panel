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
import origins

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


# Coding tools (VS Code's chat, Ollama's docs) need at least a 64k-token
# context, so models are rated for that much.
CODING_CONTEXT = 65536
# Bytes per cached value for each context cache type (q8_0 and q4_0 store
# 32 values in 34 and 18 bytes).
KV_BYTES = {"f16": 2.0, "q8_0": 34 / 32, "q4_0": 18 / 32}


def rated_context(hw):
    """The context models are rated for: the one set for Ollama on this
    computer, but never less than what coding tools need."""
    return max((hw.get("ollama") or {}).get("context") or 0, CODING_CONTEXT)


def kv_cache_type(hw):
    """The context cache type Ollama uses here: a quantized cache only takes
    effect with flash attention, which the panel turns on with it."""
    o = hw.get("ollama") or {}
    return o.get("kv_cache", "f16") if o.get("flash") is not False else "f16"


def kv_from_info(info):
    """Context memory of an installed model, from the metadata /api/show
    returns: (bytes per token at f16, fixed bytes for sliding-window layers,
    longest context it was trained for). None when the metadata is unusual.

    Counts what makes long-context models cheap: few key/value heads, layers
    that share another layer's cache, sliding-window layers (they keep a
    fixed window, not the whole conversation), hybrid models where only every
    n-th layer has attention, and compressed (MLA) caches.
    """
    arch = info.get("general.architecture")
    if not arch:
        return None
    g = lambda k, d=None: info.get(f"{arch}.{k}", d)
    layers = g("block_count")
    heads = g("attention.head_count")
    if not layers or not heads:
        return None
    max_ctx = g("context_length")
    # A list gives each layer's count; models differ only in a few layers.
    kv_heads = g("attention.head_count_kv", heads)
    if isinstance(heads, list):
        heads = max(heads) or 1
    per_layer_heads = kv_heads if isinstance(kv_heads, list) else [kv_heads] * layers
    emb = g("embedding_length", 0)
    k_len = g("attention.key_length") or (emb // heads if emb else 128)
    v_len = g("attention.value_length") or k_len

    own = layers - (g("attention.shared_kv_layers") or 0)   # the rest reuse a cache
    lora = g("attention.kv_lora_rank")
    if lora:  # MLA: one compressed vector per token and layer
        per_token = own * (lora + (g("rope.dimension_count") or 64)) * 2
        return per_token, 0, max_ctx
    attn = [i for i in range(own) if per_layer_heads[i % len(per_layer_heads)]]
    interval = g("full_attention_interval")
    if interval:  # hybrid: only every n-th layer has attention
        attn = [i for i in attn if (i + 1) % interval == 0]
    pattern = g("attention.sliding_window_pattern")
    window = g("attention.sliding_window")
    swa = set()
    if window:
        if isinstance(pattern, list):
            swa = {i for i in attn if i < len(pattern) and pattern[i]}
        elif isinstance(pattern, int) and pattern > 1:  # every n-th layer is global
            swa = {i for i in attn if (i + 1) % pattern}
    k_swa = g("attention.key_length_swa") or k_len
    v_swa = g("attention.value_length_swa") or v_len
    heads_at = lambda i: per_layer_heads[i % len(per_layer_heads)]
    per_token = sum(heads_at(i) * (k_len + v_len) * 2 for i in attn if i not in swa)
    fixed = sum(heads_at(i) * (k_swa + v_swa) * 2 * window for i in swa)
    return per_token, fixed, max_ctx


def kv_estimate(size):
    """Bytes per token at f16 for a model we only know the download size of.
    Measured on common models (Llama 3.1 8B: 128 KB, Llama 3.2 3B: 112 KB,
    Llama 3 70B: 320 KB); this leans high so a model isn't rated too kindly.
    Installed models use their real metadata instead."""
    params = max(1e8, (size - 0.05 * GB) / 0.62)
    return 128 * 1024 * (params / 8e9) ** 0.5


def context_memory(size, hw, kv=None, max_ctx=None):
    """(bytes the context cache needs here, tokens it holds). kv is
    kv_from_info()'s (per token, fixed); None estimates it from the size.
    Ollama never gives a model more context than it was trained for."""
    ctx = rated_context(hw)
    if max_ctx:
        ctx = min(ctx, max_ctx)
    per_token, fixed = kv if kv else (kv_estimate(size), 0)
    scale = KV_BYTES.get(kv_cache_type(hw), 2.0) / 2
    return (per_token * ctx + fixed) * scale, ctx


def need_memory(size, ctx_bytes=0):
    """Memory to run a model of this download size: the weights, the context
    cache and working buffers. Checked against the buffers Ollama logs at a
    64k context with the 8-bit cache: Llama 3.1 8B 10.1 GB (formula 10.2);
    Gemma 4 E2B's context cache 220 MB (kv_from_info: 217 MB). (`ollama ps`
    reports less when part of a model is on the CPU, so it isn't used for this.)"""
    return size * 1.05 + ctx_bytes + 0.5 * GB


def parse_context(text):
    """"128K" -> 131072, "32K" -> 32768, "1M" -> 1048576; None if unreadable."""
    m = re.fullmatch(r"([\d.]+)\s*([KM]?)", (text or "").strip(), re.I)
    if not m:
        return None
    return int(float(m.group(1)) * {"": 1, "K": 1024, "M": 1024 ** 2}[m.group(2).upper()])


def ktokens(n):
    return f"{n // 1024}k" if n >= 1024 else str(n)


# Fit levels, best first. The Models page shows these as badges.
FIT_LABELS = {
    "gpu": "Fast",       # all on the GPU
    "ok": "Runs",        # some or all on the CPU, still comfortable
    "slow": "Slow",      # fits, but most of it on the CPU
    "big": "Too big",    # more than this machine's memory
    "disk": "No space",  # fits in memory, not on disk
    "server": "No server",  # its server can't run on this computer
}


def fit(size, hw, moe=False, kv=None, max_ctx=None):
    """How a model of `size` bytes runs here with the context coding tools
    need: (level, one-line reason). kv and max_ctx as for context_memory()."""
    if not size:
        return ("ok", "size unknown: open it to see exact sizes")
    b = hw["budget"]
    ctx_bytes, ctx = context_memory(size, hw, kv, max_ctx)
    need = need_memory(size, ctx_bytes)
    short = (f"; it only handles {ktokens(max_ctx)} tokens, short of the "
             f"{ktokens(CODING_CONTEXT)} coding tools need" if max_ctx and max_ctx < CODING_CONTEXT else "")
    with_ctx = (f"{hardware.human(need)} with a {ktokens(ctx)} context "
                f"({'' if kv else '≈'}{hardware.human(ctx_bytes)} of it for the context)")
    if need > b["total"]:
        return ("big", f"needs {with_ctx}; this machine has "
                       f"{hardware.human(b['total'])} for models" + short)
    if size > hw["storage"]["free"]:
        return ("disk", f"{hardware.human(size)} download, "
                        f"{hardware.human(hw['storage']['free'])} free")
    if b["gpu"] and need <= b["gpu"]:
        return ("gpu", f"fits entirely on your GPU: {with_ctx}" + short)
    on_cpu = need - b["gpu"]
    where = "part on your GPU, the rest on the CPU" if b["gpu"] else "on the CPU"
    # Speed on the CPU is limited by memory bandwidth: every word reads all
    # the weights there, except for mixture-of-experts models.
    if moe or on_cpu <= 5 * GB:
        return ("ok", f"runs {where}: {with_ctx}" +
                (" (mixture of experts, so quicker than its size)" if moe else "") + short)
    return ("slow", f"runs {where}: {with_ctx}; expect a few words per second" + short)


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
            max_ctx = parse_context(t["context"]) if t else None
            level, why = fit(size, hw, moe, max_ctx=max_ctx)
            out.append({
                "model": m["name"], "label": label, "tag": f"{m['name']}:{label}",
                "size": size, "exact": bool(t), "moe": moe, "fit": level, "why": why,
                "rank": rank, "pulls": m["pulls"], "description": m["description"],
                "capabilities": m["capabilities"], "context": t["context"] if t else None,
                "origin": origins.origin(m["name"]),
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


def show(name):
    """A model's metadata (architecture, heads, trained context) from /api/show."""
    return _api("/api/show", {"model": name}).get("model_info") or {}


def installed():
    """Installed models: name, size, parameter size, quantization, and the
    context memory from their metadata. Loaded ones also have what `ollama ps`
    reports: real memory use, the share on the GPU and the context they got."""
    models = _api("/api/tags").get("models", [])
    loaded = {m["name"]: m for m in _api("/api/ps").get("models", [])}
    out = []
    for m in models:
        d = m.get("details") or {}
        ps = loaded.get(m["name"])
        gpu_share = None
        if ps and ps.get("size"):
            gpu_share = ps.get("size_vram", 0) / ps["size"]
        try:
            kv = kv_from_info(show(m["name"]))
        except Exception:
            kv = None
        out.append({"name": m["name"], "size": m.get("size", 0),
                    "params": d.get("parameter_size", ""), "quant": d.get("quantization_level", ""),
                    "family": d.get("family", ""), "loaded": bool(ps), "gpu_share": gpu_share,
                    "kv": kv[:2] if kv else None, "max_ctx": kv[2] if kv else None,
                    "loaded_ctx": ps.get("context_length") if ps else None})
    return out


def installed_fit(m, hw):
    """fit() for a row from installed(), using its real metadata."""
    return fit(m["size"], hw, kv=m.get("kv"), max_ctx=m.get("max_ctx"))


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
