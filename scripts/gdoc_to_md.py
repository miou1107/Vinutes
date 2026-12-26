"""Pull a Google Doc back as Markdown.

Usage: gdoc_to_md.py <doc-id-or-url> <out.md> [--record <minutes.md>] [--force]

Writes to <out.md>; refuses to overwrite an existing file unless --force (use a separate file such as
<name>.remote.md when merging, and --force only when the Doc is the final version).
--record <minutes.md> notes the Doc's modifiedTime in that minutes' .gdoc.json, which md_to_gdoc.py
--accept-current needs to prove nobody edited the Doc between this pull and the merge.
"""
import json
import re
import sys
import urllib.request
from itertools import groupby
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import key_points_view  # noqa: E402
from md_to_gdoc import AUTH, access_token, export_text, modified_time, sha, sidecar_for  # noqa: E402


def restore_headings(md: str) -> str:
    """Docs uploaded before 2026-10-14 had headings as bold paragraphs; turn them back into # headings."""
    out, seen_body, title_lines = [], False, 0
    for line in md.split('\n'):                 # not splitlines(): \x0b and U+2028 are soft breaks inside a line
        m = re.fullmatch(r'\*\*(.+?)\*\*\s*', line)
        if m and re.match(r'[一二三四五六七八九十]+、', m.group(1)):
            line, seen_body = '## ' + m.group(1), True
        elif m and re.match(r'（[一二三四五六七八九十]+）', m.group(1)):
            line = '### ' + m.group(1)
        elif m and not seen_body and title_lines < 2:
            line, title_lines = '# ' + m.group(1), title_lines + 1   # the two centred title lines on top
        elif line.strip():
            seen_body = True                       # anything else ends the title zone
        out.append(line)
    return '\n'.join(out).rstrip('\n') + '\n'


def without_key_points(md: str, doc: dict | None = None) -> str:
    """The key points on top of the Doc are drawn from the minutes and are no part of them: their tables go, and the next
    upload draws them again. `doc`, the Doc as the Docs API has it, tells which tables they are; without it they are
    the ones above the first heading from the one that is titled so to the last with a title of theirs, and none when
    that one is not there: a table of somebody's own is not to be lost for it."""
    lines = md.split('\n')
    tables = [[*rows] for is_row, rows in groupby(range(len(lines)), key=lambda n: lines[n].startswith('|')) if is_row]
    there = [el for el in (doc or {}).get('body', {}).get('content', []) if 'table' in el]
    if there and len(there) == len(tables):
        mine = [el for _, el in key_points_view.ours(doc).values()]
        drop = [rows for rows, el in zip(tables, there) if any(el is x for x in mine)]
    else:
        body = next((n for n, line in enumerate(lines) if re.match(r'##+ ', line)), len(lines))
        starts = lambda rows, names: re.match(r'\|[\s*]*(?:' + '|'.join(map(re.escape, names)) + r')(?=[\s|*])', lines[rows[0]])   # noqa: E731
        top = [rows for rows in tables if rows[0] < body]
        first = next((n for n, rows in enumerate(top) if starts(rows, key_points_view.HEADS)), len(top))
        drop = top[first:max([n for n, rows in enumerate(top) if starts(rows, key_points_view.TITLES)], default=0) + 1]
    if not drop:
        return md
    gone, first, last = {n for rows in drop for n in rows}, drop[0][0], drop[-1][-1]
    kept = ['' if first <= n <= last + 1 and not line.strip() else line for n, line in enumerate(lines) if n not in gone]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(kept))


def main():
    doc_id = re.search(r'[-\w]{25,}', sys.argv[1]).group(0)
    out = Path(sys.argv[2])
    if out.exists() and '--force' not in sys.argv:
        sys.exit(f'STOP: {out} exists; pull into a separate file, or add --force if the Doc is the final version')
    AUTH['Authorization'] = 'Bearer ' + access_token()
    pulled_at, pulled_text = modified_time(doc_id), export_text(doc_id)
    url = f'https://www.googleapis.com/drive/v3/files/{doc_id}/export?mimeType=text/markdown'
    md = urllib.request.urlopen(urllib.request.Request(url, headers=AUTH)).read().decode('utf-8').lstrip('﻿')
    # Google's export wraps indented lists in blockquotes and bolds every heading; undo both.
    md = re.sub(r'(?m)^> ', '', md)
    md = re.sub(r'(?m)^(#+) \*\*(.+?)\*\*\s*$', r'\1 \2', md)
    md = re.sub(r'(?m)  $', '', md)
    import doc_sync
    doc_sync.AUTH.update(AUTH)
    try:
        doc = doc_sync.get_doc(doc_id)
    except SystemExit:                               # the Docs API is off for this Cloud project
        doc = None
    md = without_key_points(restore_headings(md), doc)
    out.write_text(md, encoding='utf-8')
    if '--record' in sys.argv:
        sidecar = sidecar_for(Path(sys.argv[sys.argv.index('--record') + 1]))
        rec = json.loads(sidecar.read_text())
        rec['pulled_modifiedTime'] = pulled_at
        rec['pulled_sha256'] = sha(pulled_text)   # Drive's modifiedTime can lag behind an edit by seconds
        sidecar.write_text(json.dumps(rec, indent=2, ensure_ascii=False))
    print(out, len(md), 'chars')


if __name__ == '__main__':
    import vlog
    vlog.run(main)
