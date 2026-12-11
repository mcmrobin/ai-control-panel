"""Models: discover models from Ollama's library that run here, and manage
the ones installed."""
import re
import threading
import time
import webbrowser

from gi.repository import Adw, GLib, Gtk, Pango

import catalog
from catalog import FIT_LABELS
from hardware import human
from ui import risk
from ui.common import button, clear, group_add, label, run_async, set_badge
import origins

KINDS = [  # (label, test on a row)
    ("Chat & general", lambda r: "embedding" not in r["capabilities"]
     and not re.search(r"cod|starcoder|devstral", r["model"])),
    ("Coding", lambda r: bool(re.search(r"cod|starcoder|devstral", r["model"]))),
    ("Vision", lambda r: "vision" in r["capabilities"]),
    ("Tool use", lambda r: "tools" in r["capabilities"]),
    ("Thinking", lambda r: "thinking" in r["capabilities"]),
    ("Embedding", lambda r: "embedding" in r["capabilities"]),
    ("All kinds", lambda r: True),
]
FITS = [
    ("Runs here", ("gpu", "ok")),
    ("Fast only", ("gpu",)),
    ("Including slow", ("gpu", "ok", "slow")),
    ("Everything", ("gpu", "ok", "slow", "big", "disk")),
]
SORTS = [
    ("Most popular", lambda r: r["rank"]),
    ("Smallest first", lambda r: r["size"] or 1e15),
    ("Largest first", lambda r: -(r["size"] or 0)),
]
MAX_ROWS = 150  # rows shown at once; refine the search to see others


def _dropdown(options, callback):
    dd = Gtk.DropDown.new_from_strings([o[0] for o in options])
    dd.set_valign(Gtk.Align.CENTER)
    dd.connect("notify::selected", lambda *_: callback())
    return dd


def _flag(o):
    """The maker's flag (and the base model's, for a fine-tune), with who made it."""
    f = label(o["flag"], ("flag",))
    f.set_valign(Gtk.Align.CENTER)
    f.set_tooltip_text(origins.describe(o))
    return f


def _badge(level):
    b = label(FIT_LABELS[level], ("badge", level))
    b.set_valign(Gtk.Align.CENTER)
    return b


