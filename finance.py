"""Spending across your AWS accounts and Claude accounts: this month so far,
projected for this month and next, budgets and billing alarms. No GTK here.

AWS is read with the AWS CLI, one CLI profile per account, so the panel never
sees AWS credentials: you sign in through `aws login` in your browser. Cost
Explorer charges $0.01 per request, so its answers are cached for 6 hours and
only re-read when you press Refresh. Budgets and alarms are free to read.

Google Cloud has no API for spend, so it's read from the billing export to
BigQuery (switched on once per billing account in the Cloud console) with the
Google Cloud CLI's `bq`, signed in with `gcloud auth login`. Budgets come from
the Cloud Billing Budget API. Google Cloud has no forecast API either, so
projections use the recent daily rate.

Claude subscriptions (Pro, Max, Team) have no billing API: you enter the plan,
price and renewal date once. An account that also spends on the Claude API can
add an Admin API key; its actual cost comes from Anthropic's Usage and Cost
Analytics API. Keys are kept in the GNOME keyring, never in a file.

All amounts are US dollars, before tax.
"""
import calendar
import datetime as dt
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                          "ai-control-panel")
CONFIG = os.path.join(CONFIG_DIR, "finance.json")
CACHE_DIR = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                         "ai-control-panel")
AWS_TTL = 6 * 3600       # Cost Explorer: $0.01 a request
CLAUDE_TTL = 3600        # Anthropic's cost data lands within 4 to 24 hours anyway

ANTHROPIC_API = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2026-10-21"
ANALYTICS_BETA = "analytics-usage-cost-2026-08-24"
KEYRING_SCHEMA = "io.github.mcmrobin.AIControlPanel.Finance"

# Starting prices (USD). Prices change and differ by country and plan, so the
# price is always editable: check yours at claude.ai under Settings > Billing.
PLANS = [
    ("pro", "Pro", 20.0),
    ("max5", "Max 5x", 100.0),
    ("max20", "Max 20x", 200.0),
    ("team", "Team", 30.0),
    ("enterprise", "Enterprise", 0.0),
    ("none", "No subscription (API only)", 0.0),
]
PLAN_NAMES = {k: n for k, n, _ in PLANS}


# ------------------------------------------------------------- settings ----

def load_config():
    try:
        with open(CONFIG) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    cfg.setdefault("aws", [])
    cfg.setdefault("claude", [])
    cfg.setdefault("gcp", [])
    return cfg


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG)


def new_id():
    return uuid.uuid4().hex[:12]


def _cache_get(name, ttl, today):
    p = os.path.join(CACHE_DIR, name)
    try:
        if time.time() - os.path.getmtime(p) < ttl:
            with open(p) as f:
                data = json.load(f)
            if data.get("date") == today.isoformat():   # month-to-date moves daily
                return data
    except (OSError, ValueError):
        pass
    return None


def _cache_put(name, data):
    os.makedirs(CACHE_DIR, exist_ok=True)
    p = os.path.join(CACHE_DIR, name)
    with open(p + ".tmp", "w") as f:
        json.dump(data, f)
    os.replace(p + ".tmp", p)


def forget_cache(kind, key):
    try:
        os.remove(os.path.join(CACHE_DIR, f"finance-{kind}-{key}.json"))
    except OSError:
        pass


# -------------------------------------------------------------- keyring ----

def _secret():
    import gi
    gi.require_version("Secret", "1")
    from gi.repository import Secret
    schema = Secret.Schema.new(KEYRING_SCHEMA, Secret.SchemaFlags.NONE,
                               {"account": Secret.SchemaAttributeType.STRING})
    return Secret, schema


def get_key(account_id):
    Secret, schema = _secret()
    return Secret.password_lookup_sync(schema, {"account": account_id}, None)


def set_key(account_id, label, key):
    Secret, schema = _secret()
    Secret.password_store_sync(schema, {"account": account_id}, Secret.COLLECTION_DEFAULT,
                               f"Claude Admin API key ({label})", key, None)


def delete_key(account_id):
    Secret, schema = _secret()
    Secret.password_clear_sync(schema, {"account": account_id}, None)


