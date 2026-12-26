"""A small stand-in for Google Docs' batchUpdate: a Doc from fake_doc() is flattened into one token per index,
the planned requests are applied the way Google applies them, and the result is read back as units. Enough to see
that a plan, sent for real, leaves the Doc reading exactly like the new Markdown.

Tables can be put in, merged and deleted whole, the way the real Docs API was seen to do it (2026-12-25): a table put
into a paragraph at i gets a newline at i and starts at i + 1; merging cells moves no index, the first cell gets
the span and the covered ones stay, empty. A cell keeps the paddings it was given, to the twentieth of a point, and has
5 pt until then. unflatten() gives the Doc back as Google's JSON.
"""
import doc_sync as ds


def flatten(doc: dict) -> list:
    lists = doc['lists']
    flat = []
    for el in doc['body']['content']:
        if 'sectionBreak' in el:
            flat.append(('S',))
        elif 'paragraph' in el:
            flat += _paragraph(el['paragraph'], lists)
        else:
            flat.append(('T',))
            for row in el['table']['tableRows']:
                flat.append(('R',))
                for cell in row['tableCells']:
                    look = cell.get('tableCellStyle', {})
                    pads = [look.get(f'padding{side}', {}).get('magnitude', 5) for side in ('Left', 'Right')]
                    flat.append(('C', look.get('rowSpan', 1), look.get('columnSpan', 1), *pads))
                    for p in cell['content']:
                        flat += _paragraph(p['paragraph'], lists)
            flat.append(('E',))
    return flat


def _paragraph(par: dict, lists: dict) -> list:
    named = par.get('paragraphStyle', {}).get('namedStyleType', 'NORMAL_TEXT')
    if named == 'NORMAL_TEXT' and par.get('paragraphStyle', {}).get('alignment') == 'CENTER':
        named = 'CENTER'                             # a title line (doc_sync.title_lines)
    bullet = None
    if par.get('bullet'):
        level = lists[par['bullet']['listId']]['listProperties']['nestingLevels'][0]
        bullet = 'ol' if level.get('glyphType') == 'DECIMAL' else 'li'
    out = []
    for e in par['elements']:
        if 'textRun' not in e:
            out.append(('o', {k: v for k, v in e.items() if k not in ('startIndex', 'endIndex')}))      # a chip, an image, a footnote mark: one index
            continue
        for ch in e['textRun']['content']:
            if ch == '\n':
                out.append(('N', named, bullet))
            else:
                out.append(('c', ch))
                if ds.u16(ch) == 2:
                    out.append(('x',))
    return out


