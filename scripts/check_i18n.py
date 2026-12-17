#!/usr/bin/env python3
"""Check the Russian table (web/js/i18n-ru.js) and the language script (web/js/i18n.js).

    python3 scripts/check_i18n.py            # exit 0 when clean, 1 on any error
    python3 scripts/check_i18n.py --strict   # warnings count as errors too
    python3 scripts/check_i18n.py --quiet    # summary only

Checks:
  1. Both files parse: `node --check` when node is installed, and the table itself as strict JSON.
  2. No key appears twice in the table (a later duplicate silently wins in the browser).
  3. No empty translation.
  4. Placeholders match: {0} {name} {{var}} %s %d %(name)s. A translation may not add one the English lacks.
     It may drop a positional {0} (Russian folds "{0} songs" into "Песен: {0}" or a plural word), which is a warning;
     dropping a named {name}, a {{var}} or a %s is an error, since the code fills those in.
  5. Names and execution data stay as written: RITA STUDIO, MCP, CLI, PNG, API (and a few more), model ids
     (fal/…, kling-…, seedance-…), URLs, /paths, @mentions and HTML tags must come through unchanged.
     A key that is only a model id, URL or path must not be in the table at all.
  6. i18n.js keeps what pages rely on: ohT, ohSetLang, ohPlural, ?lang=, data-no-i18n and the skipped tags
     (SCRIPT, STYLE, TEXTAREA, CODE, PRE), so prompts and code are never translated.
  7. Coverage: every English string the history tools show, and every Fashion / Casting / Campaign app, has a
     Russian entry.
Standard library only."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "web" / "js"
I18N = JS / "i18n.js"
TABLE = JS / "i18n-ru.js"
HISTORY_TOOLS = JS / "history-tools.js"
APPS_DATA = JS / "apps-data.js"

PROTECTED = ["RITA STUDIO", "RITA", "MCP", "CLI", "PNG", "API", "JSON", "HTML", "CSS", "URL", "GPU", "CTA", "MP4",
             "MP3", "SDK", "ID", "4K", "1080p", "720p", "480p"]
STRICT_PROTECTED = {"RITA STUDIO", "MCP", "CLI", "PNG", "API"}           # the ones the brief names: missing = error
APP_CATEGORIES = {"Fashion", "Casting", "Campaign"}

RE_POSITIONAL = re.compile(r"(?<!\{)\{(\d+)\}(?!\})")
RE_NAMED = re.compile(r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})")
RE_DOUBLE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\}\}")
RE_PRINTF = re.compile(r"%(?:\([A-Za-z_][A-Za-z0-9_]*\))?[sdif]")
RE_MODEL_ID = re.compile(r"\b(?:fal|replicate|wavespeed|atlascloud|higgsfield|machgen|local|openai|google|kling|minimax|"
                         r"bytedance|runway|luma|pika|seedance|wan|veo|flux|hailuo)(?:/[a-z0-9][a-z0-9._-]*|-[0-9][a-z0-9._-]*)",
                         re.I)
RE_URL = re.compile(r"https?://[^\s\"'<>)]+")
RE_PATH = re.compile(r"(?<![\w.])/(?:studio|media|js|assets|logs|community|api|docs|layers)(?:/[\w.\-{}]*)*")
RE_MENTION = re.compile(r"(?<![\w@])@[a-z][\w-]*")
GENERIC_MENTIONS = {"@mention"}          # the feature's name, not a handle: it may be translated
RE_TAG = re.compile(r"</?([a-zA-Z][a-zA-Z0-9]*)\b")
RE_ATTR = re.compile(r"\b(href|src|target|rel|download|class|id|data-[\w-]+)=")


class Report:
    def __init__(self, quiet: bool):
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.quiet = quiet

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def short(s: str, n: int = 70) -> str:
    s = s.replace("\n", "\\n")
    return s if len(s) <= n else s[: n - 1] + "…"


# 1 ── parsing ─────────────────────────────────────────────────────────────────────────────────
def node_check(paths: list[Path], rep: Report) -> str:
    node = shutil.which("node")
    if not node:
        rep.warn("node is not installed: JS syntax was only checked for the table's JSON body")
        return "skipped (no node)"
    for p in paths:
        if not p.is_file():
            continue
        r = subprocess.run([node, "--check", str(p)], capture_output=True, text=True)
        if r.returncode != 0:
            rep.error(f"{p.relative_to(ROOT)}: JS syntax error: {short(r.stderr.strip(), 300)}")
    return "node --check"


def load_table(rep: Report) -> list[tuple[str, str]]:
    text = TABLE.read_text(encoding="utf-8")
    head = "(window.OH_I18N = window.OH_I18N || {}).ru = {"
    if head not in text:
        rep.error(f"{TABLE.name}: missing the line `{head}`")
        return []
    body = text[text.index(head) + len(head) - 1:].rstrip()
    if not body.endswith("};"):
        rep.error(f"{TABLE.name}: the table must end with `}};`")
        return []
    pairs: list[tuple[str, str]] = []
    try:
        json.loads(body[:-1], object_pairs_hook=lambda kv: pairs.extend(kv) or {})
    except json.JSONDecodeError as e:
        rep.error(f"{TABLE.name}: not valid JSON at line {text[:text.index(head)].count(chr(10)) + e.lineno}: {e.msg}")
        return []
    return pairs


# 2/3 ── duplicates and empties ────────────────────────────────────────────────────────────────
def check_entries(pairs: list[tuple[str, str]], rep: Report) -> dict[str, str]:
    seen: dict[str, str] = {}
    for k, v in pairs:
        if k in seen:
            rep.error(f"duplicate key: {short(k)!r}")
        if not isinstance(v, str):
            rep.error(f"value is not a string: {short(k)!r}")
            continue
        if not k.strip():
            rep.error("empty key")
        if not v.strip():
            rep.error(f"empty translation: {short(k)!r}")
        seen[k] = v
    return seen


# 4 ── placeholders ────────────────────────────────────────────────────────────────────────────
def placeholders(s: str) -> dict[str, list[str]]:
    no_double = RE_DOUBLE.sub("", s)
    return {
        "positional": sorted(set(RE_POSITIONAL.findall(no_double))),
        "named": sorted(set(RE_NAMED.findall(no_double))),
        "double": sorted(set(RE_DOUBLE.findall(s))),
        "printf": sorted(RE_PRINTF.findall(s)),
    }


def check_placeholders(table: dict[str, str], rep: Report) -> int:
    checked = 0
    for en, ru in table.items():
        pe, pr = placeholders(en), placeholders(ru)
        if not any(pe.values()) and not any(pr.values()):
            continue
        checked += sum(len(x) for x in pe.values())
        for kind in ("positional", "named", "double"):
            extra = set(pr[kind]) - set(pe[kind])
            if extra:
                rep.error(f"translation adds {kind} placeholder(s) {sorted(extra)}: {short(en)!r} -> {short(ru)!r}")
            missing = set(pe[kind]) - set(pr[kind])
            if missing and kind == "positional":
                rep.warn(f"translation drops {{{','.join(sorted(missing))}}}: {short(en)!r} -> {short(ru)!r}")
            elif missing:
                rep.error(f"translation drops {kind} placeholder(s) {sorted(missing)}: {short(en)!r} -> {short(ru)!r}")
        if sorted(pe["printf"]) != sorted(pr["printf"]):
            rep.error(f"%-format mismatch {pe['printf']} vs {pr['printf']}: {short(en)!r} -> {short(ru)!r}")
    return checked


# 5 ── names and execution data ────────────────────────────────────────────────────────────────
def words(token: str) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(token) + r"(?![A-Za-z0-9])")


PROTECTED_RE = [(t, words(t)) for t in PROTECTED]


def check_protected(table: dict[str, str], rep: Report) -> int:
    hits = 0
    for en, ru in table.items():
        en_bare = RE_URL.sub("", en)
        for token, rx in PROTECTED_RE:
            if token == "RITA" and "RITA STUDIO" in en_bare:
                continue
            n_en = len(rx.findall(en_bare))
            if not n_en:
                continue
            hits += 1
            if not rx.search(ru):
                msg = f"{token!r} is not kept: {short(en)!r} -> {short(ru)!r}"
                (rep.error if token in STRICT_PROTECTED else rep.warn)(msg)
        for label, rx in (("model id", RE_MODEL_ID), ("URL", RE_URL), ("path", RE_PATH), ("@mention", RE_MENTION)):
            for m in set(rx.findall(en)):
                if label == "@mention" and m in GENERIC_MENTIONS:
                    continue
                hits += 1
                if m not in ru:
                    rep.error(f"{label} {m!r} changed in translation: {short(en)!r} -> {short(ru)!r}")
        if "<" in en and ">" in en:
            te, tr = RE_TAG.findall(en), RE_TAG.findall(ru)
            if te != tr:
                rep.error(f"HTML tags differ {te} vs {tr}: {short(en)!r}")
            ae, ar = sorted(RE_ATTR.findall(en)), sorted(RE_ATTR.findall(ru))
            if ae != ar:
                rep.error(f"HTML attributes differ {ae} vs {ar}: {short(en)!r}")
        core = en.strip()
        if (RE_MODEL_ID.fullmatch(core) or RE_URL.fullmatch(core) or RE_PATH.fullmatch(core)) and ru.strip() != core:
            rep.error(f"execution data is translated (model id / URL / path as a key): {short(en)!r} -> {short(ru)!r}")
    return hits


# 6 ── the language script ─────────────────────────────────────────────────────────────────────
def check_runtime(rep: Report) -> None:
    src = I18N.read_text(encoding="utf-8")
    needs = {
        "window.ohT": "ohT (translate one string)",
        "window.ohSetLang": "ohSetLang (EN / RU switch)",
        "window.ohPlural": "ohPlural (Intl.PluralRules plurals)",
        "Intl.PluralRules": "Intl.PluralRules",
        "lang=": "?lang= in the address",
        "data-no-i18n": "data-no-i18n opt-out",
    }
    for needle, what in needs.items():
        if needle not in src:
            rep.error(f"i18n.js lost {what}")
    m = re.search(r"var SKIP = /\^\(([^)]*)\)\$/", src)
    skipped = set(m.group(1).split("|")) if m else set()
    for tag in ("SCRIPT", "STYLE", "TEXTAREA", "CODE", "PRE"):
        if tag not in skipped:
            rep.error(f"i18n.js no longer skips <{tag.lower()}>: prompts or code could be translated")


# 7 ── coverage ────────────────────────────────────────────────────────────────────────────────
def js_strings(src: str) -> list[str]:
    """English UI strings in history-tools.js: label:/sub: entries and the text passed to el(), toast(),
    iconBtn(), add(), title= and aria-label."""
    found: list[str] = []
    pats = [
        r'\blabel:\s*"([^"\\]+)"',
        r'\bsub:\s*"([^"\\]+)"',
        r'\btoast\(\s*"([^"\\]+)"',
        r'\bel\(\s*"[a-z0-9]+"\s*,\s*(?:"[^"]*"|null)\s*,\s*"([^"\\]+)"\s*\)',
        r'\biconBtn\(\s*"[a-z]+"\s*,\s*"([^"\\]+)"\s*\)',
        r'\badd\(\s*"[a-z]+"\s*,\s*"([^"\\]+)"\s*\)',
        r'\.title\s*=\s*"([^"\\]+)"',
        r'"aria-label",\s*"([^"\\]+)"',
        r'textContent\s*=\s*[^;]*?"([A-Z][^"\\]*[a-z][^"\\]*)"',
        r'sideLabel\([^,]+,\s*"([^"\\]+)"\)',
        r'\[\s*[ab]\s*,\s*"([^"\\]+)"\s*\]',
    ]
    for p in pats:
        found.extend(re.findall(p, src))
    out = []
    for s in found:
        s = re.sub(r"\s+", " ", s).strip()
        if re.search(r"[A-Za-z]{2}", s) and s not in out:
            out.append(s)
    return out


def translatable(table: dict[str, str], text: str) -> bool:
    """The same lookup i18n.js does: exact, or a {0} pattern."""
    core = re.sub(r"\s+", " ", text).strip()
    if core in table:
        return True
    for k in table:
        if re.search(r"\{\d+\}", k):
            rx = "^" + "(.+?)".join(re.escape(p) for p in re.split(r"\{\d+\}", re.sub(r"\s+", " ", k).strip())) + "$"
            if re.match(rx, core, re.S):
                return True
    return False


def check_coverage(table: dict[str, str], rep: Report) -> int:
    total = 0
    if HISTORY_TOOLS.is_file():
        for s in js_strings(HISTORY_TOOLS.read_text(encoding="utf-8")):
            if s in {"A", "B", "—", "·"}:
                continue
            total += 1
            # "Sent to " + label and "Est. " + price are joined at run time: "Sent to {0}" / "Est. {0}" cover them
            if not (translatable(table, s) or translatable(table, s + " X")):
                rep.error(f"history-tools.js: no Russian for {s!r}")
    if APPS_DATA.is_file():
        src = APPS_DATA.read_text(encoding="utf-8")
        for m in re.finditer(r'category:\s*"([^"]+)",\s*name:\s*"([^"]+)",\s*\n\s*blurb:\s*"([^"]+)"', src):
            cat, name, blurb = m.groups()
            if cat not in APP_CATEGORIES:
                continue
            for s in (cat, name, blurb):
                total += 1
                if not translatable(table, s):
                    rep.error(f"apps-data.js ({cat}): no Russian for {short(s)!r}")
    return total


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    ap.add_argument("--quiet", action="store_true", help="print the summary only")
    args = ap.parse_args()
    rep = Report(args.quiet)

    syntax = node_check([I18N, TABLE, HISTORY_TOOLS], rep)
    pairs = load_table(rep)
    table = check_entries(pairs, rep)
    n_ph = check_placeholders(table, rep)
    n_prot = check_protected(table, rep)
    check_runtime(rep)
    n_cov = check_coverage(table, rep)

    if not args.quiet:
        for w in rep.warnings:
            print(f"  warning: {w}")
        for e in rep.errors:
            print(f"  ERROR:   {e}")
    errors = len(rep.errors) + (len(rep.warnings) if args.strict else 0)
    print("i18n check")
    print(f"  table         web/js/i18n-ru.js: {len(pairs)} entries, {len(table)} unique")
    print(f"  syntax        {syntax}, table JSON {'ok' if pairs else 'FAILED'}")
    print(f"  placeholders  {n_ph} checked")
    print(f"  protected     {n_prot} names / model ids / URLs / tags checked")
    print(f"  coverage      {n_cov} new UI strings checked")
    print(f"  result        {len(rep.errors)} error(s), {len(rep.warnings)} warning(s)"
          + (" (strict)" if args.strict else ""))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
