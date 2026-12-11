"""What this machine has to run local models with. Read-only, runs as you.

Everything is read fresh on each call, so the same panel on another laptop
reports that laptop. The GPU Ollama will actually use comes from Ollama's own
startup log when it can be read; lspci/nvidia-smi alone can't tell whether
Ollama's bundled CUDA/ROCm libraries support a card.
"""
import glob
import os
import re
import shutil
import socket
import subprocess

GiB = 1024 ** 3
# Where the official install script's systemd service keeps models.
OLLAMA_MODEL_DIRS = ["/usr/share/ollama/.ollama/models", os.path.expanduser("~/.ollama/models")]


def _run(cmd, timeout=5):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def cpu():
    model, threads, flags = "unknown CPU", os.cpu_count() or 1, set()
    cores = set()
    phys = core = None
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                k, _, v = line.partition(":")
                k, v = k.strip(), v.strip()
                if k == "model name":
                    model = re.sub(r"\s+", " ", v)
                elif k == "flags" and not flags:
                    flags = set(v.split())
                elif k == "physical id":
                    phys = v
                elif k == "core id":
                    core = v
                    cores.add((phys, core))
    except OSError:
        pass
    return {"model": model, "threads": threads, "cores": len(cores) or threads,
            "avx2": "avx2" in flags, "avx512": "avx512f" in flags}


def memory():
    info = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                info[k] = int(v.split()[0]) * 1024
    except (OSError, ValueError):
        pass
    return {"total": info.get("MemTotal", 0), "available": info.get("MemAvailable", 0)}


def _nvidia():
    out = _run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,compute_cap",
                "--format=csv,noheader,nounits"]) if shutil.which("nvidia-smi") else ""
    gpus = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 3 and parts[1].isdigit():
            try:   # CUDA compute capability, e.g. 6.1 for Pascal, 8.6 for Ampere
                cc = float(parts[3]) if len(parts) > 3 else None
            except ValueError:
                cc = None
            gpus.append({"vendor": "NVIDIA", "name": parts[0],
                         "vram": int(parts[1]) * 1024 ** 2,
                         "vram_used": int(parts[2]) * 1024 ** 2 if parts[2].isdigit() else 0,
                         "compute": cc})
    return gpus


def _drm_gpus():
    """AMD/Intel cards from sysfs (NVIDIA is read through nvidia-smi)."""
    gpus = []
    for dev in sorted(glob.glob("/sys/class/drm/card[0-9]*/device")):
        if re.search(r"card\d+-", dev):
            continue
        try:
            vendor = open(os.path.join(dev, "vendor")).read().strip()
        except OSError:
            continue
        if vendor == "0x1002":  # AMD
            vram = 0
            try:
                vram = int(open(os.path.join(dev, "mem_info_vram_total")).read())
            except (OSError, ValueError):
                pass
            # Small "VRAM" carve-outs mean an integrated APU, which Ollama
            # mostly runs on the CPU anyway.
            gpus.append({"vendor": "AMD", "name": "AMD Radeon", "vram": vram,
                         "integrated": vram < 2 * GiB})
        elif vendor == "0x8086":
            gpus.append({"vendor": "Intel", "name": "Intel graphics", "vram": 0,
                         "integrated": True})
    return gpus


def _lspci_names():
    names = {}
    for line in _run(["lspci"]).splitlines():
        if re.search(r"VGA|3D|Display", line):
            desc = line.split(": ", 1)[-1]
            for vendor in ("NVIDIA", "AMD", "Intel"):
                if vendor.lower() in desc.lower() or (vendor == "AMD" and "ATI" in desc):
                    m = re.search(r"\[([^\]]+)\][^\[]*$", desc)
                    names.setdefault(vendor, m.group(1) if m else desc)
    return names


def gpus():
    found = _nvidia()
    names = _lspci_names()
    for g in _drm_gpus():
        if g["vendor"] == "NVIDIA" or any(x["vendor"] == g["vendor"] for x in found):
            continue
        g["name"] = names.get(g["vendor"], g["name"])
        found.append(g)
    if "NVIDIA" in names and not any(g["vendor"] == "NVIDIA" for g in found):
        # Card present but no working driver: Ollama can't use it.
        found.append({"vendor": "NVIDIA", "name": names["NVIDIA"], "vram": 0,
                      "no_driver": True})
    return found