class ModelsPage:
    title = "Models"
    icon = "applications-science-symbolic"

    def __init__(self, win):
        self.win = win
        self.library = None       # list from catalog.library()
        self.all_rows = []        # catalog.rows() for this machine
        self.installed = {}       # name -> info, from Ollama
        self.downloads = {}       # tag -> {"cancel", "row", "bar", "done", "total"}
        self.loading = False
        self._filter_source = None
        self.show_foreign = False   # models made outside the US; off at every start

        self.stack = Adw.ViewStack()
        self.switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.banner = Adw.Banner(title="Ollama isn't running, so models can't be downloaded or listed.",
                                 button_label="Start Ollama")
        self.banner.connect("button-clicked", self._banner_clicked)
        outer.append(self.banner)
        self.server = None          # label of the remote model server, None for this computer
        self.remote_banner = Adw.Banner(title="")
        outer.append(self.remote_banner)
        outer.append(self.stack)
        self.stack.set_vexpand(True)
        self.widget = outer

        self.stack.add_titled_with_icon(self._build_discover(), "discover", "Discover",
                                        "system-search-symbolic")
        self.stack.add_titled_with_icon(self._build_installed(), "installed", "Installed",
                                        "drive-harddisk-symbolic")

    # ------------------------------------------------------------ discover ----

    def _build_discover(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=12, margin_bottom=24, margin_start=12, margin_end=12)

        self.search = Gtk.SearchEntry(placeholder_text="Search models", hexpand=True)
        self.search.connect("search-changed", lambda *_: self.apply_filters())
        box.append(self.search)
        bar = Gtk.Box(spacing=8, homogeneous=True)
        self.kind_dd = _dropdown(KINDS, self.apply_filters)
        self.fit_dd = _dropdown(FITS, self.apply_filters)
        self.sort_dd = _dropdown(SORTS, self.apply_filters)
        for w in (self.kind_dd, self.fit_dd, self.sort_dd):
            bar.append(w)
        box.append(bar)

        # Models made outside the United States: hidden unless you accept the risk.
        self.foreign = Gtk.CheckButton(label="Show models made outside the United States (at your own risk)")
        self.foreign.connect("toggled", self._on_foreign)
        box.append(self.foreign)
        self.foreign_warning = label(
            "⚠ Showing models made outside the United States. You accepted all risk and liability "
            "for downloading and using them; every download is purely between you, Ollama and the "
            "model's maker, and the author of AI Control Panel is not liable for any of it. "
            "Flags are the panel's best guess, not legal advice.", ("error",), wrap=True)
        self.foreign_warning.set_visible(False)
        box.append(self.foreign_warning)

        self.summary = label("", ("dim-label", "caption"), wrap=True)
        box.append(self.summary)

        self.discover_stack = Gtk.Stack()
        loading = Adw.StatusPage(title="Reading Ollama's library…", child=Adw.Spinner())
        self.discover_stack.add_named(loading, "loading")
        self.error_page = Adw.StatusPage(icon_name="network-offline-symbolic",
                                         title="Couldn't read Ollama's library")
        self.error_page.set_child(button("Try again", lambda: self.load(force=True),
                                         ("pill", "suggested-action")))
        self.discover_stack.add_named(self.error_page, "error")
        self.empty_page = Adw.StatusPage(icon_name="system-search-symbolic", title="No matching models",
                                         description="Try another search, or widen the filters.")
        self.discover_stack.add_named(self.empty_page, "empty")
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, valign=Gtk.Align.START)
        self.list.add_css_class("boxed-list")
        self.list.connect("row-activated", lambda _l, row: self.open_details(row._data["model"]))
        self.discover_stack.add_named(self.list, "list")
        box.append(self.discover_stack)

        clamp = Adw.Clamp(maximum_size=1000, child=box)
        self.discover_scroll = Gtk.ScrolledWindow(child=clamp, vexpand=True,
                                                  hscrollbar_policy=Gtk.PolicyType.NEVER)
        return self.discover_scroll

    def load(self, force=False):
        """Read the library (cached for a day) and exact sizes for popular models."""
        if self.loading:
            return
        self.loading = True
        if not self.library:
            self.discover_stack.set_visible_child_name("loading")

        def work():
            lib = catalog.library(force=force)
            return lib

        def done(lib, err):
            self.loading = False
            if err:
                if not self.library:
                    self.error_page.set_description(f"{err}\n\nInstalled models still work.")
                    self.discover_stack.set_visible_child_name("error")
                return
            self.library = lib
            self.recompute()
            # Exact sizes for the most popular models, in the background.
            run_async(lambda: catalog.prefetch_tags(lib), lambda n, e: n and self.recompute())
        run_async(work, done)

    def recompute(self):
        if self.library and self.win.hw:
            self.all_rows = catalog.rows(self.library, self.win.hw)
            self.apply_filters()

    def apply_filters(self):
        # Wait for typing to pause before rebuilding the list.
        if self._filter_source:
            GLib.source_remove(self._filter_source)
        self._filter_source = GLib.timeout_add(150, self._apply_filters)

    def _apply_filters(self):
        self._filter_source = None
        if not self.all_rows:
            return False
        q = self.search.get_text().strip().lower()
        kind = KINDS[self.kind_dd.get_selected()][1]
        fits = FITS[self.fit_dd.get_selected()][1]
        key = SORTS[self.sort_dd.get_selected()][1]
        rows = [r for r in self.all_rows if r["fit"] in fits and kind(r)
                and (self.show_foreign or r["origin"]["us"])
                and (not q or q in r["tag"] or q in r["description"].lower())]
        rows.sort(key=key)

        clear(self.list)
        self.discover_scroll.get_vadjustment().set_value(0)
        for r in rows[:MAX_ROWS]:
            self.list.append(self._discover_row(r))
        estimated = sum(1 for r in rows[:MAX_ROWS] if not r["exact"])
        text = f"{len(rows)} of {len(self.all_rows)} models and sizes match"
        if not self.show_foreign:
            text += ", showing only models made in the United States"
        if len(rows) > MAX_ROWS:
            text += f"; showing the first {MAX_ROWS}"
        if estimated:
            text += ". Sizes marked ≈ are estimates until you open the model"
        text += (f". Badges include the memory for a {catalog.ktokens(catalog.rated_context(self.win.hw))} "
                 "context, what coding tools need")
        self.summary.set_label(text + ".")
        self.discover_stack.set_visible_child_name("list" if rows else "empty")
        return False

    def _discover_row(self, r):
        caps = " · ".join(r["capabilities"])
        row = Adw.ActionRow(title=r["tag"], use_markup=False, activatable=True,
                            subtitle=(caps + " — " if caps else "") + r["description"],
                            subtitle_lines=2, tooltip_text=r["why"])
        row._data = r
        row.add_prefix(_flag(r["origin"]))
        size = label(("" if r["exact"] else "≈") + human(r["size"]) if r["size"] else "size ?",
                     ("dim-label", "size"))
        size.set_width_chars(9)
        size.set_xalign(1)
        row.add_suffix(size)
        row.add_suffix(_badge(r["fit"]))
        row.add_suffix(self._get_button(r["tag"], r["fit"]))
        row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        return row

    def _get_button(self, tag, level):
        name = tag if ":" in tag else tag + ":latest"
        if name in self.installed:
            img = Gtk.Image(icon_name="emblem-ok-symbolic", tooltip_text="Installed",
                            valign=Gtk.Align.CENTER)
            img.add_css_class("success")
            return img
        if tag in self.downloads:
            return label("Downloading…", ("dim-label", "caption"))
        btn = button("", lambda: self.download(tag), ("flat",), icon="folder-download-symbolic",
                     tooltip=f"Download {tag}")
        btn.set_sensitive(level not in ("big", "disk"))
        return btn

    # ------------------------------------------------------------- details ----

    def open_details(self, model_name):
        m = next((x for x in self.library or [] if x["name"] == model_name), None)
        if not m:
            return
        dialog = Adw.Dialog(title=model_name, content_width=640, content_height=640)
        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar())
        page = Adw.PreferencesPage()
        tv.set_content(page)
        dialog.set_child(tv)

        about = Adw.PreferencesGroup(title=model_name, description=m["description"])
        about.set_header_suffix(button("ollama.com", lambda: webbrowser.open(
            f"{catalog.LIBRARY_URL}/{model_name}"), ("flat",), icon="web-browser-symbolic"))
        facts = []
        if m["capabilities"]:
            facts.append(", ".join(m["capabilities"]))
        facts.append(f"{m['pulls']:,} downloads")
        if m["updated"]:
            facts.append(f"updated {m['updated']}")
        about.add(Adw.ActionRow(title="About", subtitle=" · ".join(facts), use_markup=False))
        o = origins.origin(model_name)
        made = Adw.ActionRow(title="Made by", subtitle=origins.describe(o) + (
            "" if o["us"] else ". Made outside the United States: downloading and using it is "
                               "entirely at your own risk, and the author of AI Control Panel is "
                               "not liable for it."), use_markup=False)
        made.add_prefix(_flag(o))
        if not o["us"]:
            made.add_css_class("error")
        about.add(made)
        page.add(about)

        main = Adw.PreferencesGroup(title="Sizes",
                                    description="The default build of each size (4-bit). Badges are "
                                                "for this machine, with the "
                                                f"{catalog.ktokens(catalog.rated_context(self.win.hw))} "
                                                "context coding tools need.")
        main.set_header_suffix(Adw.Spinner())
        page.add(main)
        other = Adw.PreferencesGroup(title="Other builds",
                                     description="Other quantizations: q8_0 and fp16 are larger "
                                                 "and slightly better; q2/q3 are smaller and worse.")
        page.add(other)
        other.set_visible(False)

        def done(tags, err):
            main.set_header_suffix(None)
            if err:
                group_add(main, Adw.ActionRow(title="Couldn't read the sizes", subtitle=str(err)))
                return
            hw = self.win.hw
            aliases = [t for t in tags if t["tag"] != "latest" and "-" not in t["tag"]] or \
                [t for t in tags if t["tag"] == "latest"]
            expander = Adw.ExpanderRow(title="All other builds", subtitle=f"{len(tags) - len(aliases)} builds")
            for t in tags:
                is_alias = t in aliases
                moe = catalog.is_moe(t["tag"]) or any(
                    catalog.is_moe(x["tag"]) and x["tag"].startswith(t["tag"] + "-") for x in tags)
                level, why = catalog.fit(t["size"], hw, moe, max_ctx=catalog.parse_context(t["context"]))
                full = f"{model_name}:{t['tag']}"
                row = Adw.ActionRow(title=full, use_markup=False,
                                    subtitle=f"{human(t['size'])} · {t['context']} context · "
                                             f"{t['input']} input · {why}")
                row.add_suffix(_badge(level))
                row.add_suffix(self._get_button(full, level))
                if is_alias:
                    group_add(main, row)
                else:
                    expander.add_row(row)
            if len(tags) > len(aliases):
                other.add(expander)
                other.set_visible(True)
            # The list may have been showing estimates for this model.
            self.recompute()

        run_async(lambda: catalog.tags(model_name), done)
        dialog.present(self.win)

    # ----------------------------------------------------------- installed ----

    def _build_installed(self):
        page = Adw.PreferencesPage()
        self.dl_group = Adw.PreferencesGroup(title="Downloading")
        self.dl_group.set_visible(False)
        page.add(self.dl_group)

        self.inst_group = Adw.PreferencesGroup(title="Installed models")
        self.inst_group.set_header_suffix(button("", self.refresh_installed, ("flat",),
                                                 icon="view-refresh-symbolic", tooltip="Refresh"))
        page.add(self.inst_group)

        self.inst_empty = Adw.StatusPage(icon_name="folder-download-symbolic", title="No models yet",
                                         description="Find one that runs well here in Discover.")
        self.inst_empty.set_child(button("Discover models", lambda: self.stack.set_visible_child_name(
            "discover"), ("pill", "suggested-action")))
        self.inst_empty.set_visible(False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(page)
        box.append(self.inst_empty)
        page.set_vexpand(True)
        return box

    def show_server(self, remote, up, local_state):
        """Which model server the page shows (remote label, or None for this
        computer) and whether it answers; local_state is systemd's for Ollama here."""
        self.server = remote
        if remote:
            self.banner.set_title(f"Ollama on {remote} isn't answering, so models can't be "
                                  "downloaded or listed.")
            self.banner.set_button_label("Services")
            self.remote_banner.set_title(f"Models on {remote}. Fit ratings are for this computer's "
                                         "hardware, not that one's.")
        else:
            self.banner.set_title("Ollama isn't installed. Install it in AI Stack, or use Ollama on "
                                  "another computer (Services)." if local_state == "missing" else
                                  "Ollama isn't running, so models can't be downloaded or listed.")
            self.banner.set_button_label("AI Stack" if local_state == "missing" else "Start Ollama")
        self.banner.set_revealed(not up)
        self.remote_banner.set_revealed(bool(remote) and up)
        self._local_state = local_state

    def _banner_clicked(self, *_):
        if self.server:
            self.win.show_page("services")
        elif getattr(self, "_local_state", None) == "missing":
            self.win.show_page("stack")
        else:
            self.win.exec_backend(["ollama-start"], "Starting Ollama")

    def refresh_installed(self):
        def done(models, err):
            running = err is None
            self.banner.set_revealed(not running)
            clear(self.inst_group)
            self.installed = {m["name"]: m for m in models or []}
            if not running:
                self.inst_group.set_description("Start Ollama to see installed models.")
                self.inst_empty.set_visible(False)
            else:
                free = self.win.hw["storage"]["free"] if self.win.hw else None
                total = sum(m["size"] for m in models)
                self.inst_group.set_description(
                    f"{len(models)} model{'s' if len(models) != 1 else ''}, {human(total)}" + (f" · {human(free)} free" if free else "")
                    + ". Chat with them in Open WebUI, or with ollama run in a terminal.")
                self.inst_empty.set_visible(not models)
                for m in sorted(models, key=lambda x: x["name"]):
                    group_add(self.inst_group, self._installed_row(m))
            self._apply_filters()  # update the installed ticks in Discover
        run_async(catalog.installed, done)

    def _installed_row(self, m):
        bits = [human(m["size"])]
        if m["params"]:
            bits.append(f"{m['params']} parameters")
        if m["quant"]:
            bits.append(m["quant"])
        if m["max_ctx"]:
            bits.append(f"up to {catalog.ktokens(m['max_ctx'])} context")
        if m["loaded"]:
            # What Ollama really did, from ollama ps: the check on the rating.
            share = m["gpu_share"] or 0
            bits.append("loaded now" + (f" with a {catalog.ktokens(m['loaded_ctx'])} context"
                                        if m["loaded_ctx"] else "") + ", "
                        + ("all on GPU" if share > 0.99 else
                           f"{share:.0%} on GPU" if share > 0 else "on CPU"))
        row = Adw.ActionRow(title=m["name"], subtitle=" · ".join(bits), use_markup=False)
        row.add_prefix(_flag(origins.origin(m["name"])))
        if self.win.hw:
            level, why = catalog.installed_fit(m, self.win.hw)
            b = _badge(level if level != "disk" else "ok")
            b.set_tooltip_text(why)
            row.add_suffix(b)
        delete = button("", lambda: self.delete(m["name"], m["size"]), ("flat",),
                        icon="user-trash-symbolic", tooltip="Delete")
        row.add_suffix(delete)
        return row

    def delete(self, name, size):
        def go():
            run_async(lambda: catalog.delete(name),
                      lambda _r, err: (self.win.toast(f"Couldn't delete {name}: {err}") if err
                                       else self.win.toast(f"Deleted {name}"),
                                       self.refresh_installed()))
        self.win.confirm(f"Delete {name}?", f"Frees {human(size)}. You can download it again later.",
                         "Delete", go, destructive=True)

    # ----------------------------------------------------------- downloads ----

    def _on_foreign(self, cb):
        if getattr(cb, "_quiet", False):
            return
        if not cb.get_active():
            self._set_foreign(False)
            return

        def cancel():
            cb._quiet = True
            cb.set_active(False)
            cb._quiet = False
        risk.confirm_show(self.win, lambda: self._set_foreign(True), cancel)

    def _set_foreign(self, on):
        self.show_foreign = on
        self.foreign_warning.set_visible(on)
        self.apply_filters()

    def download(self, tag, accepted=False):
        if tag in self.downloads:
            return
        if not accepted and not origins.origin(tag)["us"]:
            risk.confirm_download(self.win, tag, lambda: self.download(tag, accepted=True))
            return
        if not catalog.running():
            self.win.toast(f"Ollama on {self.server} isn't answering" if self.server else
                           "Start Ollama first (Services, or the banner above)")
            self.banner.set_revealed(True)
            return
        cancel = threading.Event()
        row = Adw.ActionRow(title=tag, subtitle="Starting…", use_markup=False)
        bar = Gtk.ProgressBar(valign=Gtk.Align.CENTER, hexpand=True)
        bar.set_size_request(160, -1)
        row.add_suffix(bar)
        row.add_suffix(button("", cancel.set, ("flat",), icon="process-stop-symbolic", tooltip="Cancel"))
        self.dl_group.add(row)
        self.dl_group.set_visible(True)
        d = {"cancel": cancel, "row": row, "bar": bar, "last": 0}
        self.downloads[tag] = d
        self._apply_filters()
        self.stack.set_visible_child_name("installed")
        self.win.toast(f"Downloading {tag}")

        def progress(done, total, status):
            now = time.monotonic()
            if now - d["last"] < 0.25 and status != "success":
                return
            d["last"] = now

            def show():
                if total:
                    bar.set_fraction(done / total)
                    row.set_subtitle(f"{human(done)} of {human(total)}")
                else:
                    bar.pulse()
                    row.set_subtitle(status.capitalize())
                return False
            GLib.idle_add(show)

        def finished(ok, err):
            self.dl_group.remove(row)
            del self.downloads[tag]
            self.dl_group.set_visible(bool(self.downloads))
            if err:
                self.win.error(f"Couldn't download {tag}", str(err))
            elif ok:
                self.win.toast(f"{tag} is ready")
            else:
                self.win.toast(f"Stopped downloading {tag}. Downloading again resumes it.")
            self.refresh_installed()

        run_async(lambda: catalog.pull(tag, progress, cancel), finished)

    # ---------------------------------------------------------------- page ----

    def on_show(self):
        if self.library is None:
            self.load()
        self.refresh_installed()

    def on_hardware(self):
        self.recompute()

    def has_downloads(self):
        return bool(self.downloads)
