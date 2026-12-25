"""Give a reviewer a sheet, and record what came back.

    python scripts/review_sheet.py export KE              # facts, for a lawyer / clinician / expert -> review_KE_facts.csv
    python scripts/review_sheet.py export KE --lang sw    # the translation, for a native speaker    -> review_KE_sw.csv
    python scripts/review_sheet.py import review_KE_facts.csv

The sheet opens in Excel or Google Sheets. The reviewer writes yes or no under `correct`, a correction if needed, and her or
his name, role and date. Import records only rows that say yes and carry a name, a role and a date, and only when the text is
still the one that was read. Rows that say no are printed: correct the pack, then send a new sheet."""
from __future__ import annotations

import csv
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml  # noqa: E402

from app import reviews  # noqa: E402
from app.packs import load_pack, packs_dir  # noqa: E402

COLUMNS = ["country", "entry", "kind", "lang", "text_id", "title", "text", "title_in_language", "text_in_language", "source", "source_url",
           "correct", "correction", "reviewer_name", "reviewer_role", "review_date", "name_may_be_shown"]


def rows(country: str, lang: str | None = None) -> list[dict]:
    out = []
    for e in load_pack(country)["entries"]:
        loc = (e.get("local") or {}).get(lang or "") or next(iter((e.get("local") or {}).values()), None) or {}
        if lang and lang not in (e.get("local") or {}):
            continue
        out.append({"country": country, "entry": e["id"], "kind": "language" if lang else "facts", "lang": lang or "",
                    "text_id": reviews.entry_hash(e, lang), "title": e["title"], "text": " ".join(e["text"].split()),
                    "title_in_language": loc.get("title", ""), "text_in_language": " ".join(loc.get("text", "").split()),
                    "source": e["source"], "source_url": e.get("source_url") or ""})
    return out


def accept(filled: list[dict], today: dt.date | None = None) -> tuple[list[dict], list[str]]:
    """(sign-offs to record, reasons for every other row that was filled in)"""
    today = today or dt.date.today()
    good, notes = [], []
    for r in filled:
        answer, where = (r.get("correct") or "").strip().lower(), f"{r.get('country')} {r.get('entry')}"
        if not answer:
            continue
        if answer not in ("yes", "y", "ok"):
            notes.append(f"{where}: NOT correct. {(r.get('correction') or 'no correction given').strip()}")
            continue
        name, role, on = ((r.get(k) or "").strip() for k in ("reviewer_name", "reviewer_role", "review_date"))
        if (r.get("name_may_be_shown") or "").strip().lower() not in ("yes", "y"):
            notes.append(f"{where}: the reviewer has not agreed to show the name; not recorded")
            continue
        try:
            date = dt.date.fromisoformat(on)
        except ValueError:
            date = None
        if not name or not role or not date or date > today:
            notes.append(f"{where}: needs a name, a role and a real date (YYYY-MM-DD); not recorded")
            continue
        entry = next((e for e in load_pack(r["country"])["entries"] if e["id"] == r["entry"]), None)
        lang = (r.get("lang") or "").strip() or None
        if not entry or reviews.entry_hash(entry, lang) != r.get("text_id"):
            notes.append(f"{where}: the text has changed since this sheet was made; send a new one")
            continue
        good.append({"country": r["country"], "entry": r["entry"], "kind": r["kind"], **({"lang": lang} if lang else {}), "by": name,
                     "role": role, "on": date.isoformat(), "text": r["text_id"]})
    return good, notes


def main(argv: list[str]) -> None:
    if len(argv) >= 2 and argv[0] == "export":
        country, lang = argv[1].upper(), argv[argv.index("--lang") + 1] if "--lang" in argv else None
        path = Path(f"review_{country}_{lang or 'facts'}.csv")
        with path.open("w", newline="", encoding="utf-8-sig") as f:  # the mark at the start lets Excel read Bangla
            w = csv.DictWriter(f, COLUMNS, restval="")
            w.writeheader()
            w.writerows(rows(country, lang))
        print(f"{path}: {len(rows(country, lang))} entries to review")
    elif len(argv) == 2 and argv[0] == "import":
        with open(argv[1], newline="", encoding="utf-8-sig") as f:
            good, notes = accept(list(csv.DictReader(f)))
        store = packs_dir().parent / "reviews.yaml"
        head = store.read_text(encoding="utf-8").split("signoffs:")[0]
        key = lambda s: (s["country"], s["entry"], s["kind"], s.get("lang"), str(s["on"]), s["by"])  # noqa: E731
        merged = {key(s): s for s in [*reviews.signoffs(), *good]}
        store.write_text(head + yaml.safe_dump({"signoffs": list(merged.values())}, allow_unicode=True, sort_keys=False), encoding="utf-8")
        print(f"recorded {len(good)} sign-offs in {store}")
        print("\n".join(notes))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
