#!/usr/bin/env python3
"""Automated QC verification suite for guitar-reports (build freshness, HTML standards, JSON contracts, SVG geometry, and Node JS runtime smoke)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

NODE_SMOKE_HARNESS = r"""
const fs = require("fs");
const vm = require("vm");

const htmlPath = process.argv[2];
const html = fs.readFileSync(htmlPath, "utf8");
const factsMatch = html.match(/<script type="application\/json" id="facts-data">([\s\S]*?)<\/script>/);
const analysisMatch = html.match(/<script type="application\/json" id="analysis-data">([\s\S]*?)<\/script>/);
const scriptMatch = html.match(/<script>\n([\s\S]*?)\n<\/script>/);
if (!factsMatch || !analysisMatch || !scriptMatch) {
  throw new Error("Missing embedded JSON or inline script in " + htmlPath);
}

class FakeClassList {
  constructor(initial = "") {
    this.set = new Set(initial.split(/\s+/).filter(Boolean));
  }
  add(...c) { c.forEach(x => this.set.add(x)); }
  remove(...c) { c.forEach(x => this.set.delete(x)); }
  toggle(x, force) {
    if (force === undefined) {
      if (this.set.has(x)) { this.set.delete(x); return false; }
      this.set.add(x); return true;
    }
    if (force) this.set.add(x); else this.set.delete(x);
    return Boolean(force);
  }
  contains(x) { return this.set.has(x); }
}

class FakeEl {
  constructor(tag, id = "", attrs = {}) {
    this.tagName = tag.toUpperCase();
    this.id = id;
    this.attrs = Object.assign({}, attrs);
    this.style = {};
    this.classList = new FakeClassList(attrs.class || "");
    this.textContent = "";
    this._innerHTML = "";
    this.listeners = {};
    this.disabled = false;
    this.options = [];
    this.selectedIndex = 0;
    this.scrollLeft = 0;
    this.scrollTop = 0;
    this.scrollWidth = 600;
    this.clientWidth = 360;
    this.offsetWidth = 360;
  }
  get innerHTML() { return this._innerHTML; }
  set innerHTML(v) {
    this._innerHTML = String(v);
    if (this.tagName === "SELECT") {
      this.options = [];
      const re = /<option value="([^"]+)">/g;
      let m;
      while ((m = re.exec(this._innerHTML)) !== null) {
        this.options.push({ value: m[1] });
      }
    }
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] !== undefined ? this.attrs[k] : null; }
  addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); }
  click() {
    if (this.disabled) return;
    (this.listeners.click || []).forEach(fn => fn({ currentTarget: this, target: this, preventDefault() {}, stopPropagation() {} }));
  }
  getBoundingClientRect() { return { left: 0, right: 360, top: 0, bottom: 44, width: 360, height: 44 }; }
  closest() { return null; }
}

const byId = new Map();
const idRe = /<([a-z0-9]+)\b[^>]*\bid="([^"]+)"[^>]*>/gi;
let m;
while ((m = idRe.exec(html)) !== null) {
  const tag = m[1];
  const id = m[2];
  const el = new FakeEl(tag, id);
  const dataTab = m[0].match(/data-tab="([^"]+)"/);
  if (dataTab) el.setAttribute("data-tab", dataTab[1]);
  const ariaLbl = m[0].match(/aria-labelledby="([^"]+)"/);
  if (ariaLbl) el.setAttribute("aria-labelledby", ariaLbl[1]);
  byId.set(id, el);
}
byId.get("facts-data").textContent = factsMatch[1];
byId.get("analysis-data").textContent = analysisMatch[1];

const overlayBtns = ["intervals", "notes", "frets"].map(v => new FakeEl("button", "", { "data-overlay": v }));
const tabBtns = ["phrases", "big-picture", "composers-mind", "mechanics", "drills"].map(t => byId.get("tab-" + t));

const docListeners = {};
const document = {
  getElementById(id) { return byId.get(id) || null; },
  querySelector(sel) { return null; },
  querySelectorAll(sel) {
    if (sel === "[data-overlay]") return overlayBtns;
    if (sel === ".tab-btn") return tabBtns.filter(Boolean);
    return [];
  },
  addEventListener(type, fn) { (docListeners[type] = docListeners[type] || []).push(fn); }
};

