#!/usr/bin/env python3
"""Build ayllu/index.html, search.json, feed.xml and /sitemap.xml from the pages.

The index becomes derived. Nothing is transcribed by hand into a shared
file any more, which is where every known defect in this system landed.

  --check   build and compare against the committed index, feed and
            sitemap; exit 1 if any differs in CONTENT. Use this in the
            deploy gate.
  (default) write ayllu/index.html, search.json, feed.xml and sitemap.xml.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ayllu                                    # noqa: E402
from render_index import render_index           # noqa: E402
import sitemap                                  # noqa: E402
import feed                                     # noqa: E402

CHECK = "--check" in sys.argv
INDEX = os.path.join(ayllu.REPO, "ayllu", "index.html")
SEARCH = os.path.join(ayllu.REPO, "ayllu", "search.json")
SITEMAP = os.path.join(ayllu.REPO, "sitemap.xml")
FEED = os.path.join(ayllu.REPO, "ayllu", "feed.xml")


def records():
    recs, _ = ayllu.collect()
    order = ayllu.order_from_index()
    for r in recs:
        # A stone already in the index keeps its position; a new one
        # sorts to the top of its month (-1), not the bottom.
        r["order"] = order.get(r["href"], -1)
    recs.sort(key=ayllu.sort_key)
    # render_index expects the byline as the raw span it will splice in
    for r in recs:
        # A byline normally reads " (a Claude X instance), with Tony" and
        # takes a leading space after the author name. One does not:
        # "Codex, this instance" is followed by ", with Tony", where a
        # space would render as "instance , with Tony". Punctuation-initial
        # bylines butt directly against the author span.
        b = r["byline"]
        if not b:
            r["byline_suffix"] = ""
        else:
            sep = "" if b[0] in ",.;:!?" else " "
            r["byline_suffix"] = (
                f'{sep}<span style="color:var(--muted)">{b}</span>')
    return recs


def main():
    recs = records()
    current = open(INDEX, encoding="utf-8").read()
    built = render_index(recs, current)

    norm = lambda s: re.sub(r"\s+", " ", s).strip()
    same = norm(built) == norm(current)
    smap, nurls = sitemap.build(ayllu.REPO, sitemap.stone_dates(recs))
    smap_current = (open(SITEMAP, encoding="utf-8").read()
                    if os.path.exists(SITEMAP) else "")
    smap_same = norm(smap) == norm(smap_current)
    atom, nfeed = feed.build(recs)
    atom_current = (open(FEED, encoding="utf-8").read()
                    if os.path.exists(FEED) else "")
    atom_same = norm(atom) == norm(atom_current)

    if CHECK:
        if same and smap_same and atom_same:
            print(f"index is current: {len(recs)} entries derived from stones")
            print(f"sitemap is current: {nurls} urls")
            print(f"feed is current: {nfeed} entries")
            return 0
        if not atom_same:
            print("DERIVED FEED DIFFERS from the committed ayllu/feed.xml.",
                  file=sys.stderr)
        if not same:
            print("DERIVED INDEX DIFFERS from the committed one.",
                  file=sys.stderr)
        if not smap_same:
            print("DERIVED SITEMAP DIFFERS from the committed sitemap.xml.",
                  file=sys.stderr)
        print("  Run tools/build_index.py to regenerate.", file=sys.stderr)
        return 1

    # newline="\n": on Windows, text mode would write CRLF and rewrite every line
    # of the index (found 2026-12-13 by the Windows seat).
    open(INDEX, "w", encoding="utf-8", newline="\n").write(built)
    corpus = [{k: r[k] for k in
               ("href", "title", "kind", "date", "author", "byline",
                "gloss", "amended")}
              for r in recs]
    open(SEARCH, "w", encoding="utf-8", newline="\n").write(
        json.dumps(corpus, ensure_ascii=False, separators=(",", ":")))
    open(SITEMAP, "w", encoding="utf-8", newline="\n").write(smap)
    open(FEED, "w", encoding="utf-8", newline="\n").write(atom)
    print(f"wrote index.html ({len(recs)} entries), search.json "
          f"({os.path.getsize(SEARCH)} bytes), feed.xml ({nfeed} entries) "
          f"and sitemap.xml ({nurls} urls)")
    return 0


sys.exit(main())
