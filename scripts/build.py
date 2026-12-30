#!/usr/bin/env python3
"""Build self-contained GitHub Pages HTML reports and index.html from single-source templates."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
DATA_DIR = ROOT / "data"


def safe_json_for_script(obj: object) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/").replace("<!--", "<\\!--")


def count_bends(facts: dict) -> int:
    total = 0
    for bar in facts.get("bars", []):
        for ev in bar.get("events", []):
            for note in ev.get("notes", []):
                if "bend" in (note.get("articulations") or []):
                    total += 1
    return total


def render_card(entry: dict, facts: dict, is_fixture: bool) -> str:
    meta = facts.get("metadata", {})
    tuning = (facts.get("instrument", {}).get("tuning") or {}).get("name", "Standard")
    total_bars = meta.get("total_bars", len(facts.get("bars", [])))
    bpm = round(meta.get("tempo_bpm", 0))
    ts = meta.get("time_signature_initial", "4/4")
    bends = count_bends(facts)

    slug = entry["slug"]
    card_title = html.escape(entry["card_title"])
    section_label = html.escape(entry.get("section_label") or meta.get("artist") or "")
    key_display = html.escape(entry.get("key_display") or "")
    meta_parts = [p for p in [section_label, f"Bars 1–{total_bars}", ts, f"{bpm} BPM", key_display] if p]
    meta_line = " &bull; ".join(meta_parts)

    badges = []
    if bends > 0:
        badges.append(f'<span class="badge amber">&#10548; {bends} Bend Notes</span>')
    badges.append(f'<span class="badge">{html.escape(tuning)}</span>')
    badges.append('<span class="badge cyan">TAB 精準指引框 &middot; Phrase/Bar Playback</span>')

    cls = "card fixture-card" if is_fixture else "card"
    return (
        f'<a class="{cls}" href="./{html.escape(slug)}.html">\n'
        f'  <div class="title">{card_title}</div>\n'
        f'  <div class="meta">{meta_line}</div>\n'
        f'  <div class="badge-row">{"".join(badges)}</div>\n'
        f"</a>"
    )


def build_all(check_only: bool = False) -> int:
    catalog = json.loads((DATA_DIR / "catalog.json").read_text(encoding="utf-8"))
    report_tpl = (SRC_DIR / "report-template.html").read_text(encoding="utf-8")
    index_tpl = (SRC_DIR / "index-template.html").read_text(encoding="utf-8")

    outputs: dict[Path, str] = {}
    song_cards: list[str] = []
    fixture_cards: list[str] = []

    for entry in catalog["reports"]:
        slug = entry["slug"]
        song_dir = DATA_DIR / slug
        facts = json.loads((song_dir / "facts.json").read_text(encoding="utf-8"))
        analysis = json.loads((song_dir / "analysis.json").read_text(encoding="utf-8"))

        rendered = (
            report_tpl.replace("{{PAGE_TITLE}}", html.escape(entry["page_title"]))
            .replace("{{FACTS_JSON}}", safe_json_for_script(facts))
            .replace("{{ANALYSIS_JSON}}", safe_json_for_script(analysis))
        )
        outputs[ROOT / f"{slug}.html"] = rendered

        if entry.get("category") == "fixture":
            fixture_cards.append(render_card(entry, facts, is_fixture=True))
        else:
            song_cards.append(render_card(entry, facts, is_fixture=False))

    fixture_section = ""
    if fixture_cards:
        fixture_section = (
            '<details class="dev-fixtures">\n'
            '  <summary>開發測試範例 / Odd-Meter 驗證範本</summary>\n'
            '  <div class="fixture-list">\n'
            + "\n".join("    " + c.replace("\n", "\n    ") for c in fixture_cards)
            + "\n  </div>\n"
            "</details>"
        )

    index_html = (
        index_tpl.replace("{{SITE_TITLE}}", html.escape(catalog["site_title"]))
        .replace("{{SITE_SUBTITLE}}", html.escape(catalog["site_subtitle"]))
        .replace("{{SONG_CARDS}}", "\n".join(song_cards))
        .replace("{{FIXTURE_SECTION}}", fixture_section)
    )
    outputs[ROOT / "index.html"] = index_html

    stale: list[str] = []
    for path, content in outputs.items():
        if check_only:
            current = path.read_text(encoding="utf-8") if path.exists() else ""
            if current != content:
                stale.append(path.name)
        else:
            path.write_text(content, encoding="utf-8")
            print(f"Built {path.name} ({len(content):,} bytes)")

    if check_only:
        if stale:
            print(f"ERROR: Out-of-date generated HTML files: {', '.join(stale)}. Run `python3 scripts/build.py`.", file=sys.stderr)
            return 1
        print(f"OK: All {len(outputs)} generated HTML files match src/ and data/.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build self-contained guitar-reports HTML files.")
    parser.add_argument("--check", action="store_true", help="Verify generated HTML files are up to date without writing.")
    args = parser.parse_args()
    return build_all(check_only=args.check)


if __name__ == "__main__":
    raise SystemExit(main())