const windowObj = {
  document,
  addEventListener() {},
  AudioContext: undefined,
  webkitAudioContext: undefined
};

const sandbox = {
  window: windowObj,
  document,
  console,
  setTimeout,
  clearTimeout,
  parseInt,
  Number,
  Math,
  JSON,
  Array,
  Object,
  String,
  Boolean,
  RegExp,
  isFinite
};

vm.runInNewContext(scriptMatch[1], sandbox, { filename: htmlPath });

const facts = JSON.parse(factsMatch[1]);
const totalBars = facts.metadata.total_bars;

// 1. Verify initial state
const filterBtn = byId.get("btn-analysis-filter");
if (filterBtn.textContent !== "篩選:此Bar") {
  throw new Error("Expected initial filter button label '篩選:此Bar', got: " + filterBtn.textContent);
}
const minitabWrap = byId.get("minitab-wrap");
const nextBarBtn = byId.get("btn-next-bar");
const prevBarBtn = byId.get("btn-prev-bar");

// 2. Step through every single bar and verify scrollLeft resets to 0 on bar change
for (let b = 2; b <= totalBars; b++) {
  minitabWrap.scrollLeft = 240;
  nextBarBtn.click();
  if (minitabWrap.scrollLeft !== 0) {
    throw new Error(`Mini-TAB scrollLeft did not reset on Bar ${b}: got ${minitabWrap.scrollLeft}`);
  }
}
if (!nextBarBtn.disabled) {
  throw new Error("Expected btn-next-bar disabled at last bar");
}

// 3. Return to Bar 1 and test phrase-skipping slide navigation + filter toggle + all tabs
for (let b = totalBars - 1; b >= 1; b--) {
  prevBarBtn.click();
}
const nextSlideBtn = byId.get("btn-next-slide");
const prevSlideBtn = byId.get("btn-prev-slide");
const firstBarScrub = byId.get("bar-scrubber").getAttribute("aria-valuenow");
if (firstBarScrub !== "1") {
  throw new Error("Expected bar-scrubber aria-valuenow='1', got: " + firstBarScrub);
}

// On Phrases tab at Bar 1 (Phrase 1 = Bars 1..4), stepping past the last slide should jump directly to Bar 5 (Phrase 2), NOT Bar 2!
let safety = 0;
while (byId.get("bar-scrubber").getAttribute("aria-valuenow") === "1" && safety < 10) {
  nextSlideBtn.click();
  safety++;
}
const jumpedBar = byId.get("bar-scrubber").getAttribute("aria-valuenow");
if (jumpedBar !== "5") {
  throw new Error("Expected stepSlide past Phrase 1 (Bars 1-4) to jump to Bar 5, got Bar " + jumpedBar);
}

// Test switching through all tabs and toggling filter
for (const btn of tabBtns) {
  btn.click();
  if (byId.get("report-deck").getAttribute("aria-labelledby") !== btn.id) {
    throw new Error("report-deck aria-labelledby did not match " + btn.id);
  }
}
filterBtn.click();
if (filterBtn.textContent !== "篩選:全曲") {
  throw new Error("Expected filter button label '篩選:全曲' after toggle, got: " + filterBtn.textContent);
}
if (byId.get("report-deck").innerHTML.includes('pitch="?"')) {
  throw new Error("Found unresolved pitch='?' in rendered deck");
}