def apply(flat: list, requests: list) -> list:
    for r in requests:
        if 'deleteContentRange' in r:
            rng = r['deleteContentRange']['range']
            s, e = rng['startIndex'], rng['endIndex']
            if s < e and flat[s][0] == 'T' and table_end(flat, s) == e:
                del flat[s:e]                        # a whole table goes; the paragraphs around it stay
                continue
            assert s < e and all(t[0] in 'cxN' for t in flat[s:e]), ('delete crosses structure', s, e)
            assert not (flat[e - 1][0] == 'N' and e < len(flat) and flat[e][0] == 'T'), ('the newline before a table', s, e)
            assert any(t[0] == 'N' for t in flat[e:]), ('the last newline of the Doc', s, e)
            del flat[s:e]
        elif 'insertText' in r:
            i = r['insertText']['location']['index']
            assert flat[i][0] in 'cxNo', ('insert at a structural index', i, flat[i])
            assert ds.OBJ not in r['insertText']['text'], 'a picture cannot be typed in as text'
            nxt = next(t for t in flat[i:] if t[0] == 'N')
            toks = []
            for ch in r['insertText']['text']:
                if ch == '\n':
                    toks.append(('N', nxt[1], nxt[2]))
                else:
                    toks.append(('c', ch))
                    if ds.u16(ch) == 2:
                        toks.append(('x',))
            flat[i:i] = toks
        elif any(k in r for k in ('createParagraphBullets', 'deleteParagraphBullets', 'updateParagraphStyle')):
            key = next(iter(r))
            s, e = r[key]['range']['startIndex'], r[key]['range']['endIndex']
            j = s
            while j < len(flat) and flat[j][0] != 'N':
                j += 1
            for k in [j] + [k for k in range(j + 1, max(e, j + 1)) if k < len(flat) and flat[k][0] == 'N']:
                _, named, bullet = flat[k]
                if key == 'createParagraphBullets':
                    bullet = 'ol' if 'NUMBERED' in r[key]['bulletPreset'] else 'li'
                elif key == 'deleteParagraphBullets':
                    bullet = None
                else:
                    style = r[key]['paragraphStyle']
                    named = style.get('namedStyleType', 'NORMAL_TEXT' if named == 'CENTER' else named)
                    if style.get('alignment') == 'CENTER' and named == 'NORMAL_TEXT':
                        named = 'CENTER'
                    elif 'alignment' in style and style['alignment'] != 'CENTER' and named == 'CENTER':
                        named = 'NORMAL_TEXT'
                flat[k] = ('N', named, bullet)
        elif 'insertTable' in r:
            i, rows, cols = r['insertTable']['location']['index'], r['insertTable']['rows'], r['insertTable']['columns']
            assert flat[i][0] in 'cxNo' and not in_table(flat, i), ('a table at a structural index', i, flat[i])
            nxt = next(t for t in flat[i:] if t[0] == 'N')
            cell = [('C', 1, 1, 5, 5), ('N', 'NORMAL_TEXT', None)]
            flat[i:i] = [('N', nxt[1], nxt[2]), ('T',), *([('R',)] + cell * cols) * rows, ('E',)]
        elif 'mergeTableCells' in r:
            at, down, across = cells_of(flat, r['mergeTableCells']['tableRange'])
            assert all(read_cell(flat, k) == '' for k in at[1:]), ('words in a cell that gets covered', at)
            flat[at[0]] = ('C', down, across, *flat[at[0]][3:])
        elif any(k in r for k in ('updateTableCellStyle', 'updateTableColumnProperties', 'updateTableRowStyle')):
            key = next(iter(r))
            if key == 'updateTableCellStyle':
                for i in cells_of(flat, r[key]['tableRange'])[0]:
                    pads = [r[key]['tableCellStyle'].get(f'padding{side}', {}).get('magnitude', had)
                            for side, had in zip(('Left', 'Right'), flat[i][3:])]
                    flat[i] = (*flat[i][:3], *pads)
            else:
                start = r[key]['tableStartLocation']['index']
                assert flat[start][0] == 'T', ('no table starts there', start, flat[start])
                rows = table_cells(flat, start)
                for k in r[key].get('columnIndices', []):
                    assert k < len(rows[0]), ('no such column', k)
                for k in r[key].get('rowIndices', []):
                    assert k < len(rows), ('no such row', k)
        elif 'updateTextStyle' in r:
            s, e = r['updateTextStyle']['range']['startIndex'], r['updateTextStyle']['range']['endIndex']
            assert s <= e <= len(flat), ('style range outside the Doc', s, e)
    return flat


def table_end(flat: list, start: int) -> int:
    """One past the table that starts at `start` (tables inside tables do not happen here)."""
    return next(i for i in range(start, len(flat)) if flat[i][0] == 'E') + 1


def in_table(flat: list, i: int) -> bool:
    return sum(t[0] == 'T' for t in flat[:i]) > sum(t[0] == 'E' for t in flat[:i])


def table_cells(flat: list, start: int) -> list:
    """Rows of the indexes of the table's cells."""
    rows = []
    for i in range(start, table_end(flat, start)):
        if flat[i][0] == 'R':
            rows.append([])
        elif flat[i][0] == 'C':
            rows[-1].append(i)
    return rows


def cells_of(flat: list, rng: dict) -> tuple:
    where = rng['tableCellLocation']
    start = where['tableStartLocation']['index']
    assert flat[start][0] == 'T', ('no table starts there', start, flat[start])
    rows, r, k = table_cells(flat, start), where['rowIndex'], where['columnIndex']
    down, across = rng['rowSpan'], rng['columnSpan']
    assert r + down <= len(rows) and k + across <= len(rows[0]), ('outside the table', r, k, down, across)
    return [rows[r + a][k + b] for a in range(down) for b in range(across)], down, across