def ollama_compute():
    """GPUs Ollama said it would use, from its last startup in the journal.

    Returns a list of {"name", "library", "vram"}; [] means Ollama reported
    CPU only; None means the log couldn't be read (not in the adm or
    systemd-journal group, or Ollama never started).
    """
    out = _run(["journalctl", "-u", "ollama", "-b", "-o", "cat", "--no-pager",
                "-g", "inference compute"])
    lines = out.strip().splitlines()
    if not lines:
        return None
    # Keep only the lines from the most recent start (they share a timestamp).
    last_ts = re.match(r"time=(\S+)", lines[-1])
    lines = [ln for ln in lines if last_ts and ln.startswith(f"time={last_ts.group(1)}")] or lines[-1:]
    result = []
    for ln in lines:
        lib = re.search(r"library=(\w+)", ln)
        if not lib or lib.group(1).lower() == "cpu":
            continue
        desc = re.search(r'description="([^"]+)"', ln)
        total = re.search(r'total="([\d.]+) (GiB|MiB)"', ln)
        vram = 0
        if total:
            vram = float(total.group(1)) * (GiB if total.group(2) == "GiB" else 1024 ** 2)
        result.append({"name": desc.group(1) if desc else "GPU", "library": lib.group(1),
                       "vram": int(vram)})
    return result


# The systemd override ai_backend.sh writes (readable by everyone).
OLLAMA_OVERRIDE = "/etc/systemd/system/ollama.service.d/override.conf"


def ollama_settings():
    """This computer's Ollama settings from its systemd override:
    {"context": tokens or None for Ollama's default, "kv_cache": "f16" | "q8_0" | "q4_0",
     "flash": True, False or None (Ollama decides)}."""
    env = {}
    try:
        with open(OLLAMA_OVERRIDE) as f:
            for m in re.finditer(r'Environment="(\w+)=([^"]*)"', f.read()):
                env[m.group(1)] = m.group(2)
    except OSError:
        pass
    ctx = env.get("OLLAMA_CONTEXT_LENGTH", "")
    flash = env.get("OLLAMA_FLASH_ATTENTION")
    return {"context": int(ctx) if ctx.isdigit() else None,
            "kv_cache": env.get("OLLAMA_KV_CACHE_TYPE") or "f16",
            "flash": None if flash is None else flash.lower() in ("1", "true")}


def model_storage():
    for d in OLLAMA_MODEL_DIRS:
        if os.path.isdir(d):
            try:
                st = shutil.disk_usage(d)
                return {"path": d, "free": st.free, "total": st.total}
            except OSError:
                pass
    st = shutil.disk_usage("/")
    return {"path": "/", "free": st.free, "total": st.total}


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))  # no packet is sent; picks the LAN interface
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def detect():
    """Everything above in one dict, plus the memory budget for models."""
    hw = {"cpu": cpu(), "memory": memory(), "gpus": gpus(),
          "ollama_gpus": ollama_compute(), "storage": model_storage(), "ip": local_ip(),
          "ollama": ollama_settings()}
    hw["budget"] = budget(hw)
    return hw


# Memory kept back for Ubuntu, the desktop and your apps while a model runs.
RAM_RESERVE = 4 * GiB
# Headroom on the GPU for the display and CUDA itself.
VRAM_RESERVE = int(0.5 * GiB)


def budget(hw):
    """How much memory a model may use here.

    gpu:   bytes of GPU memory Ollama can fill (0 when it runs on the CPU).
    total: GPU + system RAM a model can spread across (Ollama splits layers
           between them when a model doesn't fit on the GPU).
    gpu_source: where the GPU figure came from, for the Machine page.
    """
    gpu, source = 0, "none"
    og = hw.get("ollama_gpus")
    if og:
        gpu, source = sum(g["vram"] for g in og), "ollama"
    elif og is None:
        # Log unreadable: assume a dedicated NVIDIA/AMD card with a driver works.
        cards = [g for g in hw["gpus"] if g.get("vram", 0) >= 2 * GiB
                 and not g.get("integrated") and not g.get("no_driver")]
        if cards:
            gpu, source = sum(g["vram"] for g in cards), "guess"
    if gpu:
        gpu = max(0, gpu - VRAM_RESERVE)
    ram = max(0, hw["memory"]["total"] - RAM_RESERVE)
    return {"gpu": gpu, "ram": ram, "total": gpu + ram, "gpu_source": source}


def human(n, digits=1):
    """Bytes as "4.7 GB" (decimal, matching ollama.com and Ollama's CLI)."""
    if n is None:
        return "—"
    for unit, size in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if n >= size:
            v = n / size
            return f"{v:.{digits}f} {unit}" if v < 100 else f"{v:.0f} {unit}"
    return f"{n / 1e3:.0f} KB"


if __name__ == "__main__":
    import json
    print(json.dumps(detect(), indent=2))