# ---------------------------------------------------------------- dates ----

def month_start(d):
    return d.replace(day=1)


def add_months(d, n):
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    return dt.date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))


def days_in_month(d):
    return calendar.monthrange(d.year, d.month)[1]


# ------------------------------------------------------------------ AWS ----

class AwsError(Exception):
    def __init__(self, text):
        super().__init__(text)
        low = text.lower()
        self.signed_out = any(s in low for s in (
            "aws login", "expired", "unable to locate credentials", "sso session",
            "refresh token", "invalidclienttokenid", "the config profile", "no credentials"))


def aws_bin():
    return shutil.which("aws") or os.path.expanduser("~/.local/bin/aws")


def aws_profiles():
    try:
        r = subprocess.run([aws_bin(), "configure", "list-profiles"], capture_output=True,
                           text=True, timeout=20, stdin=subprocess.DEVNULL)
        return [p for p in r.stdout.split() if p] if r.returncode == 0 else []
    except (OSError, subprocess.TimeoutExpired):
        return []


def _aws(profile, *args):
    """Run a read-only AWS CLI call; return parsed JSON. Billing APIs live in us-east-1."""
    cmd = [aws_bin(), *args, "--profile", profile, "--region", "us-east-1", "--output", "json"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise AwsError("The AWS CLI isn't installed. Install it from Dev Tools.")
    except subprocess.TimeoutExpired:
        raise AwsError("AWS didn't answer within a minute.")
    if r.returncode != 0:
        msg = r.stderr.strip().replace("aws: [ERROR]: ", "")
        raise AwsError(msg or f"aws {args[0]} failed")
    return json.loads(r.stdout or "{}")


def aws_login(profile):
    """Sign in with `aws login` (opens the browser). Blocks until done or 5 minutes."""
    r = subprocess.run([aws_bin(), "login", "--profile", profile, "--region", "us-east-1"],
                       capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise AwsError(r.stderr.strip() or "Sign-in didn't finish")


def _aws_costs(profile, today):
    """Month-to-date cost by service, plus a daily series, in one Cost Explorer call."""
    start, end = month_start(today), today + dt.timedelta(days=1)
    by_service, by_day, unit, token = {}, {}, "USD", None
    while True:
        args = ["ce", "get-cost-and-usage",
                "--time-period", f"Start={start},End={end}", "--granularity", "DAILY",
                "--metrics", "UnblendedCost", "--group-by", "Type=DIMENSION,Key=SERVICE"]
        if token:
            args += ["--next-page-token", token]
        d = _aws(profile, *args)
        for period in d.get("ResultsByTime", []):
            day = period["TimePeriod"]["Start"]
            for g in period.get("Groups", []):
                m = g["Metrics"]["UnblendedCost"]
                amt = float(m["Amount"])
                unit = m.get("Unit") or unit
                by_service[g["Keys"][0]] = by_service.get(g["Keys"][0], 0.0) + amt
                by_day[day] = by_day.get(day, 0.0) + amt
        token = d.get("NextPageToken")
        if not token:
            break
    return by_service, by_day, unit


def _aws_forecast(profile, today):
    """Cost Explorer's forecast for the rest of this month and all of next month,
    or None when the account is too new to forecast."""
    start = today + dt.timedelta(days=1)
    end = add_months(month_start(today), 2)
    try:
        d = _aws(profile, "ce", "get-cost-forecast", "--time-period", f"Start={start},End={end}",
                 "--metric", "UNBLENDED_COST", "--granularity", "MONTHLY")
    except AwsError as e:
        if "DataUnavailable" in str(e) or "historical data" in str(e):
            return None
        raise
    rest, nxt = 0.0, None
    for p in d.get("ForecastResultsByTime", []):
        s = dt.date.fromisoformat(p["TimePeriod"]["Start"])
        v = float(p["MeanValue"])
        if (s.year, s.month) == (today.year, today.month):
            rest += v
        else:
            nxt = v
    return {"rest": rest, "next": nxt}


def run_rate(spent, by_day, today):
    """(projected this month, estimate for next month) from daily costs.

    Monthly fees (support plans, etc.) post as one lump, so the daily rate is
    the median of the last 7 full days: a lump doesn't move it. Next month is
    this month's lumps again plus a full month at that rate."""
    full = [v for d, v in sorted(by_day.items()) if d < today.isoformat()][-7:]
    rate = sorted(full)[len(full) // 2] if full else 0.0
    left = days_in_month(today) - today.day   # today is already partly in `spent`
    lumps = max(0.0, spent - rate * today.day)
    nxt_days = days_in_month(add_months(month_start(today), 1))
    return spent + rate * left, lumps + rate * nxt_days


def _aws_budgets(profile, account):
    try:
        d = _aws(profile, "budgets", "describe-budgets", "--account-id", account)
    except AwsError as e:
        return None, str(e)
    out = []
    for b in d.get("Budgets", []):
        lim = b.get("BudgetLimit") or {}
        calc = b.get("CalculatedSpend") or {}
        limit = float(lim["Amount"]) if lim.get("Amount") else None
        actual = float(calc["ActualSpend"]["Amount"]) if calc.get("ActualSpend") else None
        forecast = float(calc["ForecastedSpend"]["Amount"]) if calc.get("ForecastedSpend") else None
        try:
            n = _aws(profile, "budgets", "describe-notifications-for-budget",
                     "--account-id", account, "--budget-name", b["BudgetName"])
            notes = [{"type": x.get("NotificationType"), "threshold": x.get("Threshold"),
                      "threshold_type": x.get("ThresholdType", "PERCENTAGE"),
                      "state": x.get("NotificationState", "OK")}
                     for x in n.get("Notifications", [])]
        except AwsError:
            notes = []
        out.append({"name": b["BudgetName"], "type": b.get("BudgetType"),
                    "period": b.get("TimeUnit"), "limit": limit, "unit": lim.get("Unit", "USD"),
                    "actual": actual, "forecast": forecast, "notifications": notes,
                    "status": budget_status(limit, actual, forecast, notes)})
    return out, None


def budget_status(limit, actual, forecast, notes):
    """over / alarm / forecast / ok."""
    if limit and actual is not None and actual > limit:
        return "over"
    if any(n["state"] == "ALARM" for n in notes):
        return "alarm"
    if limit and forecast is not None and forecast > limit:
        return "forecast"
    return "ok"


def _aws_alarms(profile):
    try:
        d = _aws(profile, "cloudwatch", "describe-alarms")
    except AwsError as e:
        return None, str(e)
    out = []
    for a in d.get("MetricAlarms", []):
        if a.get("Namespace") != "AWS/Billing":
            continue
        out.append({"name": a["AlarmName"], "state": a.get("StateValue"),
                    "threshold": a.get("Threshold"), "reason": a.get("StateReason", "")})
    return out, None


def aws_account(acct, force=False, today=None):
    today = today or dt.date.today()
    profile = acct["profile"]
    name = f"finance-aws-{profile}.json"
    if not force:
        cached = _cache_get(name, AWS_TTL, today)
        if cached:
            return cached
    res = {"kind": "aws", "key": profile, "date": today.isoformat(), "fetched": time.time()}
    try:
        ident = _aws(profile, "sts", "get-caller-identity")
    except AwsError as e:
        res.update(error=str(e), signed_out=e.signed_out)
        return res          # not cached: signing in should show at once
    res["account"] = ident.get("Account")
    res["arn"] = ident.get("Arn")
    try:
        services, days, unit = _aws_costs(profile, today)
        forecast = _aws_forecast(profile, today)
    except AwsError as e:
        res.update(error=str(e), signed_out=e.signed_out)
        return res
    spent = sum(services.values())
    res["currency"] = unit
    res["items"] = sorted(([k, v] for k, v in services.items()), key=lambda x: -x[1])
    res["daily"] = sorted(days.items())
    if forecast:
        res["projected"] = spent + forecast["rest"]
        res["next"] = forecast["next"] if forecast["next"] is not None else res["projected"]
        res["estimate"] = "AWS Cost Explorer forecast"
    else:
        res["projected"], res["next"] = run_rate(spent, days, today)
        res["estimate"] = "Estimated from recent daily spend (account too new for AWS to forecast)"
    res["spent"] = spent
    res["budgets"], res["budgets_error"] = _aws_budgets(profile, res["account"])
    res["alarms"], res["alarms_error"] = _aws_alarms(profile)
    _cache_put(name, res)
    return res


# --------------------------------------------------------- Google Cloud ----

GCP_TTL = 3 * 3600          # the export itself only lands a few times a day
GCP_EXPORT_URL = "https://console.cloud.google.com/billing/export"
GCP_BUDGETS_URL = "https://console.cloud.google.com/billing/budgets"


class GcpError(Exception):
    def __init__(self, text):
        super().__init__(text)
        low = text.lower()
        self.signed_out = any(s in low for s in (
            "reauthentication", "refreshing your current auth tokens", "gcloud auth login",
            "do not currently have an active account", "invalid_grant", "credentials"))


def gcloud_bin(name="gcloud"):
    return shutil.which(name) or f"/usr/bin/{name}"


def gcloud_installed():
    return bool(shutil.which("gcloud") and shutil.which("bq"))


def _gcloud(account, args, timeout=90, tool="gcloud"):
    """Run gcloud or bq as one signed-in Google account (without changing which
    account is active for your own gcloud use). Returns parsed JSON."""
    env = dict(os.environ, CLOUDSDK_CORE_ACCOUNT=account, CLOUDSDK_CORE_DISABLE_PROMPTS="1")
    cmd = [gcloud_bin(tool)] + (["--headless", "--format=json"] if tool == "bq" else []) + \
        args + (["--format=json"] if tool == "gcloud" else [])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, env=env)
    except FileNotFoundError:
        raise GcpError("The Google Cloud CLI isn't installed. Install it from Dev Tools.")
    except subprocess.TimeoutExpired:
        raise GcpError("Google Cloud didn't answer in time.")
    if r.returncode != 0:
        msg = (r.stderr.strip() or r.stdout.strip()).splitlines()
        msg = " ".join(l for l in msg if l.strip() and not l.startswith("WARNING"))[-600:]
        raise GcpError(msg or f"{tool} failed")
    out = r.stdout.strip()
    return json.loads(out) if out else []


def gcloud_accounts():
    if not gcloud_installed():
        return []
    try:
        r = subprocess.run([gcloud_bin(), "auth", "list", "--format=json"], capture_output=True,
                           text=True, timeout=30, stdin=subprocess.DEVNULL)
        return [a["account"] for a in json.loads(r.stdout or "[]")] if r.returncode == 0 else []
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def gcloud_login(account=None):
    """Sign in with `gcloud auth login` (opens the browser). Returns the account
    that signed in. Blocks until done or 5 minutes."""
    before = set(gcloud_accounts())
    cmd = [gcloud_bin(), "auth", "login", "--brief", "--quiet"] + ([account] if account else [])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise GcpError(r.stderr.strip()[-600:] or "Sign-in didn't finish")
    if account:
        return account
    new = [a for a in gcloud_accounts() if a not in before]
    if new:
        return new[0]
    for line in (r.stdout + r.stderr).splitlines():   # signed in again to a known account
        if "logged in as" in line.lower():
            return line.split("[")[-1].split("]")[0]
    raise GcpError("Signed in, but couldn't tell which account. Pick it from the list.")


def gcp_export_tables(account, project, dataset):
    """The billing export tables in a dataset (one per billing account)."""
    rows = _gcloud(account, ["ls", "--max_results=1000", f"{project}:{dataset}"], tool="bq")
    names = [t["tableReference"]["tableId"] for t in rows if "tableReference" in t]
    std = [n for n in names if n.startswith("gcp_billing_export_v1_")]
    detailed = [n for n in names if n.startswith("gcp_billing_export_resource_v1_")]
    # The detailed export holds the same costs; use it only where there's no standard one.
    accts = {n.split("_v1_", 1)[1] for n in std}
    tables = std + [n for n in detailed if n.split("_v1_", 1)[1] not in accts]
    if not tables:
        raise GcpError(f"No billing export tables in {project}:{dataset}. Turn on the BigQuery "
                       "export under Billing, then Billing export; the first data can take a "
                       "few hours to arrive.")
    return tables


def _gcp_billing_account(table):
    return table.split("_v1_", 1)[1].replace("_", "-")


GCP_SQL = """
SELECT service.description AS service, service.id AS service_id,
  IFNULL(project.id, '(no project)') AS project, project.number AS project_number,
  FORMAT_DATE('%F', DATE(usage_start_time)) AS day, currency,
  SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS net,
  SUM((cost + IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0))
      / IFNULL(NULLIF(currency_conversion_rate, 0), 1)) AS usd
FROM `{table}`
WHERE invoice.month = '{month}'
GROUP BY 1, 2, 3, 4, 5, 6
"""


def _gcp_rows(account, project, dataset, table, today):
    sql = GCP_SQL.format(table=f"{project}.{dataset}.{table}", month=today.strftime("%Y%m"))
    return _gcloud(account, [f"--project_id={project}", "query", "--use_legacy_sql=false",
                             "--max_rows=100000", sql], tool="bq", timeout=120)


def _money_amount(m):
    return float(m.get("units") or 0) + (m.get("nanos") or 0) / 1e9


def _gcp_budgets(account, project, billing_account, rows, projected_native):
    try:
        data = _gcloud(account, ["billing", "budgets", "list",
                                 f"--billing-account={billing_account}",
                                 f"--billing-project={project}"])
    except GcpError as e:
        return None, str(e)
    out = []
    for b in data or []:
        amt = b.get("amount") or {}
        spec = amt.get("specifiedAmount")
        limit = _money_amount(spec) if spec else None
        unit = (spec or {}).get("currencyCode", "USD")
        f = b.get("budgetFilter") or {}
        monthly = f.get("calendarPeriod", "MONTH") == "MONTH" and not f.get("customPeriod")
        projects = {p.split("/")[-1] for p in f.get("projects", [])}
        services = {s.split("/")[-1] for s in f.get("services", [])}
        actual = None
        if monthly:
            sel = [r for r in rows
                   if (not projects or str(r.get("project_number")) in projects)
                   and (not services or r.get("service_id") in services)]
            actual = sum(float(r["net"] or 0) for r in sel)
        forecast = None
        if actual is not None and not projects and not services:
            forecast = projected_native
        notes = []
        for t in b.get("thresholdRules", []):
            pct = float(t.get("thresholdPercent", 0))
            basis = t.get("spendBasis", "CURRENT_SPEND")
            value = forecast if basis == "FORECASTED_SPEND" else actual
            crossed = limit and value is not None and value >= pct * limit
            notes.append({"type": "FORECASTED" if basis == "FORECASTED_SPEND" else "ACTUAL",
                          "threshold": pct * 100, "threshold_type": "PERCENTAGE",
                          "state": "ALARM" if crossed and basis != "FORECASTED_SPEND" else "OK"})
        out.append({"name": b.get("displayName") or b.get("name", "").split("/")[-1],
                    "type": "COST", "period": "MONTHLY" if monthly else None,
                    "limit": limit, "unit": unit, "actual": actual, "forecast": forecast,
                    "notifications": notes, "console": GCP_BUDGETS_URL,
                    "last_period": "lastPeriodAmount" in amt,
                    "status": budget_status(limit, actual, forecast, notes)})
    return out, None


def gcp_account(acct, force=False, today=None):
    today = today or dt.date.today()
    name = f"finance-gcp-{acct['id']}.json"
    if not force:
        cached = _cache_get(name, GCP_TTL, today)
        if cached:
            return cached
    res = {"kind": "gcp", "key": acct["id"], "date": today.isoformat(), "fetched": time.time(),
           "currency": "USD"}
    account, project, dataset = acct["account"], acct["project"], acct["dataset"]
    try:
        tables = gcp_export_tables(account, project, dataset)
        rows = []
        for t in tables:
            rows += _gcp_rows(account, project, dataset, t, today)
    except GcpError as e:
        res.update(error=str(e), signed_out=e.signed_out)
        return res
    services, projects, days, native, native_cur = {}, {}, {}, 0.0, set()
    for r in rows:
        usd = float(r.get("usd") or 0)
        services[r["service"]] = services.get(r["service"], 0.0) + usd
        projects[r["project"]] = projects.get(r["project"], 0.0) + usd
        days[r["day"]] = days.get(r["day"], 0.0) + usd
        native += float(r.get("net") or 0)
        native_cur.add(r.get("currency"))
    spent = sum(services.values())
    res["billing_accounts"] = [_gcp_billing_account(t) for t in tables]
    res["items"] = sorted(([k, v] for k, v in services.items()), key=lambda x: -x[1])
    res["projects"] = sorted(([k, v] for k, v in projects.items()), key=lambda x: -x[1])
    res["daily"] = sorted(days.items())
    res["spent"] = spent
    res["projected"], res["next"] = run_rate(spent, days, today)
    res["estimate"] = ("Estimated from recent daily spend (Google Cloud has no forecast API). "
                       "The billing export runs several hours behind.")
    if native_cur - {"USD", None}:
        res["native_currency"] = sorted(native_cur - {None})
    ratio = (native / spent) if spent else 1.0
    budgets, errs = [], []
    for ba in res["billing_accounts"]:
        b, err = _gcp_budgets(account, project, ba, rows, res["projected"] * ratio)
        budgets += b or []
        if err:
            errs.append(err)
    res["budgets"], res["budgets_error"] = budgets, "; ".join(errs) or None
    _cache_put(name, res)
    return res


# --------------------------------------------------------------- Claude ----

def charges_in_month(acct, year, month):
    """Subscription charge dates in a month, from the renewal date and period."""
    try:
        anchor = dt.date.fromisoformat(acct.get("renews") or "")
    except ValueError:
        return []
    price = float(acct.get("price") or 0)
    if price <= 0:
        return []
    if acct.get("period") == "yearly" and anchor.month != month:
        return []
    day = min(anchor.day, calendar.monthrange(year, month)[1])
    return [dt.date(year, month, day)]


def next_renewal(acct, today):
    for i in range(0, 13):
        m = add_months(month_start(today), i)
        for d in charges_in_month(acct, m.year, m.month):
            if d >= today:
                return d
    return None


class ClaudeError(Exception):
    pass


def _anthropic_get(key, path, params):
    q = urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(f"{ANTHROPIC_API}{path}?{q}", headers={
        "x-api-key": key, "anthropic-version": ANTHROPIC_VERSION,
        "anthropic-beta": ANALYTICS_BETA, "user-agent": "ai-control-panel"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e).get("error", {}).get("message", "")
        except ValueError:
            msg = ""
        if e.code == 401:
            raise ClaudeError("Anthropic rejected the Admin API key. Check it in the Claude Console.")
        if e.code in (403, 404):
            raise ClaudeError("This key can't read cost data. It must be an Admin API key "
                              f"(sk-ant-admin…) of a Console organization. {msg}".strip())
        raise ClaudeError(f"Anthropic API error {e.code}: {msg}".strip())
    except urllib.error.URLError as e:
        raise ClaudeError(f"Couldn't reach Anthropic: {e.reason}")


def _claude_api_cost(key, today):
    """This month's API cost by model, in dollars."""
    start = month_start(today)
    params = {"starting_at": f"{start.isoformat()}T00:00:00Z", "group_by[]": ["model"],
              "limit": 1000}
    by_model, refreshed, page = {}, None, None
    while True:
        p = dict(params, **({"page": page} if page else {}))
        d = _anthropic_get(key, "/v1/organizations/analytics/cost", p)
        for row in d.get("data", []):
            model = (row.get("group") or {}).get("model") or "Other"
            cents = float((row.get("cost") or {}).get("amount") or 0)
            by_model[model] = by_model.get(model, 0.0) + cents / 100
        refreshed = d.get("data_refreshed_at") or refreshed
        if d.get("has_more") and d.get("next_page"):
            page = d["next_page"]
        else:
            break
    return by_model, refreshed


def claude_account(acct, force=False, today=None):
    today = today or dt.date.today()
    res = {"kind": "claude", "key": acct["id"], "date": today.isoformat(), "fetched": time.time(),
           "currency": "USD", "items": []}
    nxt = add_months(month_start(today), 1)
    this_charges = charges_in_month(acct, today.year, today.month)
    price = float(acct.get("price") or 0)
    sub_spent = sum(price for d in this_charges if d <= today)
    sub_proj = sum(price for _ in this_charges)
    sub_next = sum(price for _ in charges_in_month(acct, nxt.year, nxt.month))
    renews = next_renewal(acct, today)
    res["renews"] = renews.isoformat() if renews else None
    if acct.get("plan") != "none":
        res["items"].append([f"{PLAN_NAMES.get(acct.get('plan'), 'Subscription')} subscription",
                             sub_spent])
    spent, proj, nxt_amt = sub_spent, sub_proj, sub_next

    if acct.get("api_key"):
        name = f"finance-claude-{acct['id']}.json"
        api = None if force else _cache_get(name, CLAUDE_TTL, today)
        if not api:
            try:
                key = get_key(acct["id"])
            except Exception as e:  # keyring locked or missing
                key, res["error"] = None, f"Couldn't read the key from the keyring: {e}"
            if not key and "error" not in res:
                res["error"] = "The saved Admin API key is missing from the keyring. Add it again."
            if key:
                try:
                    by_model, refreshed = _claude_api_cost(key, today)
                    api = {"date": today.isoformat(), "models": by_model, "refreshed": refreshed}
                    _cache_put(name, api)
                except ClaudeError as e:
                    res["error"] = str(e)
        if api:
            total = sum(api["models"].values())
            res["api_refreshed"] = api.get("refreshed")
            for m, v in sorted(api["models"].items(), key=lambda x: -x[1]):
                res["items"].append([f"API · {m}", v])
            # Project from the share of the month the data covers.
            try:
                upto = dt.datetime.fromisoformat(api["refreshed"].replace("Z", "+00:00"))
            except (AttributeError, ValueError):
                upto = dt.datetime.now(dt.timezone.utc)
            m0 = dt.datetime(today.year, today.month, 1, tzinfo=dt.timezone.utc)
            frac = max((upto - m0).total_seconds() / (days_in_month(today) * 86400), 1 / 24)
            api_proj = total / min(frac, 1.0)
            spent += total
            proj += api_proj
            nxt_amt += api_proj
            res["estimate"] = "API usage projected from this month's rate"
    res.update(spent=spent, projected=proj, next=nxt_amt)
    return res


# -------------------------------------------------------------- summary ----

def read_all(cfg, force=False):
    """Read every account in parallel. Returns {(kind, key): result}."""
    jobs = [("aws", a["profile"], aws_account, a) for a in cfg["aws"]] + \
           [("gcp", a["id"], gcp_account, a) for a in cfg["gcp"]] + \
           [("claude", a["id"], claude_account, a) for a in cfg["claude"]]
    out = {}
    if not jobs:
        return out
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fn, a, force): (kind, key) for kind, key, fn, a in jobs}
        for f, k in futs.items():
            try:
                out[k] = f.result()
            except Exception as e:  # one broken account never hides the rest
                out[k] = {"kind": k[0], "key": k[1], "error": str(e)}
    return out


def totals(results):
    t = {"spent": 0.0, "projected": 0.0, "next": 0.0, "missing": 0}
    for r in results.values():
        if r.get("spent") is None:
            t["missing"] += 1
            continue
        for k in ("spent", "projected", "next"):
            t[k] += r.get(k) or 0.0
    return t


def alerts(results, labels):
    """Over-budget budgets, budgets in alarm, and billing alarms that are firing."""
    out = []
    for k, r in results.items():
        who = labels.get(k, k[1])
        for b in r.get("budgets") or []:
            if b["status"] in ("over", "alarm", "forecast"):
                out.append({"level": "error" if b["status"] != "forecast" else "warning",
                            "kind": "budget", "who": who, **b})
        for a in r.get("alarms") or []:
            if a["state"] == "ALARM":
                out.append({"level": "error", "kind": "alarm", "who": who, **a})
    return out


if __name__ == "__main__":
    cfg = load_config()
    print(json.dumps(read_all(cfg), indent=2, default=str))