def read_cell(flat: list, i: int) -> str:
    text = ''
    for t in flat[i + 1:]:
        if t[0] in 'CRE':
            break
        text += t[1] if t[0] == 'c' else ''
    return text


def unflatten(flat: list, revision: str = '') -> dict:
    """The Doc as Google's JSON again."""
    lists = {'B': {'listProperties': {'nestingLevels': [{'glyphSymbol': '●'}]}},
             'N': {'listProperties': {'nestingLevels': [{'glyphType': 'DECIMAL'}]}}}
    body, i = [], 0

    def paragraph() -> dict:
        nonlocal i
        start, at, text, elements = i, i, '', []

        def run(end: int, words: str):
            return [{'startIndex': at, 'endIndex': end, 'textRun': {'content': words, 'textStyle': {}}}] if words else []
        while flat[i][0] != 'N':
            if flat[i][0] == 'o':
                elements += run(i, text) + [{**flat[i][1], 'startIndex': i, 'endIndex': i + 1}]
                at, text = i + 1, ''
            else:
                text += flat[i][1] if flat[i][0] == 'c' else ''
            i += 1
        _, named, bullet = flat[i]
        i += 1
        elements += run(i, text + '\n')
        style = {'namedStyleType': 'NORMAL_TEXT', 'alignment': 'CENTER'} if named == 'CENTER' else {'namedStyleType': named}
        if named.startswith('HEADING'):
            style['headingId'] = f'h.{start}'
        par = {'elements': elements, 'paragraphStyle': style}
        if bullet:
            par['bullet'] = {'listId': 'B' if bullet == 'li' else 'N', 'nestingLevel': 0}
        return {'startIndex': start, 'endIndex': i, 'paragraph': par}

    while i < len(flat):
        if flat[i][0] == 'S':
            body.append({'startIndex': i, 'endIndex': i + 1, 'sectionBreak': {}})
            i += 1
        elif flat[i][0] == 'T':
            start, rows = i, []
            i += 1
            while flat[i][0] == 'R':
                i += 1
                cells = []
                while flat[i][0] == 'C':
                    look = {'rowSpan': flat[i][1], 'columnSpan': flat[i][2],
                            **{f'padding{side}': {'magnitude': pad, 'unit': 'PT'} for side, pad in zip(('Left', 'Right'), flat[i][3:])}}
                    i += 1
                    content = []
                    while flat[i][0] not in 'CRE':
                        content.append(paragraph())
                    cells.append({'content': content, 'tableCellStyle': look})
                rows.append({'tableCells': cells})
            i += 1
            body.append({'startIndex': start, 'endIndex': i, 'table': {'tableRows': rows}})
        else:
            body.append(paragraph())
    return {'documentId': 'DOC', 'revisionId': revision, 'body': {'content': body}, 'lists': lists}


def read(flat: list) -> list:
    """[(kind, text)]: paragraphs (empty ones dropped) and cells, in reading order."""
    out, cur, cell = [], '', None
    for t in flat:
        if t[0] in 'SR':
            continue
        if t[0] == 'T':
            continue
        if t[0] == 'C':
            if cell is not None:
                out.append(('cell', cell))
            cell = ''
        elif t[0] == 'E':
            if cell is not None:
                out.append(('cell', cell))
            cell = None
        elif t[0] == 'c':
            cur += t[1]
        elif t[0] == 'N':
            if cell is not None:
                cell = (cell + ' ' + cur).strip() if cell else cur
            else:
                kind = 'h1' if t[1] == 'CENTER' else f'h{t[1][-1]}' if t[1].startswith('HEADING') else (t[2] or 'p')
                if ds.norm(cur):
                    out.append((kind, ds.norm(cur)))
            cur = ''
    return out


def want(md: str) -> list:
    out = []
    for b in ds.parse(md)[1]:
        if b.kind == 'cell':
            out.append(('cell', ds.norm(b.plain)))
        elif ds.norm(b.plain):
            out.append((b.kind, ds.norm(b.plain)))
    return out


def after_push(doc: dict, plan) -> list:
    return read(apply(flatten(doc), plan.requests))
