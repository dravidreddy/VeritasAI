"""Auto-fixer for JSON syntax errors in QuestionBank .md files."""
import json
import pathlib
import re

QB_DIR = pathlib.Path(__file__).parent.parent.parent / "QuestionBank"

FAILURES = {
    "HRQB1.md": [3],
    "HRQB2.md": [19, 34, 50, 77, 132, 158, 159, 165, 171, 184, 186, 191, 208],
    "TechnicalQB1.md": [3, 15],
    "TechnicalQB2.md": [62],
}


def fix_line(raw: str):
    """Try to fix a broken JSON line by cleaning up apostrophes/quotes."""
    # Replace curly/smart apostrophes with straight ones
    fixed = (
        raw.replace("\u2019", "'")
           .replace("\u2018", "'")
           .replace("\u2032", "'")
           .replace("\u201c", '"')
           .replace("\u201d", '"')
    )
    try:
        json.loads(fixed)
        return fixed, True
    except json.JSONDecodeError:
        pass

    # Aggressive fallback: remove bare apostrophes that appear mid-word
    fixed2 = re.sub(r"(?<=\w)'\s*(?=\w)", "", fixed)
    try:
        json.loads(fixed2)
        return fixed2, True
    except json.JSONDecodeError:
        pass

    return raw, False


total_fixed = 0
total_unfixable = 0

for fn, bad_lines in FAILURES.items():
    fp = QB_DIR / fn
    if not fp.exists():
        print(f"[SKIP] {fn} not found")
        continue

    with open(fp, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    file_changed = 0
    for ln in bad_lines:
        idx = ln - 1
        if idx >= len(lines):
            print(f"[SKIP] {fn}:line {ln} out of range")
            continue

        raw = lines[idx].rstrip()
        fixed, ok = fix_line(raw)

        if ok and fixed != raw:
            lines[idx] = fixed + "\n"
            file_changed += 1
            total_fixed += 1
            print(f"[FIXED]     {fn}:line {ln}")
        elif ok:
            print(f"[ALREADY OK] {fn}:line {ln}")
        else:
            total_unfixable += 1
            print(f"[UNFIXABLE] {fn}:line {ln} — manual fix needed")

    if file_changed:
        with open(fp, "w", encoding="utf-8") as f:
            f.writelines(lines)
        print(f"  => Saved {fn} ({file_changed} line(s) fixed)\n")

print(f"\nSummary: {total_fixed} fixed, {total_unfixable} need manual review")
