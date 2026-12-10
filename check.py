#!/usr/bin/env python3
"""SafeToCall external uptime check (runs in GitHub Actions every ~10 min; Python stdlib only).

Checks, from outside our own server:
  health  GET  https://safetocall.xyz/v1/health            -> 200 and {"status": "ok"}
  mcp     POST https://safetocall.xyz/mcp  (initialize)     -> 200 and result.serverInfo.name == "safetocall"
  quote   GET  https://safetocall.xyz/v1/check  (bare)      -> 402 with a decodable x402 v2 PAYMENT-REQUIRED quote
          (a bare /v1/check never runs a check and is never charged; no payment is ever sent)
  x402    GET  https://safetocall.xyz/.well-known/x402       -> 200 JSON
A run is "up" only if all four pass (one retry per check after 5 s, to ride out a runner network blip).
Appends one row to history/YYYY-MM.csv, then rewrites status.json, badge-uptime-30d.svg, badge-status.svg, README.md.
User-Agent contains "stc-selftest" so SafeToCall's own traffic stats exclude these probes.
"""
from __future__ import annotations

import base64
import csv
import datetime as dt
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("STC_BASE", "https://safetocall.xyz").rstrip("/")
REPO = os.environ.get("GITHUB_REPOSITORY", "AvrahamAdvisory/safetocall-status")
UA = f"stc-selftest-status/1.0 (+https://github.com/{REPO})"
HERE = os.path.dirname(os.path.abspath(__file__))
HIST = os.path.join(HERE, "history")
CHECKS = ("health", "mcp", "quote", "x402")
FIELDS = ["utc", "up"] + [f"{c}_{k}" for c in CHECKS for k in ("ok", "ms", "detail")]
TIMEOUT = 20


def _req(method: str, url: str, body: bytes | None = None, headers: dict | None = None):
    h = {"User-Agent": UA, "Cache-Control": "no-cache"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, method=method, headers=h)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, dict(r.headers), r.read(200_000), round((time.monotonic() - t0) * 1000)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read(200_000), round((time.monotonic() - t0) * 1000)


def check_health():
    st, _h, b, ms = _req("GET", f"{BASE}/v1/health")
    ok = st == 200 and json.loads(b).get("status") == "ok"
    return ok, ms, f"HTTP {st}"


def check_mcp():
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {},
        "clientInfo": {"name": "stc-selftest-status", "version": "1.0"}}}).encode()
    st, _h, b, ms = _req("POST", f"{BASE}/mcp", body, {"Content-Type": "application/json",
                                                         "Accept": "application/json, text/event-stream"})
    name = None
    if st == 200:
        txt = b.decode("utf-8", "replace")
        if txt.lstrip().startswith("{"):
            name = ((json.loads(txt).get("result") or {}).get("serverInfo") or {}).get("name")
        else:  # event stream: take the first data: line
            for ln in txt.splitlines():
                if ln.startswith("data:"):
                    name = ((json.loads(ln[5:]).get("result") or {}).get("serverInfo") or {}).get("name")
                    break
    return st == 200 and name == "safetocall", ms, f"HTTP {st}" + (f" server={name}" if name else "")


def check_quote():
    st, h, _b, ms = _req("GET", f"{BASE}/v1/check")
    hdr = {k.lower(): v for k, v in h.items()}.get("payment-required")
    amount = None
    if st == 402 and hdr:
        d = json.loads(base64.b64decode(hdr))
        acc = (d.get("accepts") or [{}])[0]
        if d.get("x402Version") == 2 and acc.get("payTo") and acc.get("amount"):
            amount = acc["amount"]
    return amount is not None, ms, f"HTTP {st}" + (f" amount={amount}" if amount else "")


def check_x402():
    st, _h, b, ms = _req("GET", f"{BASE}/.well-known/x402")
    ok = st == 200 and isinstance(json.loads(b), dict)
    return ok, ms, f"HTTP {st}"


def run_one(fn):
    for attempt in (1, 2):
        try:
            ok, ms, detail = fn()
        except Exception as e:  # noqa: BLE001
            ok, ms, detail = False, None, f"{type(e).__name__}"
        if ok or attempt == 2:
            return ok, ms, detail + (" (retry)" if attempt == 2 else "")
        time.sleep(5)


def read_history(days: int = 31) -> list[dict]:
    rows = []
    for f in sorted(glob.glob(os.path.join(HIST, "*.csv")))[-2:]:
        with open(f, newline="", encoding="utf-8") as fh:
            rows += list(csv.DictReader(fh))
    cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [r for r in rows if r.get("utc", "") >= cut]


def availability(rows: list[dict], hours: float, key: str = "up") -> dict:
    cut = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    sel = [r for r in rows if r["utc"] >= cut]
    up = sum(1 for r in sel if r.get(key) in ("1", "True", "true"))
    return {"runs": len(sel), "up": up, "pct": round(100.0 * up / len(sel), 2) if sel else None}


