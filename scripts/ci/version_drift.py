"""Compare the versions pinned in the repo with upstream releases.

Prints a Markdown list of components that have fallen behind, or nothing
when everything is current. Run weekly by .github/workflows/version-drift.yml.
"""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOKEN = os.environ.get("GITHUB_TOKEN", "")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "version-drift"})
    if TOKEN and url.startswith("https://api.github.com/"):
        req.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def pinned(path, pattern):
    m = re.search(pattern, (ROOT / path).read_text(), re.M)
    if not m:
        raise SystemExit(f"pin not found in {path}")
    return m.group(1)


def ver(s):
    return tuple(int(x) for x in re.findall(r"\d+", s)[:3])


def releases(repo):
    return [r for r in get(f"https://api.github.com/repos/{repo}/releases?per_page=50")
            if not r["prerelease"] and not r["draft"]]


def check_k3s():
    cur = pinned("config/ansible/roles/k3s/defaults/main.yml", r'^k3s_version: "([^"]+)"')
    channels = {c["name"]: c["latest"] for c in get("https://update.k3s.io/v1-release/channels")["data"] if c.get("latest")}
    major, minor = ver(cur)[:2]
    out = []
    same_minor = channels.get(f"v{major}.{minor}")
    if same_minor and ver(same_minor) > ver(cur):
        out.append(f"k3s patch: {cur} -> {same_minor}")
    stable = channels["stable"]
    # Kubernetes supports the three newest minor versions.
    if ver(stable)[1] - minor >= 3:
        out.append(f"k3s minor {major}.{minor} is out of support (stable is {stable})")
    return out


def check_crs():
    cur = pinned("config/ansible/roles/modsecurity/defaults/main.yml", r'^modsecurity_crs_version: "([^"]+)"')
    line = ver(cur)[:2]
    lts = [r["tag_name"] for r in releases("coreruleset/coreruleset")
           if "LTS" in (r["name"] or "") and ver(r["tag_name"])[:2] == line]
    newest = max(lts, key=ver, default=cur)
    return [f"OWASP CRS LTS: {cur} -> {newest}"] if ver(newest) > ver(cur) else []


def check_openbao():
    cur = pinned("k8s/openbao/values-openbao.yaml", r'^\s+tag: "(\d+\.\d+\.\d+)"')
    newest = max((r["tag_name"] for r in releases("openbao/openbao")), key=ver)
    return [f"OpenBao: {cur} -> {newest.lstrip('v')}"] if ver(newest) > ver(cur) else []


def check_haveno():
    cur = pinned("apps/haveno/Dockerfile", r"^ARG VERSION=(\S+)")
    tags = [r["tag_name"] for r in releases("retoaccess1/haveno-reto") if "reto-release" in r["tag_name"]]
    newest = max(tags, key=ver)
    return [f"Haveno (Reto): {cur} -> {newest}"] if ver(newest) > ver(cur) else []


def check_monerod():
    cur = pinned("k8s/monerometrics/50-deployment-monerod.yaml", r"simple-monerod:(v[\d.]+)")
    tag = get("https://api.github.com/repos/monero-project/monero/releases/latest")["tag_name"]
    cur_t, new_t = tuple(map(int, re.findall(r"\d+", cur))), tuple(map(int, re.findall(r"\d+", tag)))
    return [f"monerod: {cur} -> {tag}"] if new_t > cur_t else []


def main():
    findings, errors = [], []
    for check in (check_k3s, check_crs, check_openbao, check_haveno, check_monerod):
        try:
            findings += check()
        except Exception as e:  # one broken source must not hide the others
            errors.append(f"{check.__name__}: {e}")
    for f in findings:
        print(f"- [ ] {f}")
    for e in errors:
        print(f"- check failed: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
