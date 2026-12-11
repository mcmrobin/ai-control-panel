"""This Machine: hardware, and what size of model it can run."""
from gi.repository import Adw, Gtk

import catalog
import hardware
from hardware import human
from ui.common import button, clear, group_add, label, run_async


def _size_for(memory, hw):
    """Largest download that fits in `memory` bytes with the context coding
    tools need (estimated; real models vary, see the Models page)."""
    lo, hi = 0.0, memory
    for _ in range(40):
        mid = (lo + hi) / 2
        ctx, _n = catalog.context_memory(mid, hw)
        lo, hi = (mid, hi) if catalog.need_memory(mid, ctx) <= memory else (lo, mid)
    return lo


def _params_for(size):
    """Rough parameter count of a 4-bit model of this download size."""
    b = max(0.0, (size - 0.05 * catalog.GB) / 0.62 / 1e9)
    return f"{b:.0f}B" if b >= 2 else f"{b:.1f}B"


class MachinePage:
    title = "This Machine"
    icon = "computer-symbolic"

    def __init__(self, win):
        self.win = win
        self.page = Adw.PreferencesPage()
        self.widget = self.page

        self.hw_group = Adw.PreferencesGroup(
            title="Hardware",
            description="Read each time the panel starts, so on another laptop this shows that laptop.")
        self.hw_group.set_header_suffix(button("", self.refresh, ("flat",), icon="view-refresh-symbolic",
                                               tooltip="Read the hardware again"))
        self.page.add(self.hw_group)

        self.fit_group = Adw.PreferencesGroup(
            title="What it can run",
            description="")
        browse = button("Browse Models", lambda: win.show_page("models"), ("flat",))
        self.fit_group.set_header_suffix(browse)
        self.page.add(self.fit_group)

    def on_show(self):
        if self.win.hw is None:
            self.refresh()

    def refresh(self):
        run_async(hardware.detect, self._show)

    def _show(self, hw, err):
        if err:
            self.win.toast(f"Couldn't read the hardware: {err}")
            return
        self.win.set_hardware(hw)
        clear(self.hw_group)
        clear(self.fit_group)

        c = hw["cpu"]
        flags = ", ".join(f for f, on in (("AVX2", c["avx2"]), ("AVX-512", c["avx512"])) if on)
        self._row(self.hw_group, "Processor", c["model"],
                  f"{c['cores']} cores, {c['threads']} threads" + (f" · {flags}" if flags else ""))
        m = hw["memory"]
        self._row(self.hw_group, "Memory", f"{human(m['total'])} RAM",
                  f"{human(m['available'])} free right now")

        og = hw["ollama_gpus"]
        used = {g["name"] for g in og or []}
        for g in hw["gpus"]:
            if g.get("no_driver"):
                sub = "no working driver, so Ollama can't use it"
            elif og is None:
                sub = (f"{human(g['vram'])} memory · " if g.get("vram") else "") + \
                      "couldn't read Ollama's log to see whether it uses this"
            elif g["name"] in used or any(g["name"] in u or u in g["name"] for u in used):
                lib = next((x["library"] for x in og if x["name"] in g["name"] or g["name"] in x["name"]), "")
                sub = f"{human(g['vram'])} memory · used by Ollama ({lib})"
            elif g.get("integrated"):
                sub = "built-in graphics · Ollama runs on the CPU instead"
            else:
                sub = (f"{human(g['vram'])} memory · " if g.get("vram") else "") + "not used by Ollama"
            self._row(self.hw_group, "Graphics", g["name"], sub)
        if not hw["gpus"]:
            self._row(self.hw_group, "Graphics", "None found", "models run on the CPU")

        s = hw["storage"]
        self._row(self.hw_group, "Model storage", f"{human(s['free'])} free", s["path"])
        self._row(self.hw_group, "Network", hw["ip"], "this laptop's address on your network")

        b = hw["budget"]
        ctx = catalog.ktokens(catalog.rated_context(hw))
        saver = catalog.kv_cache_type(hw) != "f16"
        self.fit_group.set_description(
            "Model sizes are the download size of a 4-bit build, the default Ollama pulls. "
            f"Memory also has to hold the conversation: these allow for a {ctx} context, what "
            "coding tools need, which can take as much memory again as a small model. "
            "Models built for long contexts need less; the Models page rates each one. "
            + ("The memory saver (Coding Tools) is on, halving that." if saver else
               "Turning on the memory saver (Coding Tools) roughly halves it."))
        if b["gpu"]:
            gpu_size = _size_for(b["gpu"], hw)
            self._row(self.fit_group, "Fast", f"up to about {human(gpu_size)}",
                      f"Fits entirely on the GPU. Roughly {_params_for(gpu_size)} parameters "
                      "or fewer. Replies come quickly.", badge=("gpu", "Fast"))
        ok_size = _size_for(b["gpu"] + 5 * catalog.GB, hw)
        self._row(self.fit_group, "Runs", f"up to about {human(ok_size)}",
                  (f"Part on the GPU, the rest on the CPU. Roughly {_params_for(ok_size)}. "
                   if b["gpu"] else f"On the CPU. Roughly {_params_for(ok_size)}. ")
                  + "Mixture-of-experts models (names like 30b-a3b) run well even when "
                    "larger, because they use only a few billion parameters per word.",
                  badge=("ok", "Runs"))
        max_size = _size_for(b["total"], hw)
        self._row(self.fit_group, "Slow", f"up to about {human(max_size)}",
                  f"Largest that fits in memory (roughly {_params_for(max_size)}), keeping "
                  f"{human(hardware.RAM_RESERVE)} for Ubuntu and your apps. Expect a few "
                  "words per second.", badge=("slow", "Slow"))
        if b["gpu_source"] == "guess":
            self._row(self.fit_group, "Note", "GPU not confirmed",
                      "Ollama's log couldn't be read, so this assumes Ollama uses your graphics "
                      "card. Start Ollama once, or add yourself to the adm group, to check.")

    def _row(self, group, kind, title, subtitle, badge=None):
        row = Adw.ActionRow(title=title, subtitle=subtitle, use_markup=False, subtitle_selectable=True)
        prefix = label(kind, ("dim-label",))
        prefix.set_width_chars(13)  # line the titles up
        row.add_prefix(prefix)
        if badge:
            b = label(badge[1], ("badge", badge[0]))
            b.set_valign(Gtk.Align.CENTER)
            row.add_suffix(b)
        group_add(group, row)
