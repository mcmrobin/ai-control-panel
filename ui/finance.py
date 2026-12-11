"""Spending: AWS, Google Cloud and Claude costs together, with budgets and alarms."""
import datetime as dt
import time
import webbrowser

from gi.repository import Adw, Gtk

import finance
from ui.common import button, clear, group_add, label, run_async, set_badge

BUDGETS_URL = "https://console.aws.amazon.com/billing/home#/budgets"
KINDS = {"aws": "AWS", "gcp": "Google Cloud", "claude": "Claude"}
STATUS = {"over": ("big", "Over budget"), "alarm": ("big", "Alert"),
          "forecast": ("slow", "Forecast over"), "ok": ("gpu", "Within budget")}


def money(v, cur="USD"):
    if v is None:
        return "—"
    s = f"${v:,.2f}" if cur == "USD" else f"{v:,.2f} {cur}"
    return "<$0.01" if 0 < v < 0.005 else s


def _month(d):
    return d.strftime("%B")


class FinancePage:
    title = "Spending"
    icon = "money-symbolic"

    def __init__(self, win):
        self.win = win
        self.cfg = finance.load_config()
        self.results = {}
        self.loading = False
        self.loaded = False

        self.page = Adw.PreferencesPage()
        self.widget = self.page

        self.alert_group = Adw.PreferencesGroup(title="Needs attention", visible=False)
        self.page.add(self.alert_group)

        today = dt.date.today()
        self.sum_group = Adw.PreferencesGroup(title=f"{_month(today)} {today.year}")
        hdr = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        self.updated = label("", ("dim-label", "caption"))
        self.spinner = Adw.Spinner(visible=False)
        hdr.append(self.spinner)
        hdr.append(self.updated)
        self.refresh_btn = button("Refresh", lambda: self.load(force=True), ("flat",),
                                  icon="view-refresh-symbolic",
                                  tooltip="Read costs again now. AWS charges $0.01 per Cost "
                                          "Explorer request, about 2 per AWS account; Google "
                                          "Cloud's BigQuery reads are normally free.")
        hdr.append(self.refresh_btn)
        self.sum_group.set_header_suffix(hdr)
        cards = Gtk.Box(spacing=12, homogeneous=True)
        self.card_spent = self._card(cards, "Spent so far")
        self.card_proj = self._card(cards, f"Projected for {_month(today)}")
        nxt = finance.add_months(finance.month_start(today), 1)
        self.card_next = self._card(cards, f"Estimate for {_month(nxt)}")
        self.sum_group.add(cards)
        self.sum_note = label("", ("dim-label", "caption"), wrap=True)
        self.sum_note.set_margin_top(8)
        self.sum_group.add(self.sum_note)
        self.page.add(self.sum_group)

        self.break_group = Adw.PreferencesGroup(
            title="Where it goes", description="This month, by account. Open one to see its services, "
                                               "plan and API models.")
        self.page.add(self.break_group)

        self.budget_group = Adw.PreferencesGroup(
            title="Budgets and alarms",
            description="AWS and Google Cloud budgets, and CloudWatch billing alarms. The "
                        "clouds check budgets a few times a day, so they can lag behind the "
                        "spending above.")
        self.page.add(self.budget_group)

        self.acct_group = Adw.PreferencesGroup(title="Accounts")
        add = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        add.append(button("AWS", self.add_aws, ("flat",), icon="list-add-symbolic",
                          tooltip="Add an AWS account"))
        add.append(button("Google Cloud", self.add_gcp, ("flat",), icon="list-add-symbolic",
                          tooltip="Add a Google Cloud billing account"))
        add.append(button("Claude", lambda: self.edit_claude(None), ("flat",),
                          icon="list-add-symbolic", tooltip="Add a Claude account"))
        self.acct_group.set_header_suffix(add)
        self.page.add(self.acct_group)
        # The note goes under the list, so it doesn't squeeze the header.
        self.page.add(Adw.PreferencesGroup(
            description="AWS and Google Cloud are read through their command-line tools: you "
                        "sign in in your browser and the panel never sees your password. Google "
                        "Cloud has no spending API, so its costs come from the billing export "
                        "to BigQuery, which you turn on once. Claude plans have no billing "
                        "API, so you enter the plan once. An Admin API key adds actual API "
                        "spending; it's kept in your GNOME keyring."))
        self._show()

    @staticmethod
    def _card(box, caption):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        card.add_css_class("card")
        for m in ("top", "bottom"):
            getattr(card, f"set_margin_{m}")(2)
        value = label("—", ("title-1", "size"), xalign=0.5)
        value.set_margin_top(14)
        cap = label(caption, ("dim-label",), xalign=0.5)
        cap.set_margin_bottom(14)
        card.append(value)
        card.append(cap)
        box.append(card)
        return value

    # ------------------------------------------------------------ loading ----

    def on_show(self):
        if not self.loaded:
            self.load()

    def load(self, force=False):
        if self.loading:
            return
        self.loading = True
        self.loaded = True
        self.spinner.set_visible(True)
        self.refresh_btn.set_sensitive(False)
        self.updated.set_label("Reading costs…")
        cfg = self.cfg

        def done(results, err):
            self.loading = False
            self.spinner.set_visible(False)
            self.refresh_btn.set_sensitive(True)
            if err:
                self.win.toast(f"Couldn't read costs: {err}")
                return
            self.results = results
            self._show()
        run_async(lambda: finance.read_all(cfg, force), done)

    def _labels(self):
        out = {("aws", a["profile"]): a.get("label") or a["profile"] for a in self.cfg["aws"]}
        out.update({("gcp", a["id"]): a.get("label") or "Google Cloud" for a in self.cfg["gcp"]})
        out.update({("claude", a["id"]): a.get("label") or "Claude" for a in self.cfg["claude"]})
        return out

    def _order(self):
        return [("aws", a["profile"]) for a in self.cfg["aws"]] + \
               [("gcp", a["id"]) for a in self.cfg["gcp"]] + \
               [("claude", a["id"]) for a in self.cfg["claude"]]

    # ------------------------------------------------------------ showing ----

    def _show(self):
        labels = self._labels()
        res = self.results
        has_accounts = bool(self._order())

        t = finance.totals(res)
        if res:
            self.card_spent.set_label(money(t["spent"]))
            self.card_proj.set_label(money(t["projected"]))
            self.card_next.set_label(money(t["next"]))
            oldest = min((r.get("fetched") or time.time()) for r in res.values())
            self.updated.set_label(time.strftime("Updated %H:%M", time.localtime(oldest)))
        else:
            for c in (self.card_spent, self.card_proj, self.card_next):
                c.set_label("—")
            self.updated.set_label("" if has_accounts else "No accounts yet")
        notes = ["US dollars, before tax."]
        if any(r.get("kind") == "aws" and r.get("estimate", "").startswith("Estimated")
               for r in res.values()):
            notes.append("AWS can't forecast an account with under about a month of history, "
                         "so its projection uses the recent daily rate.")
        if any(r.get("kind") == "gcp" and r.get("spent") is not None for r in res.values()):
            notes.append("Google Cloud has no forecast, so its projection uses the recent daily "
                         "rate, and its billing export runs several hours behind.")
        if t["missing"]:
            notes.append(f"{t['missing']} account{'s' if t['missing'] > 1 else ''} couldn't be "
                         "read and {} left out.".format("are" if t["missing"] > 1 else "is"))
        self.sum_note.set_label(" ".join(notes))

        self._show_alerts(res, labels)
        self._show_breakdown(res, labels, has_accounts)
        self._show_budgets(res, labels)
        self._show_accounts(res)

    def _show_alerts(self, res, labels):
        clear(self.alert_group)
        found = finance.alerts(res, labels)
        self.alert_group.set_visible(bool(found))
        for a in found:
            if a["kind"] == "budget":
                title = f"Budget “{a['name']}” " + {"over": "is over its limit",
                                                    "alarm": "has an alert firing",
                                                    "forecast": "is forecast to go over"}[a["status"]]
                sub = f"{money(a['actual'])} spent of {money(a['limit'])}"
                if a.get("forecast") is not None:
                    sub += f" · forecast {money(a['forecast'])}"
            else:
                title = f"Billing alarm “{a['name']}” is firing"
                sub = f"Threshold {money(a.get('threshold'))}"
            row = Adw.ActionRow(title=title, subtitle=f"{sub} · {a['who']}", use_markup=False)
            icon = Gtk.Image(icon_name="dialog-warning-symbolic")
            icon.add_css_class("error" if a["level"] == "error" else "warning")
            row.add_prefix(icon)
            url = a.get("console") or BUDGETS_URL
            row.add_suffix(button("Budgets", lambda u=url: webbrowser.open(u), ("flat",),
                                  icon="adw-external-link-symbolic",
                                  tooltip="Open the budgets in the browser"))
            group_add(self.alert_group, row)

    def _show_breakdown(self, res, labels, has_accounts):
        clear(self.break_group)
        if not has_accounts:
            row = Adw.ActionRow(title="Add an account to see spending",
                                subtitle="Use the buttons under Accounts.")
            group_add(self.break_group, row)
            return
        if not res:
            group_add(self.break_group, Adw.ActionRow(title="Reading costs…"))
            return
        for key in self._order():
            r = res.get(key)
            if not r:
                continue
            name = labels.get(key, key[1])
            kind = KINDS[key[0]]
            if r.get("error"):
                row = Adw.ActionRow(title=name, subtitle=f"{kind} · {r['error']}", use_markup=False)
                row.set_subtitle_lines(3)
                if r.get("signed_out") and key[0] == "aws":
                    row.add_suffix(button("Sign in", lambda p=key[1]: self.sign_in(p),
                                          ("suggested-action",)))
                elif r.get("signed_out") and key[0] == "gcp":
                    acct = next(a for a in self.cfg["gcp"] if a["id"] == key[1])
                    row.add_suffix(button("Sign in", lambda a=acct: self.sign_in_gcp(a),
                                          ("suggested-action",)))
                elif key[0] == "gcp":
                    row.add_suffix(button("Billing export", lambda: webbrowser.open(
                        finance.GCP_EXPORT_URL), ("flat",), icon="adw-external-link-symbolic"))
                elif key[0] == "claude":
                    acct = next(a for a in self.cfg["claude"] if a["id"] == key[1])
                    row.add_suffix(button("Edit", lambda a=acct: self.edit_claude(a), ("flat",)))
                group_add(self.break_group, row)
                continue
            sub = f"{kind}"
            if key[0] == "aws" and r.get("account"):
                sub += f" · account {r['account']}"
            if key[0] == "gcp" and r.get("billing_accounts"):
                sub += " · billing account " + ", ".join(r["billing_accounts"])
            sub += f" · projected {money(r.get('projected'))}"
            exp = Adw.ExpanderRow(title=name, subtitle=sub, use_markup=False)
            amt = label(money(r.get("spent"), r.get("currency", "USD")), ("size",))
            exp.add_suffix(amt)
            self._items(exp, key, r)
            group_add(self.break_group, exp)

    def _items(self, exp, key, r):
        cur = r.get("currency", "USD")
        if key[0] in ("aws", "gcp"):
            items = [(n, v) for n, v in r.get("items", []) if abs(v) >= 0.005]
            tiny = len(r.get("items", [])) - len(items)
            if not items:
                exp.add_row(Adw.ActionRow(title="No charges yet this month"))
            for n, v in items:
                row = Adw.ActionRow(title=n, use_markup=False)
                row.add_suffix(label(money(v, cur), ("size",)))
                exp.add_row(row)
            if tiny:
                exp.add_row(Adw.ActionRow(title=f"{tiny} more under a cent", css_classes=["dim-label"]))
            projects = [(n, v) for n, v in r.get("projects", []) if abs(v) >= 0.005]
            if len(projects) > 1:
                for n, v in projects:
                    row = Adw.ActionRow(title=n, subtitle="Project", use_markup=False)
                    row.add_suffix(label(money(v, cur), ("size",)))
                    exp.add_row(row)
            if r.get("native_currency"):
                exp.add_row(Adw.ActionRow(
                    title="Currency", subtitle="Billed in " + ", ".join(r["native_currency"]) +
                    "; shown in US dollars at Google's exchange rate."))
            if r.get("estimate"):
                exp.add_row(Adw.ActionRow(title="Projection", subtitle=r["estimate"]))
            return
        acct = next((a for a in self.cfg["claude"] if a["id"] == key[1]), {})
        if acct.get("plan") != "none":
            price = float(acct.get("price") or 0)
            per = "year" if acct.get("period") == "yearly" else "month"
            sub = f"{money(price)} a {per}"
            if r.get("renews"):
                d = dt.date.fromisoformat(r["renews"])
                sub += f" · renews {d.strftime('%-d %b %Y')}"
            row = Adw.ActionRow(title=f"{finance.PLAN_NAMES.get(acct.get('plan'), 'Plan')} plan",
                                subtitle=sub)
            row.add_suffix(label(money(r["items"][0][1] if r.get("items") else 0), ("size",)))
            exp.add_row(row)
        api = [(n, v) for n, v in r.get("items", []) if n.startswith("API · ")]
        for n, v in api:
            row = Adw.ActionRow(title=n[6:], subtitle="API usage", use_markup=False)
            row.add_suffix(label(money(v), ("size",)))
            exp.add_row(row)
        if acct.get("api_key") and not api:
            exp.add_row(Adw.ActionRow(title="No API usage yet this month"))
        if r.get("api_refreshed"):
            exp.add_row(Adw.ActionRow(
                title="API data",
                subtitle="Anthropic's cost data runs 4 to 24 hours behind; projected from the "
                         "rate so far."))

    def _show_budgets(self, res, labels):
        clear(self.budget_group)
        any_aws = bool(self.cfg["aws"])
        any_cloud = any_aws or bool(self.cfg["gcp"])
        found = False
        for key, r in res.items():
            who = labels.get(key, key[1])
            for b in r.get("budgets") or []:
                found = True
                kind, text = STATUS[b["status"]]
                period = {"MONTHLY": "this month", "QUARTERLY": "this quarter",
                          "ANNUALLY": "this year", "DAILY": "today"}.get(b.get("period"), "")
                if b.get("limit") is None and b.get("last_period"):
                    sub = f"{money(b['actual'])} {period}, limit follows last month's spend".strip()
                else:
                    sub = f"{money(b['actual'])} of {money(b['limit'], b.get('unit', 'USD'))} " \
                          f"{period}".strip()
                if b.get("forecast") is not None:
                    sub += f" · forecast {money(b['forecast'])}"
                firing = [n for n in b["notifications"] if n["state"] == "ALARM"]
                if firing:
                    sub += " · alerts at " + ", ".join(
                        f"{n['threshold']:g}%" if n["threshold_type"] == "PERCENTAGE"
                        else money(n["threshold"]) for n in firing) + " sent"
                row = Adw.ActionRow(title=b["name"], subtitle=f"{sub} · {who}", use_markup=False)
                if b.get("limit") and b.get("actual") is not None:
                    ratio = b["actual"] / b["limit"]
                    bar = Gtk.LevelBar(min_value=0, max_value=1, valign=Gtk.Align.CENTER,
                                       value=min(ratio, 1.0))
                    bar.set_size_request(90, -1)
                    for o in ("low", "high", "full"):   # GTK's defaults are battery colours
                        bar.remove_offset_value(o)
                    bar.add_css_class("over" if ratio > 1 else "near" if ratio >= 0.85 else "fine")
                    row.add_suffix(bar)
                badge = label()
                badge.set_valign(Gtk.Align.CENTER)
                set_badge(badge, kind, text)
                row.add_suffix(badge)
                group_add(self.budget_group, row)
            for a in r.get("alarms") or []:
                found = True
                row = Adw.ActionRow(title=a["name"], use_markup=False,
                                    subtitle=f"Billing alarm above {money(a.get('threshold'))} · {who}")
                badge = label()
                badge.set_valign(Gtk.Align.CENTER)
                state = a.get("state")
                set_badge(badge, {"ALARM": "big", "OK": "gpu"}.get(state, "slow"),
                          {"ALARM": "Alarm", "OK": "OK"}.get(state, "No data"))
                row.add_suffix(badge)
                group_add(self.budget_group, row)
            if r.get("budgets_error") and "AccessDenied" in r["budgets_error"]:
                group_add(self.budget_group, Adw.ActionRow(
                    title=f"Can't read budgets for {who}",
                    subtitle="This sign-in isn't allowed to read AWS Budgets."))
            elif r.get("budgets_error") and key[0] == "gcp":
                found = True
                err = r["budgets_error"]
                hint = ("Enable the Cloud Billing Budget API in the export's project."
                        if "billingbudgets" in err or "SERVICE_DISABLED" in err else
                        "The account needs the Billing Account Viewer role." if "PERMISSION" in err
                        else err[:300])
                row = Adw.ActionRow(title=f"Can't read budgets for {who}", subtitle=hint,
                                    use_markup=False)
                row.set_subtitle_lines(3)
                group_add(self.budget_group, row)
        if not found:
            row = Adw.ActionRow(
                title="No budgets set" if any_cloud else "No cloud accounts",
                subtitle="A budget emails you before spending passes a limit. Create one in "
                         "the AWS or Google Cloud console under Billing, then Budgets."
                if any_cloud else "Add an AWS or Google Cloud account to see its budgets.")
            if any_aws:
                row.add_suffix(button("AWS", lambda: webbrowser.open(BUDGETS_URL), ("flat",),
                                      icon="adw-external-link-symbolic"))
            if self.cfg["gcp"]:
                row.add_suffix(button("Google Cloud", lambda: webbrowser.open(
                    finance.GCP_BUDGETS_URL), ("flat",), icon="adw-external-link-symbolic"))
            group_add(self.budget_group, row)

    def _show_accounts(self, res):
        clear(self.acct_group)
        for a in self.cfg["aws"]:
            r = res.get(("aws", a["profile"])) or {}
            if r.get("signed_out"):
                state = "signed out"
            elif r.get("error"):
                state = "couldn't read"
            elif r:
                state = f"account {r.get('account')}"
            else:
                state = "not read yet"
            row = Adw.ActionRow(title=a.get("label") or a["profile"], use_markup=False,
                                subtitle=f"AWS · CLI profile “{a['profile']}” · {state}")
            row.add_suffix(button("", lambda p=a["profile"]: self.sign_in(p), ("flat",),
                                  icon="dialog-password-symbolic",
                                  tooltip="Sign in again (opens your browser)"))
            row.add_suffix(button("", lambda acct=a: self.remove("aws", acct), ("flat",),
                                  icon="user-trash-symbolic", tooltip="Remove from the panel"))
            group_add(self.acct_group, row)
        for a in self.cfg["gcp"]:
            r = res.get(("gcp", a["id"])) or {}
            state = "signed out" if r.get("signed_out") else "couldn't read" if r.get("error") \
                else "not read yet" if not r else "billing export " + f"{a['project']}.{a['dataset']}"
            row = Adw.ActionRow(title=a.get("label") or "Google Cloud", use_markup=False,
                                subtitle=f"Google Cloud · {a['account']} · {state}")
            row.add_suffix(button("", lambda acct=a: self.sign_in_gcp(acct), ("flat",),
                                  icon="dialog-password-symbolic",
                                  tooltip="Sign in again (opens your browser)"))
            row.add_suffix(button("", lambda acct=a: self.remove("gcp", acct), ("flat",),
                                  icon="user-trash-symbolic", tooltip="Remove from the panel"))
            group_add(self.acct_group, row)
        for a in self.cfg["claude"]:
            plan = finance.PLAN_NAMES.get(a.get("plan"), "Plan")
            sub = f"Claude · {plan}"
            if a.get("plan") != "none":
                sub += f" · {money(float(a.get('price') or 0))}/" + \
                       ("yr" if a.get("period") == "yearly" else "mo")
            sub += " · Admin API key saved" if a.get("api_key") else " · no API key"
            row = Adw.ActionRow(title=a.get("label") or "Claude", subtitle=sub, use_markup=False)
            row.add_suffix(button("", lambda acct=a: self.edit_claude(acct), ("flat",),
                                  icon="document-edit-symbolic", tooltip="Edit"))
            row.add_suffix(button("", lambda acct=a: self.remove("claude", acct), ("flat",),
                                  icon="user-trash-symbolic", tooltip="Remove from the panel"))
            group_add(self.acct_group, row)
        if not self._order():
            group_add(self.acct_group, Adw.ActionRow(
                title="No accounts yet", subtitle="Add your AWS, Google Cloud and Claude accounts "
                                                  "with the buttons above. You can add several "
                                                  "of each."))

    # ---------------------------------------------------------- accounts ----

    def _save(self, reload=True):
        finance.save_config(self.cfg)
        self._show()
        if reload:
            self.load()

    def remove(self, kind, acct):
        name = acct.get("label") or acct.get("profile") or "this account"

        def go():
            if kind == "aws":
                self.cfg["aws"] = [a for a in self.cfg["aws"] if a is not acct]
                self.results.pop(("aws", acct["profile"]), None)
                finance.forget_cache("aws", acct["profile"])
            elif kind == "gcp":
                self.cfg["gcp"] = [a for a in self.cfg["gcp"] if a is not acct]
                self.results.pop(("gcp", acct["id"]), None)
                finance.forget_cache("gcp", acct["id"])
            else:
                self.cfg["claude"] = [a for a in self.cfg["claude"] if a is not acct]
                self.results.pop(("claude", acct["id"]), None)
                finance.forget_cache("claude", acct["id"])
                if acct.get("api_key"):
                    run_async(lambda: finance.delete_key(acct["id"]))
            self._save(reload=False)
        extra = " Its AWS CLI profile and sign-in stay as they are." if kind == "aws" else \
                " Its Google sign-in and billing export stay as they are." if kind == "gcp" else \
                (" Its Admin API key is deleted from the keyring." if acct.get("api_key") else "")
        self.win.confirm(f"Remove {name}?", "It stops being counted here." + extra, "Remove", go,
                         destructive=True)

    def sign_in(self, profile):
        self.win.toast("Finish signing in to AWS in your browser")

        def done(_r, err):
            if err:
                self.win.error("AWS sign-in didn't finish", str(err))
                return
            self.win.toast(f"Signed in to AWS profile “{profile}”")
            finance.forget_cache("aws", profile)
            self.load(force=False)
        run_async(lambda: finance.aws_login(profile), done)

    def add_aws(self):
        profiles = [p for p in finance.aws_profiles()
                    if p not in {a["profile"] for a in self.cfg["aws"]}]
        NEW = "New sign-in…"
        choices = profiles + [NEW]
        group = Adw.PreferencesGroup()
        name = Adw.EntryRow(title="Name, for example Personal or Work")
        combo = Adw.ComboRow(title="AWS CLI profile", model=Gtk.StringList.new(choices))
        newp = Adw.EntryRow(title="New profile name", visible=not profiles)
        group.add(name)
        group.add(combo)
        group.add(newp)

        def on_combo(*_):
            newp.set_visible(choices[combo.get_selected()] == NEW)
        combo.connect("notify::selected", on_combo)
        on_combo()

        d = Adw.AlertDialog(heading="Add an AWS account",
                            body="Pick the AWS CLI profile of an account you've signed in to, "
                                 "or sign in to another one: the panel runs “aws login”, "
                                 "which opens your browser.")
        d.set_extra_child(group)
        d.set_prefer_wide_layout(True)
        d.add_response("cancel", "Cancel")
        d.add_response("add", "Add")
        d.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("add")

        def on_response(_d, resp):
            if resp != "add":
                return
            pick = choices[combo.get_selected()]
            new = pick == NEW
            profile = newp.get_text().strip() if new else pick
            if not profile or any(c.isspace() for c in profile):
                self.win.toast("Type a profile name without spaces")
                return
            if any(a["profile"] == profile for a in self.cfg["aws"]):
                self.win.toast(f"“{profile}” is already added")
                return
            self.cfg["aws"].append({"profile": profile, "label": name.get_text().strip() or profile})
            if new:
                self._save(reload=False)
                self.sign_in(profile)
            else:
                self._save()
        d.connect("response", on_response)
        d.present(self.win)

    def sign_in_gcp(self, acct):
        self.win.toast("Finish signing in to Google in your browser")

        def done(_r, err):
            if err:
                self.win.error("Google sign-in didn't finish", str(err))
                return
            self.win.toast(f"Signed in as {acct['account']}")
            finance.forget_cache("gcp", acct["id"])
            self.load()
        run_async(lambda: finance.gcloud_login(acct["account"]), done)

    def add_gcp(self):
        if not finance.gcloud_installed():
            self.win.confirm("Install the Google Cloud CLI first",
                             "The panel reads Google Cloud through gcloud and bq. Install "
                             "Google Cloud CLI from Dev Tools, then add the account.",
                             "Open Dev Tools", lambda: self.win.show_page("devtools"))
            return
        accounts = finance.gcloud_accounts()
        NEW = "New sign-in…"
        choices = accounts + [NEW]
        group = Adw.PreferencesGroup()
        name = Adw.EntryRow(title="Name, for example Personal or Work")
        combo = Adw.ComboRow(title="Google account", model=Gtk.StringList.new(choices))
        project = Adw.EntryRow(title="Project ID of the billing export")
        dataset = Adw.EntryRow(title="Dataset name of the billing export")
        for w in (name, combo, project, dataset):
            group.add(w)
        link = Adw.ButtonRow(title="Open billing export settings", end_icon_name="adw-external-link-symbolic")
        link.connect("activated", lambda *_: webbrowser.open(finance.GCP_EXPORT_URL))
        group.add(link)

        d = Adw.AlertDialog(
            heading="Add Google Cloud",
            body="Google Cloud has no API for what you've spent, so the panel reads the billing "
                 "export to BigQuery. Turn it on once in the Cloud console under Billing, then "
                 "Billing export: choose Standard usage cost and pick a project and dataset, "
                 "then enter them here. It only has costs from the day you turn it on.\n\n"
                 "New sign-in runs “gcloud auth login”, which opens your browser.")
        d.set_extra_child(group)
        d.set_prefer_wide_layout(True)
        d.add_response("cancel", "Cancel")
        d.add_response("add", "Add")
        d.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)

        def on_response(_d, resp):
            if resp != "add":
                return
            pick = choices[combo.get_selected()]
            proj, ds = project.get_text().strip(), dataset.get_text().strip()
            if not proj or not ds or any(c.isspace() for c in proj + ds):
                self.win.error("Enter the export's project and dataset",
                               "Both are shown on the Billing export page in the Cloud console.")
                return
            acct = {"id": finance.new_id(), "label": name.get_text().strip() or "Google Cloud",
                    "account": None if pick == NEW else pick, "project": proj, "dataset": ds}
            if acct["account"] is None:
                self.win.toast("Finish signing in to Google in your browser")

            def check():
                if acct["account"] is None:
                    acct["account"] = finance.gcloud_login()
                return finance.gcp_export_tables(acct["account"], proj, ds)

            def checked(_tables, err):
                if err:
                    self.win.error("Couldn't add Google Cloud", str(err))
                    return
                self.cfg["gcp"].append(acct)
                self._save()
            self.win.toast("Checking the billing export…")
            run_async(check, checked)
        d.connect("response", on_response)
        d.present(self.win)

    def edit_claude(self, acct):
        new = acct is None
        acct = dict(acct or {"id": finance.new_id(), "plan": "pro", "price": 20.0,
                             "period": "monthly", "renews": "", "api_key": False})
        group = Adw.PreferencesGroup()
        name = Adw.EntryRow(title="Name, for example Personal or Work",
                            text=acct.get("label", ""))
        plan_keys = [k for k, _, _ in finance.PLANS]
        plan = Adw.ComboRow(title="Plan", model=Gtk.StringList.new([n for _, n, _ in finance.PLANS]),
                            selected=plan_keys.index(acct.get("plan", "pro")))
        price = Adw.SpinRow.new_with_range(0, 100000, 1)
        price.set_title("Price (USD)")
        price.set_digits(2)
        price.set_value(float(acct.get("price") or 0))
        period = Adw.ComboRow(title="Billed", model=Gtk.StringList.new(["Monthly", "Yearly"]),
                              selected=1 if acct.get("period") == "yearly" else 0)
        renews = Adw.EntryRow(title="Next renewal, as YYYY-MM-DD", text=acct.get("renews", ""))
        key = Adw.PasswordEntryRow(
            title="Admin API key (saved: leave empty to keep it)" if acct.get("api_key")
            else "Admin API key (optional)")
        for w in (name, plan, price, period, renews, key):
            group.add(w)
        forget = Adw.SwitchRow(title="Forget the saved key", visible=bool(acct.get("api_key")))
        group.add(forget)

        def on_plan(*_):
            k = plan_keys[plan.get_selected()]
            sub = k != "none"
            for w in (price, period, renews):
                w.set_sensitive(sub)
            if not new and k == acct.get("plan"):
                return
            price.set_value(dict((p, v) for p, _, v in finance.PLANS)[k])
        plan.connect("notify::selected", on_plan)
        for w in (price, period, renews):
            w.set_sensitive(plan_keys[plan.get_selected()] != "none")

        d = Adw.AlertDialog(
            heading="Add a Claude account" if new else f"Edit {acct.get('label') or 'Claude account'}",
            body="Enter the plan as claude.ai shows it under Settings, then Billing; the price "
                 "filled in is only a starting point.\n\nIf the account's organization also "
                 "uses the Claude API, add an Admin API key (Claude Console, Settings, then "
                 "Admin keys) to count its API spending. It's kept in your GNOME keyring.")
        d.set_extra_child(group)
        d.set_prefer_wide_layout(True)
        d.add_response("cancel", "Cancel")
        d.add_response("save", "Add" if new else "Save")
        d.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)

        def on_response(_d, resp):
            if resp != "save":
                return
            k = plan_keys[plan.get_selected()]
            date = renews.get_text().strip()
            if k != "none":
                try:
                    dt.date.fromisoformat(date)
                except ValueError:
                    self.win.error("Check the renewal date",
                                   "Type it as year-month-day, for example 2026-12-18.")
                    return
            typed = key.get_text().strip()
            if typed and not typed.startswith("sk-ant-"):
                self.win.error("That doesn't look like an Anthropic key",
                               "Admin API keys start with sk-ant-admin.")
                return
            acct.update(label=name.get_text().strip() or "Claude", plan=k,
                        price=round(price.get_value(), 2),
                        period="yearly" if period.get_selected() == 1 else "monthly",
                        renews=date if k != "none" else "")
            if not typed and not acct.get("api_key") and k == "none":
                self.win.toast("With no plan, add an Admin API key so there's something to count")

            def store():
                if typed:
                    finance.set_key(acct["id"], acct["label"], typed)
                    return True
                if forget.get_active():
                    finance.delete_key(acct["id"])
                    return False
                return acct.get("api_key", False)

            def stored(has_key, err):
                if err:
                    self.win.error("Couldn't save the key in the keyring", str(err))
                    return
                acct["api_key"] = bool(has_key)
                self.cfg["claude"] = [a for a in self.cfg["claude"] if a["id"] != acct["id"]] + [acct] \
                    if new else [acct if a["id"] == acct["id"] else a for a in self.cfg["claude"]]
                finance.forget_cache("claude", acct["id"])
                self._save()
            run_async(store, stored)
        d.connect("response", on_response)
        d.present(self.win)