def badge(label: str, value: str, color: str) -> str:
    lw, vw = 7 * len(label) + 12, 7 * len(value) + 12
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{lw + vw}" height="20" role="img" '
            f'aria-label="{label}: {value}"><title>{label}: {value}</title>'
            f'<rect width="{lw}" height="20" fill="#555"/><rect x="{lw}" width="{vw}" height="20" fill="{color}"/>'
            f'<g fill="#fff" text-anchor="middle" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11">'
            f'<text x="{lw / 2}" y="14">{label}</text><text x="{lw + vw / 2}" y="14">{value}</text></g></svg>\n')


def color_for(pct) -> str:
    if pct is None:
        return "#9f9f9f"
    return "#2e7d32" if pct >= 99.5 else "#689f38" if pct >= 99.0 else "#f9a825" if pct >= 95.0 else "#c62828"


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    row = {"utc": now}
    for name, fn in zip(CHECKS, (check_health, check_mcp, check_quote, check_x402)):
        ok, ms, detail = run_one(fn)
        row.update({f"{name}_ok": int(ok), f"{name}_ms": "" if ms is None else ms, f"{name}_detail": detail[:80]})
    row["up"] = int(all(row[f"{c}_ok"] for c in CHECKS))
    os.makedirs(HIST, exist_ok=True)
    path = os.path.join(HIST, now[:7] + ".csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)

    rows = read_history()
    since = rows[0]["utc"] if rows else now
    av = {k: availability(rows, h) for k, h in (("24h", 24), ("7d", 24 * 7), ("30d", 24 * 30))}
    per_check = {c: availability(rows, 24 * 30, f"{c}_ok") for c in CHECKS}
    status = {
        "service": BASE, "checked_utc": now, "up_now": bool(row["up"]),
        "last_run": {c: {"ok": bool(row[f"{c}_ok"]), "ms": row[f"{c}_ms"], "detail": row[f"{c}_detail"]} for c in CHECKS},
        "availability": av, "availability_30d_per_check": per_check,
        "history_since_utc": since,
        "method": ("GitHub Actions cron every ~10 min (GitHub may delay or skip scheduled runs; availability = passing "
                   "runs / runs that happened). A run is up only if health, MCP initialize, the 402 quote of the bare "
                   "/v1/check and /.well-known/x402 all pass, each with one retry after 5 s. No payment is ever sent."),
        "source": f"https://github.com/{REPO}",
    }
    with open(os.path.join(HERE, "status.json"), "w", encoding="utf-8") as fh:
        json.dump(status, fh, indent=1)
        fh.write("\n")
    p30 = av["30d"]["pct"]
    with open(os.path.join(HERE, "badge-uptime-30d.svg"), "w", encoding="utf-8") as fh:
        fh.write(badge("uptime 30d", f"{p30:.2f}%" if p30 is not None else "n/a", color_for(p30)))
    with open(os.path.join(HERE, "badge-status.svg"), "w", encoding="utf-8") as fh:
        fh.write(badge("safetocall.xyz", "up" if row["up"] else "down", "#2e7d32" if row["up"] else "#c62828"))

    def pct(a):
        return "n/a" if a["pct"] is None else f'{a["pct"]:.2f}% ({a["up"]}/{a["runs"]} runs)'
    lines = [
        '# <img src="https://safetocall.xyz/logo.png" alt="SafeToCall logo" width="32" height="32"> SafeToCall status', "",
        "Uptime of [SafeToCall](https://safetocall.xyz): check the contract before your agent sends.", "",
        f"![status](badge-status.svg) ![uptime 30d](badge-uptime-30d.svg)", "",
        f"External checks of {BASE} from GitHub Actions, about every 10 minutes. Raw data: [`history/`](history/), "
        "machine-readable: [`status.json`](status.json).", "",
        f"Last run: **{now}** - {'all checks passed' if row['up'] else 'at least one check FAILED'}", "",
        "| check | last run | ms | 30-day pass rate |", "|---|---|---|---|",
    ]
    for c, what in zip(CHECKS, ("GET /v1/health", "MCP initialize (POST /mcp)", "402 quote (GET /v1/check, never charged)",
                                "GET /.well-known/x402")):
        lines.append(f"| {what} | {'pass' if row[f'{c}_ok'] else 'FAIL'} ({row[f'{c}_detail']}) | {row[f'{c}_ms']} | "
                     f"{pct(per_check[c])} |")
    lines += ["", "| window | availability (all four pass) |", "|---|---|"]
    lines += [f"| {k} | {pct(v)} |" for k, v in av.items()]
    lines += ["", f"History starts {since}. Until 30 days of runs exist, the 30-day number covers the runs so far.", "",
              "## Method", "", status["method"], "",
              "The probe User-Agent contains `stc-selftest`, so SafeToCall's own usage statistics leave these requests "
              "out. The service: https://safetocall.xyz - accuracy: https://safetocall.xyz/accuracy", ""]
    with open(os.path.join(HERE, "README.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(json.dumps({"up": row["up"], **{c: row[f"{c}_detail"] for c in CHECKS}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
