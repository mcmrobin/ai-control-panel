"""Minimum requirements for the Hugging Face server and Chat UI, and whether
this computer can run both model servers at once. No GTK here.

The Hugging Face server is Transformers' own `transformers serve`, on PyTorch.
PyTorch's builds from 2.15 on need an NVIDIA card of the Turing generation or
newer (CUDA compute capability 7.5); Maxwell, Pascal and Volta cards are no
longer supported. It runs models at full size (16-bit), so it also needs a
fair amount of graphics memory.
"""
import os
import shutil

from hardware import human

GB = 1024 ** 3
# Memory totals read a little under the size on the box (the kernel keeps
# some), so memory checks allow 10% less.

HF_MIN_COMPUTE = 7.5        # Turing (RTX 20xx, GTX 16xx) or newer
HF_MIN_VRAM = 8 * GB
HF_MIN_RAM = 16 * GB
HF_MIN_DISK = 20 * GB       # Python, PyTorch and a first model
CHAT_UI_MIN_RAM = 8 * GB
BOTH_MIN_VRAM = 16 * GB     # room for a model on each server at once
BOTH_MIN_RAM = 32 * GB

HF_SUMMARY = ("an NVIDIA graphics card of the Turing generation or newer (RTX 20 series, GTX 16 "
              "series or later) with 8 GB of graphics memory, 16 GB of memory and 20 GB of free disk")
CHAT_UI_SUMMARY = "Docker, 8 GB of memory, and a computer that meets the Hugging Face server's requirements"


def _gpu(hw):
    cards = [g for g in hw.get("gpus", []) if g.get("vendor") == "NVIDIA" and g.get("vram")]
    return max(cards, key=lambda g: g["vram"], default=None)


def _disk_free():
    try:
        st = os.statvfs(os.path.expanduser("~"))
        return st.f_bavail * st.f_frsize
    except OSError:
        return 0


def hf_server(hw):
    """(ok, [reasons it isn't]) for the Hugging Face server on this computer."""
    if not hw:
        return False, ["the hardware hasn't been read yet"]
    why = []
    g = _gpu(hw)
    if not g:
        why.append("it needs an NVIDIA graphics card with a working driver, and this computer has none")
    else:
        if (g.get("compute") or 0) < HF_MIN_COMPUTE:
            why.append(f"the {g['name']} is too old for PyTorch (CUDA compute "
                       f"{g.get('compute') or 'unknown'}; {HF_MIN_COMPUTE} or newer is needed)")
        if g["vram"] < HF_MIN_VRAM:
            why.append(f"it has {human(g['vram'])} of graphics memory; "
                       f"{HF_MIN_VRAM // GB} GB is needed")
    if hw["memory"]["total"] < HF_MIN_RAM * 0.9:
        why.append(f"{human(hw['memory']['total'])} of memory; {HF_MIN_RAM // GB} GB is needed")
    if _disk_free() < HF_MIN_DISK:
        why.append(f"{human(_disk_free())} free in your home folder; "
                   f"{HF_MIN_DISK // GB} GB is needed")
    return not why, why


def chat_ui(hw):
    """(ok, [reasons it isn't]) for Hugging Face's Chat UI."""
    ok, why = hf_server(hw)
    why = ["the Hugging Face server it chats through can't run here"] if not ok else []
    if not shutil.which("docker"):
        why.append("Docker isn't installed (install it in AI Stack)")
    if hw and hw["memory"]["total"] < CHAT_UI_MIN_RAM * 0.9:
        why.append(f"{human(hw['memory']['total'])} of memory; {CHAT_UI_MIN_RAM // GB} GB is needed")
    return not why, why


def both_servers(hw):
    """(ok, reason): can Ollama and the Hugging Face server run at the same time?"""
    if not hw:
        return False, "the hardware hasn't been read yet"
    g = _gpu(hw)
    vram = g["vram"] if g else 0
    ram = hw["memory"]["total"]
    if vram >= BOTH_MIN_VRAM and ram >= BOTH_MIN_RAM * 0.9:
        return True, (f"this computer has {human(vram)} of graphics memory and "
                      f"{human(ram)} of memory, enough for a model on each")
    return False, (f"both at once needs {BOTH_MIN_VRAM // GB} GB of graphics memory and "
                   f"{BOTH_MIN_RAM // GB} GB of memory, so each can hold a model; this computer has "
                   f"{human(vram)} and {human(ram)}")


def sentence(why):
    """"Minimum requirements not met: a; b." """
    return "Minimum requirements not met: " + "; ".join(why) + "."


if __name__ == "__main__":
    import sys
    import hardware
    if sys.argv[1:2] == ["--check"]:      # used by the install actions: exit 1 if not met
        ok, why = {"hf-server": hf_server, "chat-ui": chat_ui}[sys.argv[2]](hardware.detect())
        if not ok:
            print(sentence(why), file=sys.stderr)
        sys.exit(0 if ok else 1)
    hw = hardware.detect()
    print("Hugging Face server:", hf_server(hw))
    print("Chat UI:", chat_ui(hw))
    print("Both servers:", both_servers(hw))