console.log(`  [Node Smoke PASS] ${htmlPath}: ${totalBars} bars, 5 tabs, scrollLeft reset, phrase-jump (${jumpedBar}), filter toggle verified.`);
"""


def check_html_standards(path: Path, is_report: bool) -> list[str]:
    errs: list[str] = []
    text = path.read_text(encoding="utf-8")
    if "viewport-fit=cover" not in text:
        errs.append(f"{path.name}: missing viewport-fit=cover")
    if "safe-area-inset" not in text:
        errs.append(f"{path.name}: missing env(safe-area-inset-*)")
    if re.search(r"<(?:script|link)\b[^>]+(?:src|href)=[\"']https?://", text, re.I):
        errs.append(f"{path.name}: external CDN <script>/<link> detected")
    if re.search(r"\bv6\b", text):
        errs.append(f"{path.name}: stale dev version string 'v6' found")
    if is_report:
        if 'href="./index.html"' not in text:
            errs.append(f"{path.name}: missing back-to-index navigation link")
        if 'role="tabpanel"' not in text:
            errs.append(f"{path.name}: missing role=tabpanel accessibility attribute")
    return errs


def check_data_and_svg_geometry(slug: str, html_path: Path, index_html: str) -> list[str]:
    errs: list[str] = []
    text = html_path.read_text(encoding="utf-8")
    facts_m = re.search(r'<script type="application/json" id="facts-data">(.*?)</script>', text, re.S)
    analysis_m = re.search(r'<script type="application/json" id="analysis-data">(.*?)</script>', text, re.S)
    if not facts_m or not analysis_m:
        return [f"{html_path.name}: missing embedded JSON blocks"]

    facts = json.loads(facts_m.group(1))
    analysis = json.loads(analysis_m.group(1))
    bars_by_num = {b["bar"]: b for b in facts["bars"]}

    # 1. Verify bend count matches index.html badge
    bends = sum(
        1
        for b in facts["bars"]
        for ev in b.get("events", [])
        for n in ev.get("notes", [])
        if "bend" in (n.get("articulations") or [])
    )
    if bends > 0 and f"{bends} Bend Notes" not in index_html:
        errs.append(f"{slug}: bend count {bends} not reflected in index.html")

    # 2. Verify all tab_spotlights boxes are in bounds and match at least 1 event/note
    def walk_spotlights(obj: object, path: str = "analysis") -> None:
        if isinstance(obj, dict):
            if isinstance(obj.get("tab_spotlights"), list):
                for idx, sp in enumerate(obj["tab_spotlights"]):
                    b = bars_by_num.get(sp.get("bar"))
                    if not b:
                        errs.append(f"{slug}: {path}.tab_spotlights[{idx}] invalid bar {sp.get('bar')}")
                        continue
                    evs = b.get("events", [])
                    for bi, bx in enumerate(sp.get("boxes", [])):
                        es, ee = bx.get("ev_start"), bx.get("ev_end")
                        if es is None or ee is None or es < 0 or ee >= len(evs) or es > ee:
                            errs.append(f"{slug}: {path}.tab_spotlights[{idx}].boxes[{bi}] out of bounds ({es}..{ee} / {len(evs)})")
                            continue
                        if not bx.get("is_rest"):
                            matched = 0
                            for ei in range(es, ee + 1):
                                ev = evs[ei]
                                if ev.get("is_rest"):
                                    continue
                                for n in ev.get("notes", []):
                                    if bx.get("strings") and n.get("string") not in bx["strings"]:
                                        continue
                                    if bx.get("fret") is not None and n.get("fret") != bx["fret"]:
                                        continue
                                    matched += 1
                            if matched == 0:
                                errs.append(f"{slug}: {path}.tab_spotlights[{idx}].boxes[{bi}] matches 0 notes")
            for k, v in obj.items():
                walk_spotlights(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk_spotlights(v, f"{path}[{i}]")

    walk_spotlights(analysis)

    # 3. Verify shape_families positions exist in their bar ranges
    for sf in (analysis.get("guitar_mechanics") or {}).get("shape_families", []):
        b0, b1 = sf["bars"]
        for pos in sf.get("positions", []):
            found = any(
                n.get("string") == pos["string"] and n.get("fret") == pos["fret"]
                for bn in range(b0, b1 + 1)
                for ev in (bars_by_num.get(bn) or {}).get("events", [])
                for n in ev.get("notes", [])
            )
            if not found:
                errs.append(f"{slug}: shape_family '{sf['name']}' pos {pos} missing in bars {b0}..{b1}")

    # 4. Verify Mini-TAB SVG vertical clearance inside renderMiniTab()
    mt_m = re.search(r"function renderMiniTab\(\)\s*\{(.*?)function renderSubdivisionStrip\(\)", text, re.S)
    mt_src = mt_m.group(1) if mt_m else ""
    bp_m = re.search(r"var bottomPad = (\d+(?:\.\d+)?);", mt_src)
    sg_m = re.search(r"var strGap = (\d+(?:\.\d+)?);", mt_src)
    tp_m = re.search(r"var topPad = (\d+(?:\.\d+)?);", mt_src)
    badge_m = re.search(r'y="\'\s*\+\s*\(height - (\d+(?:\.\d+)?)\)\.toFixed\(1\)\s*\+\s*\'" fill="\' \+ \(colHasBend', mt_src)
    off_m = re.search(r'y="\'\s*\+\s*\(height - (\d+(?:\.\d+)?)\)\.toFixed\(1\)\s*\+\s*\'" fill="#8b949e" font-size="(\d+(?:\.\d+)?)"', mt_src)
    if not (bp_m and sg_m and tp_m and badge_m and off_m):
        errs.append(f"{slug}: could not parse Mini-TAB SVG vertical layout constants")
    else:
        top_pad = float(tp_m.group(1))
        str_gap = float(sg_m.group(1))
        bottom_pad = float(bp_m.group(1))
        badge_delta = float(badge_m.group(1))
        off_delta = float(off_m.group(1))
        off_fs = float(off_m.group(2))
        string_count = facts.get("instrument", {}).get("string_count", 6)
        height = top_pad + (string_count - 1) * str_gap + bottom_pad
        last_str_box_bottom = top_pad + (string_count - 1) * str_gap + 5.4
        badge_top = (height - badge_delta) - 7.4 * 0.9
        badge_bottom = (height - badge_delta) + 7.4 * 0.2
        off_top = (height - off_delta) - off_fs * 0.9
        if badge_top <= last_str_box_bottom + 1.0:
            errs.append(
                f"{slug}: Mini-TAB String-{string_count} box bottom ({last_str_box_bottom:.1f}) overlaps/crowds badge top ({badge_top:.1f})"
            )
        if off_top <= badge_bottom + 0.5:
            errs.append(
                f"{slug}: Mini-TAB badge bottom ({badge_bottom:.1f}) overlaps/crowds beat offset top ({off_top:.1f})"
            )

    return errs


def check_node_syntax_and_smoke(html_path: Path) -> list[str]:
    errs: list[str] = []
    text = html_path.read_text(encoding="utf-8")
    m = re.search(r"<script>\n(.*?)\n</script>", text, re.S)
    if not m:
        return [f"{html_path.name}: inline <script> block not found"]
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
        tf.write(m.group(1))
        js_path = tf.name
    syn = subprocess.run(["node", "--check", js_path], capture_output=True, text=True)
    if syn.returncode != 0:
        errs.append(f"{html_path.name}: node --check failed: {syn.stderr.strip()}")
        return errs

    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as hf:
        hf.write(NODE_SMOKE_HARNESS)
        harness_path = hf.name
    smoke = subprocess.run(["node", harness_path, str(html_path)], capture_output=True, text=True)
    if smoke.returncode != 0:
        errs.append(f"{html_path.name}: Node smoke test failed: {(smoke.stderr or smoke.stdout).strip()}")
    else:
        print(smoke.stdout.strip())
    return errs


def main() -> int:
    errors: list[str] = []

    # 1. Build freshness check
    build_chk = subprocess.run([sys.executable, str(ROOT / "scripts" / "build.py"), "--check"], capture_output=True, text=True)
    if build_chk.returncode != 0:
        errors.append(build_chk.stderr.strip() or build_chk.stdout.strip())
    else:
        print(build_chk.stdout.strip())

    catalog = json.loads((DATA_DIR / "catalog.json").read_text(encoding="utf-8"))
    index_path = ROOT / "index.html"
    index_html = index_path.read_text(encoding="utf-8")
    errors.extend(check_html_standards(index_path, is_report=False))

    for entry in catalog["reports"]:
        slug = entry["slug"]
        html_path = ROOT / f"{slug}.html"
        errors.extend(check_html_standards(html_path, is_report=True))
        errors.extend(check_data_and_svg_geometry(slug, html_path, index_html))
        errors.extend(check_node_syntax_and_smoke(html_path))

    if errors:
        print("\nVERIFICATION FAILED:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print("\nALL VERIFICATION CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
