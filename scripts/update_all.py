#!/usr/bin/env python3
"""Bi-weekly upstream sync & MRS compiler for closingheart/ruleofclosing.

Syncs:
  1. adblock/adblock-for-dnsmasq.conf from privacy-protection-tools/anti-AD
  2. 20 Mihomo rulesets (18 domain/ipcidr compiled to mihomo/mrs/*.mrs +
     2 classical YAML: mihomo/yaml/p2p_direct.yaml & vae.yaml) while preserving
     all custom rules & pruning rules defined in mihomo/custom/.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIHOMO_DIR = ROOT / "mihomo"
RULE_SET_DIR = MIHOMO_DIR / "yaml"
MRS_DIR = MIHOMO_DIR / "mrs"
CUSTOM_DIR = MIHOMO_DIR / "custom"
ADBLOCK_DIR = ROOT / "adblock"

USER_AGENT = "ruleofclosing-sync/1.1 (+https://github.com/closingheart/ruleofclosing)"

ADBLOCK_URLS = [
    "https://raw.githubusercontent.com/privacy-protection-tools/anti-AD/master/adblock-for-dnsmasq.conf",
    "https://anti-ad.net/anti-ad-for-dnsmasq.conf",
]
ADBLOCK_MIN_BYTES = 500_000
ADBLOCK_MIN_RULES = 30_000

META_GEOSITE = "https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/refs/heads/meta/geo/geosite"
META_GEOIP = "https://raw.githubusercontent.com/MetaCubeX/meta-rules-dat/refs/heads/meta/geo/geoip"


@dataclass(frozen=True)
class RuleDef:
    name: str
    behavior: str  # domain | ipcidr | classical
    kind: str      # remote | list | custom | custom_yaml
    url: str = ""


RULE_DEFS: list[RuleDef] = [
    RuleDef("fakeip-filter",   "domain",    "list",        "https://raw.githubusercontent.com/DustinWin/ruleset_geodata/refs/heads/mihomo-ruleset/fakeip-filter.list"),
    RuleDef("p2p_direct",      "classical", "custom_yaml"),
    RuleDef("reject",          "domain",    "remote",      f"{META_GEOSITE}/category-ads-all.yaml"),
    RuleDef("ai",              "domain",    "remote",      f"{META_GEOSITE}/category-ai-!cn.yaml"),
    RuleDef("games",           "domain",    "remote",      f"{META_GEOSITE}/category-games.yaml"),
    RuleDef("onedrive",        "domain",    "remote",      f"{META_GEOSITE}/onedrive.yaml"),
    RuleDef("ehgallery",       "domain",    "custom"),
    RuleDef("lightnovel",      "domain",    "custom"),
    RuleDef("vae",             "classical", "custom_yaml"),
    RuleDef("telegram_domain", "domain",    "remote",      f"{META_GEOSITE}/telegram.yaml"),
    RuleDef("telegram_ip",     "ipcidr",    "remote",      f"{META_GEOIP}/telegram.yaml"),
    RuleDef("github",          "domain",    "remote",      f"{META_GEOSITE}/github.yaml"),
    RuleDef("google",          "domain",    "remote",      f"{META_GEOSITE}/google.yaml"),
    RuleDef("microsoft",       "domain",    "remote",      f"{META_GEOSITE}/microsoft.yaml"),
    RuleDef("apple",           "domain",    "remote",      f"{META_GEOSITE}/apple.yaml"),
    RuleDef("paypal",          "domain",    "remote",      f"{META_GEOSITE}/paypal.yaml"),
    RuleDef("proxy",           "domain",    "remote",      f"{META_GEOSITE}/geolocation-!cn.yaml"),
    RuleDef("gfw",             "domain",    "remote",      f"{META_GEOSITE}/gfw.yaml"),
    RuleDef("direct",          "domain",    "remote",      f"{META_GEOSITE}/cn.yaml"),
    RuleDef("cn_ip",           "ipcidr",    "remote",      f"{META_GEOIP}/cn.yaml"),
]

PRUNE_REGEX = {
    "microsoft": re.compile(
        r"(\.cn\b|\.cn[\"']|\+\.cn|\.com\.cn|\.net\.cn|\.org\.cn|chinacloud|windowsazure\.cn|bing\.com\.cn|cn\.bing)",
        re.IGNORECASE,
    ),
    "games": re.compile(
        r"(\.cn\b|\.cn[\"']|\+\.cn|\.com\.cn|\.net\.cn|\.org\.cn|4399|wanmei|mihoyo|tencent|wegame)",
        re.IGNORECASE,
    ),
    "paypal": re.compile(
        r"(\.cn\b|\.cn[\"']|\+\.cn|\.com\.cn|\.net\.cn|\.org\.cn|beibao|anfutong)",
        re.IGNORECASE,
    ),
}
GAMES_KEEP_REGEX = re.compile(r"cncrivals", re.IGNORECASE)
PAYLOAD_LINE_RE = re.compile(r"^\s*-\s*(.+?)\s*$")
ADBLOCK_LINE_RE = re.compile(r"^address=/[^/\s]+/$")


def fetch_text(urls: list[str], timeout: int = 45) -> tuple[str | None, str]:
    last_err = ""
    for url in urls:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    raw = resp.read()
                    if len(raw) > 10:
                        return raw.decode("utf-8", errors="replace").replace("\r\n", "\n"), url
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = f"{url}: {exc}"
    return None, last_err


def read_list_file(path: Path) -> list[str]:
    if not path.is_file():
        return []
    entries: list[str] = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        entries.append(s)
    return entries


def extract_yaml_payload(text: str) -> list[str]:
    items: list[str] = []
    for line in text.splitlines():
        m = PAYLOAD_LINE_RE.match(line)
        if not m:
            continue
        val = m.group(1).strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1].strip()
        if val:
            items.append(val)
    return items


def format_yaml_payload(items: list[str], indent: str = "    ") -> str:
    lines = ["payload:"]
    for item in items:
        lines.append(f"{indent}- {item}")
    return "\n".join(lines) + "\n"


def sync_adblock() -> tuple[str, int, float]:
    ADBLOCK_DIR.mkdir(parents=True, exist_ok=True)
    dst = ADBLOCK_DIR / "adblock-for-dnsmasq.conf"
    content, info = fetch_text(ADBLOCK_URLS, timeout=90)
    if content is None:
        if dst.is_file():
            existing = dst.read_text(encoding="utf-8", errors="replace")
            rules = sum(1 for ln in existing.splitlines() if ADBLOCK_LINE_RE.match(ln.strip()))
            return f"Fallback (cached; err={info})", rules, dst.stat().st_size / 1024
        raise RuntimeError(f"Failed to download adblock-for-dnsmasq.conf: {info}")

    lines = [ln.rstrip() for ln in content.splitlines()]
    normalized = "\n".join(lines) + "\n"
    size_bytes = len(normalized.encode("utf-8"))
    rule_count = sum(1 for ln in lines if ADBLOCK_LINE_RE.match(ln))
    if size_bytes < ADBLOCK_MIN_BYTES or rule_count < ADBLOCK_MIN_RULES:
        if dst.is_file():
            existing = dst.read_text(encoding="utf-8", errors="replace")
            old_rules = sum(1 for ln in existing.splitlines() if ADBLOCK_LINE_RE.match(ln.strip()))
            return (
                f"Rejected invalid upstream ({size_bytes}B, {rule_count} rules; kept cached)",
                old_rules,
                dst.stat().st_size / 1024,
            )
        raise RuntimeError(f"Invalid adblock-for-dnsmasq.conf: {size_bytes}B, {rule_count} rules")

    dst.write_text(normalized, encoding="utf-8", newline="\n")
    return f"Updated ({info.split('/')[2]})", rule_count, size_bytes / 1024


def compile_mrs(mihomo_bin: str, behavior: str, yaml_path: Path, mrs_path: Path) -> None:
    cmd = [mihomo_bin, "convert-ruleset", behavior, "yaml", str(yaml_path), str(mrs_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not mrs_path.is_file() or mrs_path.stat().st_size == 0:
        raise RuntimeError(
            f"mihomo convert-ruleset failed for {yaml_path.name} (rc={proc.returncode}): "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync upstream rulesets and anti-AD into closingheart/ruleofclosing")
    parser.add_argument("--mihomo", default="mihomo", help="Path to mihomo binary for convert-ruleset")
    parser.add_argument("--skip-compile", action="store_true", help="Skip mihomo convert-ruleset compilation")
    args = parser.parse_args()

    RULE_SET_DIR.mkdir(parents=True, exist_ok=True)
    MRS_DIR.mkdir(parents=True, exist_ok=True)

    ai_extra = read_list_file(CUSTOM_DIR / "ai-extra.txt")
    discord_rules = read_list_file(CUSTOM_DIR / "discord-to-ai.txt")
    fakeip_extra = read_list_file(CUSTOM_DIR / "fakeip-extra.txt")
    discord_lower = {r.lower() for r in discord_rules}

    ad_status, ad_count, ad_kb = sync_adblock()
    print(f"[adblock] {ad_status} | {ad_count} rules | {ad_kb:.1f} KB")

    rows: list[str] = []
    failed = False

    for rdef in RULE_DEFS:
        yaml_path = RULE_SET_DIR / f"{rdef.name}.yaml"
        mrs_path = MRS_DIR / f"{rdef.name}.mrs"
        notes: list[str] = []

        prev_ai: list[str] = []
        if rdef.name == "ai" and yaml_path.is_file():
            prev_ai = extract_yaml_payload(yaml_path.read_text(encoding="utf-8-sig"))

        if rdef.kind == "custom":
            if not yaml_path.is_file():
                raise RuntimeError(f"Custom ruleset missing: {yaml_path}")
            dl_status = "Custom (kept)"
        elif rdef.kind == "custom_yaml":
            if not yaml_path.is_file() or yaml_path.stat().st_size == 0:
                raise RuntimeError(f"Custom YAML ruleset missing or empty: {yaml_path}")
            dl_status = "Custom YAML"
        elif rdef.kind == "list":
            content, err = fetch_text([rdef.url])
            if content is not None:
                entries = [
                    ln.strip()
                    for ln in content.splitlines()
                    if ln.strip() and not ln.strip().startswith("#")
                ]
                yaml_path.write_text(format_yaml_payload(entries, indent="  "), encoding="utf-8", newline="\n")
                dl_status = "Updated"
            elif yaml_path.is_file():
                dl_status = "Fallback (cache)"
                notes.append(f"fetch err: {err}")
            else:
                raise RuntimeError(f"Failed to fetch {rdef.name}: {err}")
        else:
            content, err = fetch_text([rdef.url])
            if content is not None:
                yaml_path.write_text(content if content.endswith("\n") else content + "\n", encoding="utf-8", newline="\n")
                dl_status = "Updated"
            elif yaml_path.is_file():
                dl_status = "Fallback (cache)"
                notes.append(f"fetch err: {err}")
            else:
                raise RuntimeError(f"Failed to fetch {rdef.name}: {err}")

        # Post-processing per custom rules
        if rdef.name == "fakeip-filter" and fakeip_extra:
            existing_items = extract_yaml_payload(yaml_path.read_text(encoding="utf-8-sig"))
            seen: set[str] = set()
            merged: list[str] = []
            for item in existing_items:
                key = item.lower()
                if key not in seen:
                    seen.add(key)
                    merged.append(item)
            added_extra = 0
            for item in fakeip_extra:
                key = item.lower()
                if key not in seen:
                    seen.add(key)
                    merged.append(item)
                    added_extra += 1
            yaml_path.write_text(format_yaml_payload(merged, indent="  "), encoding="utf-8", newline="\n")
            notes.append(f"+fakeip-extra={added_extra}")

        elif rdef.name == "ai":
            upstream_items = extract_yaml_payload(yaml_path.read_text(encoding="utf-8-sig"))
            seen = set()
            merged = []

            def add_many(seq: list[str]) -> int:
                added = 0
                for item in seq:
                    key = item.lower()
                    if key not in seen:
                        seen.add(key)
                        merged.append(item)
                        added += 1
                return added

            add_many(upstream_items)
            preserved = add_many(prev_ai)
            added_extra = add_many(ai_extra)
            added_discord = add_many(discord_rules)
            yaml_path.write_text(format_yaml_payload(merged, indent="    "), encoding="utf-8", newline="\n")
            notes.append(f"preserved={preserved}, +extra={added_extra}, +discord={added_discord}")

        elif rdef.name in PRUNE_REGEX:
            rx = PRUNE_REGEX[rdef.name]
            raw_lines = yaml_path.read_text(encoding="utf-8-sig").splitlines()
            kept_lines: list[str] = []
            pruned = 0
            for ln in raw_lines:
                if PAYLOAD_LINE_RE.match(ln) and rx.search(ln):
                    if rdef.name == "games" and GAMES_KEEP_REGEX.search(ln):
                        kept_lines.append(ln)
                    else:
                        pruned += 1
                        continue
                kept_lines.append(ln)
            if pruned > 0:
                yaml_path.write_text("\n".join(kept_lines) + "\n", encoding="utf-8", newline="\n")
                notes.append(f"pruned={pruned}")

        elif rdef.name in ("proxy", "gfw") and discord_lower:
            raw_lines = yaml_path.read_text(encoding="utf-8-sig").splitlines()
            kept_lines = []
            removed = 0
            for ln in raw_lines:
                m = PAYLOAD_LINE_RE.match(ln)
                if m:
                    val = m.group(1).strip()
                    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                        val = val[1:-1].strip()
                    if val.lower() in discord_lower:
                        removed += 1
                        continue
                kept_lines.append(ln)
            if removed > 0:
                yaml_path.write_text("\n".join(kept_lines) + "\n", encoding="utf-8", newline="\n")
                notes.append(f"-discord={removed}")

        # Compile MRS (classical custom_yaml rulesets are served directly as YAML)
        if rdef.kind == "custom_yaml":
            compile_status = "N/A (yaml)"
        elif args.skip_compile:
            compile_status = "Skipped"
        else:
            try:
                compile_mrs(args.mihomo, rdef.behavior, yaml_path, mrs_path)
                compile_status = "OK"
            except Exception as exc:
                compile_status = f"FAILED: {exc}"
                failed = True

        yaml_kb = yaml_path.stat().st_size / 1024 if yaml_path.is_file() else 0.0
        mrs_kb_str = f"{mrs_path.stat().st_size / 1024:.1f} KB" if (rdef.kind != "custom_yaml" and mrs_path.is_file()) else "-"
        note_str = "; ".join(notes) if notes else "-"
        print(f"[{rdef.name:15s}] {dl_status:16s} | compile={compile_status:10s} | yaml={yaml_kb:7.1f}KB | mrs={mrs_kb_str:>8s} | {note_str}")
        rows.append(
            f"| `{rdef.name}` | `{rdef.behavior}` | {dl_status} | {compile_status} | {yaml_kb:.1f} KB | {mrs_kb_str} | {note_str} |"
        )

    summary_lines = [
        f"## Ruleset & AdBlock Sync ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})",
        "",
        f"- **adblock/adblock-for-dnsmasq.conf**: {ad_status} (`{ad_count}` rules, `{ad_kb:.1f} KB`)",
        "",
        "| Ruleset | Behavior | Sync | Compile | YAML | MRS | Notes |",
        "| :--- | :--- | :--- | :--- | ---: | ---: | :--- |",
        *rows,
        "",
    ]
    summary_md = "\n".join(summary_lines)
    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as fh:
            fh.write(summary_md)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
