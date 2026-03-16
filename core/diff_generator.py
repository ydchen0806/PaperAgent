"""Generate side-by-side and unified diffs for polished LaTeX content."""

from __future__ import annotations

import difflib
import html


def unified_diff(original: str, polished: str, filename: str = "section.tex") -> str:
    """Return a unified diff string."""
    orig_lines = original.splitlines(keepends=True)
    pol_lines = polished.splitlines(keepends=True)
    diff = difflib.unified_diff(
        orig_lines, pol_lines, fromfile=f"original/{filename}", tofile=f"polished/{filename}"
    )
    return "".join(diff)


def side_by_side_html(original: str, polished: str) -> str:
    """Generate an HTML table showing original vs polished side by side with highlights."""
    orig_lines = original.splitlines()
    pol_lines = polished.splitlines()

    matcher = difflib.SequenceMatcher(None, orig_lines, pol_lines)

    rows: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for i in range(i1, i2):
                line = html.escape(orig_lines[i])
                rows.append(
                    f'<tr><td class="line-num">{i+1}</td>'
                    f'<td class="equal">{line}</td>'
                    f'<td class="line-num">{j1 + (i - i1) + 1}</td>'
                    f'<td class="equal">{line}</td></tr>'
                )
        elif tag == "replace":
            max_len = max(i2 - i1, j2 - j1)
            for k in range(max_len):
                left_num = str(i1 + k + 1) if k < (i2 - i1) else ""
                right_num = str(j1 + k + 1) if k < (j2 - j1) else ""
                left = html.escape(orig_lines[i1 + k]) if k < (i2 - i1) else ""
                right = html.escape(pol_lines[j1 + k]) if k < (j2 - j1) else ""
                left_cls = "removed" if left else "empty"
                right_cls = "added" if right else "empty"
                rows.append(
                    f'<tr><td class="line-num">{left_num}</td>'
                    f'<td class="{left_cls}">{left}</td>'
                    f'<td class="line-num">{right_num}</td>'
                    f'<td class="{right_cls}">{right}</td></tr>'
                )
        elif tag == "delete":
            for i in range(i1, i2):
                line = html.escape(orig_lines[i])
                rows.append(
                    f'<tr><td class="line-num">{i+1}</td>'
                    f'<td class="removed">{line}</td>'
                    f'<td class="line-num"></td>'
                    f'<td class="empty"></td></tr>'
                )
        elif tag == "insert":
            for j in range(j1, j2):
                line = html.escape(pol_lines[j])
                rows.append(
                    f'<tr><td class="line-num"></td>'
                    f'<td class="empty"></td>'
                    f'<td class="line-num">{j+1}</td>'
                    f'<td class="added">{line}</td></tr>'
                )

    table_rows = "\n".join(rows)
    return f"""<style>
.diff-table {{ width: 100%; border-collapse: collapse; font-family: 'Courier New', monospace; font-size: 13px; }}
.diff-table td {{ padding: 2px 8px; border: 1px solid #e0e0e0; white-space: pre-wrap; word-break: break-all; }}
.diff-table .line-num {{ width: 40px; color: #999; text-align: right; background: #f8f8f8; }}
.diff-table .equal {{ background: #fff; }}
.diff-table .added {{ background: #e6ffec; }}
.diff-table .removed {{ background: #ffebe9; }}
.diff-table .empty {{ background: #f6f6f6; }}
</style>
<table class="diff-table">
<thead><tr>
  <th colspan="2" style="background:#ffebe9;color:#333;padding:8px;">Original</th>
  <th colspan="2" style="background:#e6ffec;color:#333;padding:8px;">Polished</th>
</tr></thead>
<tbody>
{table_rows}
</tbody>
</table>"""


def compute_change_stats(original: str, polished: str) -> dict:
    """Compute statistics about the changes."""
    orig_lines = original.splitlines()
    pol_lines = polished.splitlines()
    matcher = difflib.SequenceMatcher(None, orig_lines, pol_lines)

    added = 0
    removed = 0
    changed = 0
    unchanged = 0

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            unchanged += i2 - i1
        elif tag == "replace":
            changed += max(i2 - i1, j2 - j1)
        elif tag == "insert":
            added += j2 - j1
        elif tag == "delete":
            removed += i2 - i1

    total = unchanged + changed + removed
    change_ratio = (changed + added + removed) / max(total, 1)

    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "unchanged": unchanged,
        "change_ratio": round(change_ratio * 100, 1),
    }
