"""The key points on top of the minutes (會議重點), laid out as tables and drawn three ways.

layout() turns the checked data of key_points.py into a few tables: the headline, the meeting's figures beside a bar
chart (or a flow), what was agreed beside what is still open, and the action items by date. The same layout is drawn
  into the Word file (to_docx), which Google turns into the Doc's own tables when the minutes are uploaded,
  into a Doc people already have open (changes): only the lines, or the one table, that changed (Docs API),
  into the window's own preview (to_html).
There is no picture anywhere: a box is a table cell with a ground colour and a bar is a run of coloured spaces, so
colleagues change, copy and search every word (Vin 2026-12-25). Google's API has no request for a chart or a drawing.

Every line knows what it is of (Par.parts). When a colleague changes words in the Doc, key_points.heard() keeps them on
that very item (`hand`), and the layout prints them there from then on instead of its own.
The Doc's tables are told from anybody else's by their cells' paddings, a few twentieths of a point off (MARKS): that
does not show, Google keeps it exactly, and it stays when words, rows or the place in the Doc change.
"""
from __future__ import annotations

import difflib
import html
import re
import sys
from dataclasses import dataclass, field, replace
from itertools import groupby
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from google_setup import settings  # noqa: E402

NB = '\u00a0'                    # the spaces a bar and a name tag are made of: they never wrap
WIDE = 9026                      # the text width in twips (md_to_docx.CONTENT_DXA)
ALL = ('top', 'left', 'bottom', 'right')
WORDS = {
    'zh-TW': {'key_points': '會議重點', 'agreed': '初步共識', 'open': '待決事項', 'todo': '行動方案',
              'undated': '日期未定', 'nobody': '未定', 'count': '{n} 件', 'more': '＋{n} 件'},
    'en': {'key_points': 'Key Points', 'agreed': 'Agreements', 'open': 'Open Questions', 'todo': 'Action Items',
           'undated': 'No date', 'nobody': 'TBD', 'count': '{n}', 'more': '+{n} more'},
}
ORDER = ('head', 'figures', 'chart', 'points', 'todo')       # the tables, top to bottom; a meeting has some of them
HEADS = tuple(w['key_points'] for w in WORDS.values())        # what the first table starts with, in both languages
TITLES = HEADS + tuple(w[k] for w in WORDS.values() for k in ('agreed', 'open', 'todo'))
# added to the left and the right padding of every cell, in twips; ours all end in 0 without it, and no other table
# has two sides that differ like this
MARKS = {'head': (1, 6), 'figures': (2, 7), 'chart': (3, 8), 'points': (4, 9), 'todo': (6, 1)}


def words(lang: str) -> dict:
    return WORDS['en' if lang == 'en' else 'zh-TW']


# --- colours ------------------------------------------------------------------------------------

def toned(code: str, k: float) -> str:
    """The colour mixed with white: k is how much white."""
    return ''.join(f'{round(int(code[i:i + 2], 16) + (255 - int(code[i:i + 2], 16)) * k):02X}' for i in (0, 2, 4))


def chosen(key: str, default: str) -> str:
    """The minutes' own title and section colours (settings.json "style", as md_to_docx.py reads them)."""
    style = settings().get('style')
    value = str((style if isinstance(style, dict) else {}).get(key) or '').lstrip('#').upper()
    return value if re.fullmatch(r'[0-9A-F]{6}', value) else default


HEAD = chosen('title_color', '14304A')
ACCENT = chosen('section_color', '1D6F68')
TINT = 'E6EEF1' if HEAD == '14304A' else toned(HEAD, 0.9)
PALE = 'A9CDC8' if ACCENT == '1D6F68' else toned(ACCENT, 0.63)
PAGE, EDGE, INK, SOFT, WHITE = 'F6F9FA', 'D3DDE3', '23303B', '66737E', 'FFFFFF'
WAIT, WAIT_EDGE, WAIT_INK = 'FFF6DC', 'EFD592', 'A86A0C'
PEOPLE = [('DCE8F6', '1F4F86'), ('DCF0E5', '1E6B49'), ('E9E2F6', '5A3E94'), ('FADFE6', '9A2E52'),
          ('D9EFF2', '17626B'), ('F4E9CF', '73590F'), ('E3E7EB', '46505A')]


# --- the layout ---------------------------------------------------------------------------------

@dataclass
class Run:
    text: str
    size: float = 11
    bold: bool = False
    ink: str = INK
    back: str = ''
    jump: bool = False           # a link to the action items further down the same document


@dataclass
class Par:
    runs: list
    align: str = 'START'         # START, CENTER, END
    above: int = 0               # twips
    below: int = 0
    line: int = 260              # 240 = single
    bullet: bool = False
    parts: tuple = ()            # what its words are of: (role, ids, this program's words, the words printed) each

    @property
    def text(self) -> str:
        return ''.join(r.text for r in self.runs)


@dataclass
class Cell:
    pars: list
    fill: str = ''
    edge: str = ''
    sides: tuple = ALL
    pad: tuple = (80, 140, 80, 140)      # top, left, bottom, right, in twips
    middle: bool = False
    across: int = 1
    down: int = 1
    of: str = ''                 # the list whose items its lines are: a line put in here is one more of them


@dataclass
class Table:
    name: str
    widths: list                 # twips
    rows: list                   # each a list of Cells, one per column; None where a merged cell covers it
    tall: dict = field(default_factory=dict)     # row -> its least height in twips

    @property
    def said(self) -> list:
        """The words of every cell: rows of cells of paragraphs, None for a covered cell."""
        return [[None if c is None else [p.text for p in c.pars] for c in row] for row in self.rows]

    @property
    def shape(self) -> list:
        """Rows, columns and merged cells: two tables of one shape differ only in words."""
        return [[None if c is None else [c.down, c.across] for c in row] for row in self.rows]

    @property
    def refs(self) -> list:
        """What the words of every cell are of: [its list, the parts of each paragraph], None for a covered cell."""
        return [[None if c is None else [c.of, [[list(x) for x in p.parts] for p in c.pars]] for c in row]
                for row in self.rows]


def em(text: str) -> float:
    """About how wide the text is, in its own size: a Chinese character is 1, a Latin letter or a figure 0.56."""
    return sum(1 if ord(ch) > 0x2e7f else 0.28 if ch in ' \u00a0.,' else 0.56 for ch in text)


def each_name(who: str) -> list:
    """「王小明、陳小華」 as the names in it."""
    return [n.strip() for n in re.split(r'[、,，;；/／]|\s+(?:and|&)\s+', who) if n.strip()]


def typed(items: list, role: str, runs: list) -> tuple:
    """(the runs to print, what they are of): this program's own, or what a colleague typed in their place, as long
    as those are still the words they replaced. `items` share the words: a date over several actions."""
    own = ''.join(r.text for r in runs)
    hand = (items[0].get('hand') or {}).get(role) or {}
    now = hand['now'] if hand.get('was') == own else own
    return runs if now == own else reworded(runs, now or ''), (role, [i['id'] for i in items], own, now)


def reworded(runs: list, text: str) -> list:
    """The runs with other words: what stays keeps its look, what is new takes the look of what it replaces."""
    old, whose = ''.join(r.text for r in runs), [run for run in runs for _ in run.text]
    if not whose or not text:
        return [replace(runs[0], text=text)]
    p = shared(old, text)
    s = shared(old[p:][::-1], text[p:][::-1])
    take = whose[p] if p < len(old) - s else whose[max(p - 1, 0)]
    new = whose[:p] + [take] * (len(text) - p - s) + whose[len(old) - s:]
    return [replace(run[0][0], text=''.join(ch for _, ch in run))
            for run in ([*g] for _, g in groupby(zip(new, text), key=lambda x: id(x[0])))]


def shared(a: str, b: str) -> int:
    """How many characters the two start with in common."""
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n


def lines(items: list, role: str, runs: list, **look) -> list:
    """One thing the block says, as paragraphs: one, more when it has line breaks (a colleague added a line under it),
    and one without runs, which layout() leaves out, when a colleague deleted it."""
    runs, part = typed(items, role, runs)
    if part[3] is None:
        return [Par([], parts=(part,), **look)]
    out: list = [[]]
    for run in runs:
        for n, words_there in enumerate(run.text.split('\n')):
            out += [[]] if n else []
            out[-1] += [replace(run, text=words_there)] if words_there else []
    return [Par(x or [replace(runs[-1], text='')], parts=(part,), **look) for x in out]


def tags(who: list, colours: dict, lang: str) -> list:
    if not who:
        return [Run(words(lang)['nobody'], 10.5, True, SOFT)]
    runs = []
    for name in who:
        back, ink = colours[name]
        runs += ([Run(' ', 10)] if runs else []) + [Run(f'{NB}{name}{NB}', 10.5, True, ink, back)]
    return runs


def value_runs(item: dict, size: float) -> list:
    """「約 1,200 筆」: the figure large, the words around it small."""
    m = re.fullmatch(r'(\D*?)\s*(\d.*)', item['value'])
    lead, value = m.groups() if m else ('', item['value'])
    return (([Run(lead + ' ', 11, True)] if lead else []) + [Run(value, size, True, ACCENT)]
            + ([Run(' ' + item['unit'], 11, True)] if item.get('unit') else []))


def head(data: dict, block: dict, lang: str) -> Table:
    dark = {'fill': HEAD, 'edge': HEAD}
    return Table('head', [6000, 3026], [
        [Cell(lines([block], 'key_points', [Run(words(lang)['key_points'], 10.5, True, TINT)]), pad=(110, 200, 0, 100), **dark),
         Cell(lines([block], 'date', [Run(data.get('date') or ' ', 10.5, True, TINT)], align='END'), pad=(110, 100, 0, 200),
              **dark)],
        [Cell(lines([data['headline']], 'text', [Run(data['headline']['text'], 19, True, WHITE)], line=215),
              pad=(110, 200, 120, 200), across=2, **dark), None]])


def figures(items: list) -> Table:
    each = WIDE // len(items)
    widths = [each] * (len(items) - 1) + [WIDE - each * (len(items) - 1)]
    return Table('figures', widths, [[
        Cell(lines([i], 'value', value_runs(i, 22), align='CENTER', line=250)
             + lines([i], 'label', [Run(i['label'], 10, ink=SOFT)], align='CENTER', line=250),
             PAGE, EDGE, pad=(80, 80, 80, 80)) for i in items]])


def shown_number(value: float) -> str:
    return f'{int(value):,}' if float(value).is_integer() else f'{value:,}'


def bar_words(item: dict, unit: str) -> str:
    return f'  {shown_number(item["value"])}{" " + unit if unit else ""}'


def bar_value(fig: dict, item: dict) -> float:
    """What a bar is as long as: its own figure, or the one a colleague typed beside it when that is a figure and its
    unit and nothing else."""
    unit = fig.get('unit') or ''
    hand = (fig.get('hand') or {}).get('figure:' + item['label']) or {}
    m = re.fullmatch(r'\s*(\d[\d,]*(?:\.\d+)?)\s*(\S*)\s*', hand.get('now') or '') if hand.get('was') == bar_words(item, unit) else None
    return float(m[1].replace(',', '')) if m and m[2] in ('', unit) else item['value']


def bars(fig: dict, beside: list) -> Table:
    """The bars, with the meeting's figures in one tall cell on their left when there are any."""
    side = 2450 if beside else 0
    items, unit = fig['items'], fig.get('unit') or ''
    label = int(min(2700, max(1150, max(em(i['label']) for i in items) * 220 + 260)))
    room = WIDE - side - label
    # how many coloured spaces the longest bar has: its number stays on the same line in the browser too, whose
    # letters are wider than those of the PDF
    full = max(8, min(44 if beside else 62, int((room / 20 - 8 - max(em(bar_words(i, unit)) for i in items) * 13) / 4.4)))
    values = [bar_value(fig, i) for i in items]
    top = max(values) or 1
    rows, tall = [], {}
    title = Cell(lines([fig], 'title', [Run(fig['title'], 12, True, HEAD)]), '', EDGE, ('top', 'left', 'right'),
                 (110, 180, 50, 180), across=2)
    rows.append([title, None])
    for n, (item, value) in enumerate(zip(items, values)):
        low, end = (110, ('bottom',)) if n == len(items) - 1 else (55, ())
        bar = Run(NB * max(1, round(value / top * full)), 13, back=ACCENT if value == top else PALE)
        said = lines([fig], 'figure:' + item['label'], [Run(bar_words(item, unit), 11, True)])
        said[0].runs.insert(0, bar)
        rows.append([
            Cell(lines([fig], 'label:' + item['label'], [Run(item['label'], 11, True)]), '', EDGE, ('left',) + end,
                 (55, 180, low, 40), True),
            Cell(said, '', EDGE, ('right',) + end, (55, 40, low, 60), True)])
    if beside:
        pars = []
        for i in beside:
            pars += lines([i], 'value', value_runs(i, 17), align='CENTER', above=50 if pars else 0, line=230)
            pars += lines([i], 'label', [Run(i['label'], 9, ink=SOFT)], align='CENTER', line=230)
        rows[0].insert(0, Cell(pars, PAGE, EDGE, pad=(70, 60, 70, 60), middle=True, down=len(rows)))
        for row in rows[1:]:
            row.insert(0, None)
        least = max(440, (860 * len(beside) + 140 - 560) // len(items) - 110)
        tall = {r: least for r in range(1, len(rows))}
    return Table('chart', ([side] if beside else []) + [label, room], rows, tall)


def flow(fig: dict) -> Table:
    steps = fig['steps']
    n = len(steps)
    arrow, side = (420, 60) if n < 5 else (340, 40)
    box = (WIDE - 400 - arrow * (n - 1)) // n
    # the steps' names on one line each, in smaller letters when that is what it takes (a space may break)
    room = points_of(box - 2 * side)['magnitude'] / 1.05
    longest = max(em(word) for step in steps for word in step['label'].split())
    size = next((z for z in (11.5, 11, 10.5, 10) if longest * z <= room), 10.5)
    widths = [200] + [w for i in range(n) for w in ((box, arrow) if i < n - 1 else (box,))]
    widths.append(WIDE - sum(widths))
    cols = len(widths)
    bare = (0, 0, 0, 0)
    middle = [Cell([Par([Run(' ', 4)])], '', EDGE, ('left',), bare)]
    for i, step in enumerate(steps):
        note = '\n'.join(part for part in step['note'].split('|') if part)
        middle.append(Cell(lines([fig], f'label:{i}', [Run(step['label'], size, True, HEAD)], align='CENTER')
                           + (lines([fig], f'note:{i}', [Run(note, 9.5, ink=SOFT)], align='CENTER', line=250) if note else []),
                           TINT, pad=(130, side, 130, side), middle=True))
        if i < n - 1:
            middle.append(Cell([Par([Run('→', 15, True, ACCENT)], 'CENTER')], pad=bare, middle=True))
    middle.append(Cell([Par([Run(' ', 4)])], '', EDGE, ('right',), bare))
    return Table('chart', widths, [
        [Cell(lines([fig], 'title', [Run(fig['title'], 12, True, HEAD)]), '', EDGE, ('top', 'left', 'right'),
              (110, 200, 90, 200), across=cols)] + [None] * (cols - 1),
        middle,
        [Cell([Par([Run(' ', 7)])], '', EDGE, ('bottom', 'left', 'right'), bare, across=cols)] + [None] * (cols - 1)])


def listed(block: dict, role: str, title: str, items: list, ink: str, colours: dict, lang: str) -> list:
    pars = lines([block], role, [Run(title, 12, True, ink)], below=60)
    for i in items:
        if i.get('gone'):
            continue
        text, one = typed([i], 'text', [Run(i['text'], 11)])
        who, two = typed([i], 'who', [Run('  ', 10)] + tags(each_name(i['who']), colours, lang)) if i.get('who') else ([], ())
        pars.append(Par([*text, *who], below=12, line=255, bullet=True, parts=(one, two) if two else (one,)))
    return pars


def points(data: dict, block: dict, colours: dict, lang: str) -> Table | None:
    said, cells, widths = words(lang), [], []
    both = data['decisions'] and data['open']
    if data['decisions']:
        widths.append(5000 if both else WIDE)
        cells.append(Cell(listed(block, 'agreed', said['agreed'], data['decisions'], HEAD, colours, lang), '', EDGE,
                          ('top', 'left', 'bottom') if both else ALL, (110, 200, 80, 120), of='decisions'))
    if data['open']:
        widths.append(WIDE - sum(widths))
        cells.append(Cell(listed(block, 'open', said['open'], data['open'], WAIT_INK, colours, lang), WAIT, WAIT_EDGE,
                          pad=(110, 180, 80, 120), of='open'))
    return Table('points', widths, [cells]) if cells else None


def theirs(item: dict) -> str | None:
    """The words a colleague gave an action: '' when they took them out, None when they are as this program had them."""
    return ((item.get('hand') or {}).get('what') or {}).get('now')


def by_date(items: list, when, who) -> list:
    """The rows of the action items: [(the actions a row is of, how many more there are in the minutes)]. One row per
    date and person; work without a date is one row per person, the first thing they do and how many more, and what a
    colleague put in their own words. `when` and `who` tell what stands in those two cells for an action, so that what a
    colleague typed there goes no further than the actions they typed it for."""
    items = [i for i in items if not i.get('gone')]
    rows = [(list(some), 0) for _, some in groupby([i for i in items if i['when']], key=lambda i: (when(i), who(i)))]
    loose: dict = {}
    for i in items:
        if not i['when']:
            loose.setdefault((when(i), who(i)), []).append(i)
    ours_of = lambda some: [i for i in some if not i.get('typed')]    # noqa: E731
    for ((own, now), _), some in sorted(loose.items(), key=lambda kv: (kv[0][0][0] == kv[0][0][1], kv[0][0][0] != '', -len(ours_of(kv[1])))):
        ours = ours_of(some)
        if own != now or not own or not ours:        # a colleague dated these, or their rows name a time that may not be
            rows.append((some, 0))                   # by when (date_of): each of them shows
        else:
            row = [i for i in some if i.get('typed') or i is ours[0] or theirs(i)]
            rows.append((row, sum(theirs(i) != '' and not any(i is x for x in row) for i in ours)))
    return rows


def date_of(item: dict, lang: str) -> list:
    """None: the row names a time that may not be by when it is to be done (key_points.due). Then nothing stands there."""
    return [Run('' if item['when'] is None else item['when'] or words(lang)['undated'], 11, True, HEAD if item['when'] else SOFT)]


def own_row(item: dict, lang: str) -> dict:
    """An action item's date and people the way this program prints them."""
    plain = {n: ('', '') for n in item['who']}
    return {'when': date_of(item, lang)[0].text, 'who': ''.join(r.text for r in tags(item['who'], plain, lang))}


def todo(data: dict, block: dict, colours: dict, lang: str) -> Table | None:
    if not data['todo']:
        return None
    said = words(lang)
    when = lambda i: typed([i], 'when', date_of(i, lang))[1][2:]                                    # noqa: E731
    who = lambda i: typed([i], 'who', tags(i['who'], colours, lang))[1][2:]                         # noqa: E731
    shown = by_date(data['todo'], when, who)
    longest = max([em(line) for row, _ in shown for line in (when(row[0])[1] or '').split('\n')] + [em(said['undated'])])
    wide = int(min(2200, max(1350, longest * 230 + 290)))
    count = sum(not i.get('typed') for i in data['todo'])
    rows = [[Cell(lines([block], 'todo', [Run(said['todo'], 12, True, HEAD)]), TINT, pad=(80, 200, 80, 60), across=2), None,
             Cell(lines([block], 'count', [Run(said['count'].format(n=count), 11, True, SOFT)], align='END'), TINT,
                  pad=(80, 60, 80, 200))]]
    line = {'edge': EDGE, 'sides': ('bottom',)}
    for _, some in groupby(shown, key=lambda row: when(row[0][0])):         # one date cell over the rows of one date
        some = list(some)
        dated = [i for row, _ in some for i in row]
        for n, (row, more) in enumerate(some):
            jump = [Run('　' if lang != 'en' else '  ', 10),
                    Run(said['more'].format(n=more), 10, True, ACCENT, jump=True)] if more else []
            there = [i for i in row if theirs(i) != ''] or row         # where a colleague took the words out, nothing stands
            what, first = [], next((i for i in there if not i.get('typed')), there[0])      # as long as nothing else is there
            for i in there:
                text, one = typed([i], 'what', [Run(i['what'], 11)])
                rest, two = typed([i], 'more', jump) if jump and i is first else ([], ())
                what.append(Par([*text, *rest], line=250, parts=(one, two) if two else (one,)))
            rows.append([
                None if n else Cell(lines(dated, 'when', date_of(dated[0], lang)), pad=(28, 200, 28, 60), down=len(some), **line),
                Cell(lines(row, 'who', tags(row[0]['who'], colours, lang)), pad=(28, 60, 28, 60), **line),
                Cell(what, pad=(28, 60, 28, 60), of='todo', **line)])
    return Table('todo', [wide, 1850, WIDE - 1850 - wide], rows)


def places(data: dict) -> dict:
    """name -> which of the PEOPLE colours is theirs. Kept with the data (`people`), so a name keeps its colour when
    the people around it change; a new name takes the first colour nobody has."""
    names = dict.fromkeys([n for i in data['todo'] for n in i['who']]      # an open question a colleague put under the
                          + [n for i in data['open'] + data['decisions'] for n in each_name(i.get('who') or '')])     # agreements
    had = data.get('people') or {}
    found = {n: had[n] for n in names if n in had}
    for name in names:
        if name not in found:
            found[name] = next(n for n in range(len(names) + len(found) + 1) if n not in found.values())
    return found


def layout(data: dict) -> list:
    """The block's tables, top to bottom, always in the order of ORDER; none without a headline."""
    if not data['headline'].get('text'):
        return []
    lang = data.get('lang') or 'zh-TW'
    block = {'id': 0, 'hand': data.get('hand') or {}}            # its own words: the titles, the date, the count
    colours = {name: PEOPLE[n % len(PEOPLE)] for name, n in places(data).items()}
    fig, numbers = data.get('figure'), data.get('numbers') or []
    beside = numbers if fig and fig['type'] == 'bar' and len(fig['items']) >= len(numbers) else []
    tables = [head(data, block, lang)]
    if numbers and not beside:
        tables.append(figures(numbers))
    if fig:
        tables.append(bars(fig, beside) if fig['type'] == 'bar' else flow(fig))
    tables += [t for t in (points(data, block, colours, lang), todo(data, block, colours, lang)) if t]
    for t in tables:
        left, right = MARKS[t.name]
        for r, row in enumerate(t.rows):
            for k, c in enumerate(row):
                if c is None:
                    continue
                pars = [q for n, p in enumerate(c.pars) for q in ([p] if p.parts else [       # an arrow, a gap: its own
                    replace(p, runs=x.runs, parts=x.parts) for x in lines([block], f'{t.name}:{r}:{k}:{n}', p.runs)])]
                c.pars = [p for p in pars if p.runs] or [replace(pars[0], runs=[Run('')], bullet=False)]
                c.pad = (c.pad[0], c.pad[1] + left, c.pad[2], c.pad[3] + right)
    return tables


def bare(name: str) -> Table:
    """A table this program would not draw any more, for one a colleague keeps (as_left)."""
    left, right = MARKS[name]
    return Table(name, [WIDE], [[Cell([Par([Run('')])], '', EDGE, pad=(80, 140 + left, 80, 140 + right))]])


def as_left(table: Table, left: dict) -> Table:
    """A table whose rows a colleague changed, as they left it ({said, shape}, see Seen), each cell in the look of
    the nearest one this program would draw. Only for a new copy of the whole document (the Word file, the preview,
    a Doc uploaded again): in the Doc they changed it is never touched."""
    cols = max(len(row) for row in left['said'])
    widths = table.widths if cols == len(table.widths) else [WIDE // cols] * (cols - 1) + [WIDE - WIDE // cols * (cols - 1)]
    rows = []
    for r, row in enumerate(left['said']):
        like = [c for c in table.rows[0 if r == 0 else max(1, min(r, len(table.rows) - 1)) if len(table.rows) > 1 else 0]]
        rows.append([])
        for k, words_there in enumerate(row):
            if words_there is None:
                rows[-1].append(None)
                continue
            near = next((c for c in like[min(k, len(like) - 1)::-1] if c), None) or next(c for c in like if c)
            pars = []
            for n, text in enumerate(words_there or ['']):
                par = near.pars[min(n, len(near.pars) - 1)]
                look = next((x for x in par.runs if x.text.strip() and not x.back), par.runs[0])
                pars.append(par if par.text == text else replace(par, runs=[replace(look, text=text, back='', jump=False)]))
            down, across = left['shape'][r][k]
            rows[-1].append(replace(near, pars=pars, down=down, across=across))
        rows[-1] += [Cell([Par([Run('')])])] * (cols - len(row))
    return Table(table.name, widths, rows, {r: h for r, h in table.tall.items() if r < len(rows)})


# --- Word ---------------------------------------------------------------------------------------

CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
BOOKMARK = 'action_items'        # on the heading of the action items in the Word file; the Doc links to the heading


def to_docx(doc, tables: list):
    """The tables at the end of the Word document being built, a very low empty line between two (Word makes one table
    of two that touch)."""
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import RGBColor, Twips
    from docx.table import _Cell
    from md_to_docx import element, set_font, spacing
    aligned = {'CENTER': WD_ALIGN_PARAGRAPH.CENTER, 'END': WD_ALIGN_PARAGRAPH.RIGHT}

    def dress(cell, c: Cell, width: int, sides: tuple):
        pr = cell._element.get_or_add_tcPr()
        for tag in ('w:tcW', 'w:tcBorders', 'w:shd', 'w:tcMar'):
            for old in pr.findall(qn(tag)):
                pr.remove(old)
        pr.insert(0, element('w_tcW', w_type='dxa', w_w=width))
        borders = element('w_tcBorders')
        for side in ALL:
            on = c.edge and side in sides
            borders.append(element(f'w_{side}', w_val='single' if on else 'nil', w_color=c.edge if on else 'auto',
                                   w_sz=6 if on else 0, w_space=0))
        pr.append(borders)
        if c.fill:
            pr.append(element('w_shd', w_val='clear', w_color='auto', w_fill=c.fill))
        margins = element('w_tcMar')
        for side, value in zip(ALL, c.pad):
            margins.append(element(f'w_{side}', w_type='dxa', w_w=value))
        pr.append(margins)
        if c.middle:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

    def write(par, run: Run):
        r = par.add_run(CONTROL.sub('', run.text))   # Word cannot open a file that has one
        set_font(r, run.size, run.bold, RGBColor.from_string(run.ink))
        if run.back:
            r._element.get_or_add_rPr().append(element('w_shd', w_val='clear', w_color='auto', w_fill=run.back))
        if run.jump:
            r.font.underline = True
            link = element('w_hyperlink', w_anchor=BOOKMARK)
            par._p.remove(r._r)
            link.append(r._r)
            par._p.append(link)

    def fill(cell, c: Cell):
        for extra in cell.paragraphs[1:]:
            extra._element.getparent().remove(extra._element)
        for n, p in enumerate(c.pars):
            if n:
                par = cell.add_paragraph(style='List Bullet' if p.bullet else None)
            else:
                par = cell.paragraphs[0]
            if p.align in aligned:
                par.alignment = aligned[p.align]
            spacing(par, p.above, p.below, p.line)
            if p.bullet:
                par.paragraph_format.left_indent = Twips(250)
                par.paragraph_format.first_line_indent = Twips(-250)
            for run in p.runs:
                write(par, run)

    def gap():
        par = doc.add_paragraph()
        spacing(par, 0, 0, 240)
        set_font(par.add_run(' '), 4)

    above = [el.tag for el in doc.element.body if el.tag != qn('w:sectPr')]
    if tables and above and above[-1] == qn('w:tbl'):
        gap()                                        # the minutes have a table on top
    for t in tables:
        made = doc.add_table(rows=len(t.rows), cols=len(t.widths))
        made.autofit = False
        pr = made._element.tblPr
        wide = pr.find(qn('w:tblW'))
        if wide is None:
            wide = element('w_tblW')
            pr.insert(0, wide)
        wide.set(qn('w:type'), 'dxa')
        wide.set(qn('w:w'), str(sum(t.widths)))
        # Word puts a table's edge left of the margin by its first cell's padding: pushed back, every table lines up
        wide.addnext(element('w_tblInd', w_type='dxa', w_w=t.rows[0][0].pad[1]))
        for col, width in zip(made._element.tblGrid.findall(qn('w:gridCol')), t.widths):
            col.set(qn('w:w'), str(width))
        for r, row in enumerate(t.rows):
            for k, c in enumerate(row):
                if c is None:
                    continue
                cell = made.cell(r, k)
                if c.down > 1 or c.across > 1:
                    cell = cell.merge(made.cell(r + c.down - 1, k + c.across - 1))
                dress(cell, c, sum(t.widths[k:k + c.across]), c.sides)
                fill(cell, c)
                for low in range(1, c.down):         # a tall cell keeps its frame on every row it covers
                    sides = tuple(s for s in c.sides if s in ('left', 'right') or (s == 'bottom' and low == c.down - 1))
                    dress(_Cell(made._tbl.tr_lst[r + low].tc_lst[k], made), c, t.widths[k], sides)
        for r, least in t.tall.items():
            made._tbl.tr_lst[r].get_or_add_trPr().append(element('w_trHeight', w_val=least, w_hRule='atLeast'))
        if t is not tables[-1]:
            gap()


# --- the window's preview -------------------------------------------------------------------------

def to_html(tables: list) -> str:
    """The block for the window's own preview: marked as the window's, so reading the preview back never takes it
    for minutes (minutes_html.py), and on a white page of its own in the dark look too."""
    if not tables:
        return ''
    pt = lambda twips: f'{twips / 20:g}pt'          # noqa: E731
    out = ['<div class="points" data-ui="1" contenteditable="false">']
    for t in tables:
        out.append('<table>' + '<colgroup>' + ''.join(f'<col style="width:{w / WIDE:.2%}">' for w in t.widths)
                   + '</colgroup>')
        for r, row in enumerate(t.rows):
            low = f' style="height:{pt(t.tall[r])}"' if r in t.tall else ''
            out.append(f'<tr{low}>')
            for c in row:
                if c is None:
                    continue
                look = [f'padding:{" ".join(pt(c.pad[i]) for i in (0, 3, 2, 1))}',
                        f'vertical-align:{"middle" if c.middle else "top"}']
                look += [f'background:#{c.fill}'] if c.fill else []
                look += [f'border-{s}:1px solid #{c.edge}' for s in c.sides] if c.edge else []
                span = (f' colspan="{c.across}"' if c.across > 1 else '') + (f' rowspan="{c.down}"' if c.down > 1 else '')
                out.append(f'<td{span} style="{";".join(look)}">')
                for p in c.pars:
                    align = {'CENTER': 'center', 'END': 'right'}.get(p.align, 'left')
                    style = f'text-align:{align};margin:{pt(p.above)} 0 {pt(p.below)};line-height:{max(1.2, p.line / 240 * 1.17):.2f}'
                    if p.bullet:
                        style += ';padding-left:12.5pt;text-indent:-12.5pt'
                    out.append(f'<p style="{style}">' + ('<span class="dot">•</span>' if p.bullet else ''))
                    for run in p.runs:
                        look = f'font-size:{run.size:g}pt;color:#{run.ink}'
                        look += ';font-weight:700' if run.bold else ''
                        look += f';background:#{run.back}' if run.back else ''
                        text = run.text if run.text.strip(' ') else NB * len(run.text)     # a gap keeps its height
                        out.append(f'<span style="{look}">{html.escape(text)}</span>')
                    out.append('</p>')
                out.append('</td>')
            out.append('</tr>')
        out.append('</table>')
    return ''.join(out) + '</div>'


# --- a Doc people have open -----------------------------------------------------------------------

def u16(text: str) -> int:
    return len(text.encode('utf-16-le')) // 2


def rgb(code: str) -> dict:
    return {'color': {'rgbColor': {k: int(code[i:i + 2], 16) / 255 for k, i in (('red', 0), ('green', 2), ('blue', 4))}}}


def points_of(twips: float) -> dict:
    return {'magnitude': twips / 20, 'unit': 'PT'}


def cells_in(table: dict) -> list:
    """The table's rows as [(cell, rows it covers, columns it covers)], None for a cell another one covers."""
    rows, hidden = [], set()
    for r, row in enumerate(table.get('tableRows', [])):
        rows.append([])
        for k, cell in enumerate(row.get('tableCells', [])):
            look = cell.get('tableCellStyle', {})
            down, across = look.get('rowSpan', 1), look.get('columnSpan', 1)
            rows[-1].append(None if (r, k) in hidden else (cell, down, across))
            if (r, k) not in hidden:
                hidden |= {(r + a, k + b) for a in range(down) for b in range(across)} - {(r, k)}
    return rows


def ours(doc: dict) -> dict:
    """name -> (its place in the Doc's content, the table): the block's tables wherever they stand, told by their
    paddings (MARKS). Of two that carry one mark (somebody copied it) the first counts, the other is the minutes'."""
    named = {mark: name for name, mark in MARKS.items()}
    found: dict = {}
    for n, el in enumerate(doc.get('body', {}).get('content', [])):
        marks = []
        for cell, _, _ in [c for row in cells_in(el.get('table', {})) for c in row if c]:
            look = cell.get('tableCellStyle', {})
            pads = [(look.get(f'padding{side}') or {}).get('magnitude', 0) * 20 for side in ('Left', 'Right')]
            exact = all(abs(x - round(x)) < 0.1 for x in pads)
            marks.append(named.get(tuple(round(x) % 10 for x in pads)) if exact else None)
        best = max(MARKS, key=marks.count)
        if marks and best not in found and marks.count(best) * 2 >= len(marks):       # half of its cells are enough
            found[best] = (n, el)
    return found


@dataclass
class Seen:
    """One of the block's tables as the Doc has it."""
    start: int
    end: int
    above: tuple                 # (start, end, characters) of the paragraph above it: a low empty line, or what somebody
                                 # put there, a picture as one character
    cells: list                  # rows of cells: None (covered) or (start, end, characters, words) for each paragraph,
                                 # both as paragraph_words() has them
    shape: list

    @property
    def said(self) -> list:
        return [[None if c is None else [p[3] for p in c] for c in row] for row in self.cells]


def seen(doc: dict) -> dict:
    """name -> the table in the Doc (Seen), top to bottom."""
    content, found = doc.get('body', {}).get('content', []), {}
    for name, (n, el) in ours(doc).items():
        above, rows = content[n - 1] if n else {}, cells_in(el['table'])
        found[name] = Seen(
            el['startIndex'], el['endIndex'],
            (above.get('startIndex', 0), above.get('endIndex', 0), paragraph_words(above.get('paragraph', {}))[0]),
            [[c and [(p['startIndex'], p['endIndex'], *paragraph_words(p['paragraph']))
                     for p in c[0].get('content', []) if 'paragraph' in p] for c in row] for row in rows],
            [[c and [c[1], c[2]] for c in row] for row in rows])
    return found


def paragraph_words(par: dict) -> tuple:
    """(a paragraph's characters without its newline, a chip or a picture as one stand-in; the same as it reads, a chip
    by its name and a line break as a space)."""
    raw = said = ''
    for e in par.get('elements', []):
        text = e.get('textRun', {}).get('content', '')
        chip = next((v[k + 'Properties'] for k, v in e.items() if isinstance(v, dict) and k + 'Properties' in v), {})
        raw += text if 'textRun' in e else '\ufffc'
        said += text or next((chip[k] for k in ('name', 'title', 'displayText', 'email', 'uri') if chip.get(k)), '')
    raw, said = (x[:-1] if x.endswith('\n') else x for x in (raw, said))
    return raw, CONTROL.sub('', said.replace('\x0b', ' '))


def text_style(run: Run, heading: str) -> dict:
    style = {'bold': run.bold, 'italic': False, 'underline': run.jump, 'fontSize': {'magnitude': run.size, 'unit': 'PT'},
             'foregroundColor': rgb(run.ink), 'backgroundColor': rgb(run.back) if run.back else {}}
    if run.jump and heading:
        style['link'] = {'headingId': heading}
    return style


TEXT_FIELDS = 'bold,italic,underline,fontSize,foregroundColor,backgroundColor,link'
PAR_FIELDS = 'alignment,lineSpacing,spaceAbove,spaceBelow,indentStart,indentFirstLine'


def par_requests(par: Par, at: int, heading: str, plain_first: bool = True) -> list:
    """The look of one paragraph whose words are already at `at`."""
    end = at + u16(par.text)
    whole = {'startIndex': at, 'endIndex': end + 1}
    reqs = [{'deleteParagraphBullets': {'range': whole}}] if plain_first and not par.bullet else []
    if par.bullet:
        reqs.append({'createParagraphBullets': {'range': whole, 'bulletPreset': 'BULLET_DISC_CIRCLE_SQUARE'}})
    reqs.append({'updateParagraphStyle': {'range': whole, 'fields': PAR_FIELDS, 'paragraphStyle': {
        'alignment': par.align, 'lineSpacing': par.line / 2.4, 'spaceAbove': points_of(par.above),
        'spaceBelow': points_of(par.below), 'indentStart': points_of(250 if par.bullet else 0),
        'indentFirstLine': points_of(0)}}})
    for run in par.runs:
        if run.text:
            last = run is par.runs[-1]
            reqs.append({'updateTextStyle': {'range': {'startIndex': at, 'endIndex': at + u16(run.text) + last},
                                             'textStyle': text_style(run, heading), 'fields': TEXT_FIELDS}})
        at += u16(run.text)
    return reqs


def cell_requests(cell: Cell, at: int, heading: str) -> list:
    """The look of a cell whose words are already in it, its first character at `at`."""
    reqs = []
    for par in cell.pars:
        reqs += par_requests(par, at, heading)
        at += u16(par.text) + 1
    return reqs


def table_requests(t: Table, at: int, heading: str) -> tuple[list, int]:
    """The table put into the paragraph holding index `at`: (requests, the index right after the table). Google puts
    a newline at `at` and the table after it."""
    start, cols = at + 1, len(t.widths)
    reqs = [{'insertTable': {'rows': len(t.rows), 'columns': cols, 'location': {'index': at}}}]
    empty = lambda r, k: start + 3 + r * (1 + 2 * cols) + 2 * k       # noqa: E731  the cell's first index while all are empty
    texts = {(r, k): '\n'.join(p.text for p in c.pars) for r, row in enumerate(t.rows) for k, c in enumerate(row) if c}
    for (r, k), text in sorted(texts.items(), reverse=True):
        if text:
            reqs.append({'insertText': {'location': {'index': empty(r, k)}, 'text': text}})
    typed = 0
    spot = lambda r, k: {'tableStartLocation': {'index': start}, 'rowIndex': r, 'columnIndex': k}   # noqa: E731
    area = lambda r, k, c: {'tableCellLocation': spot(r, k), 'rowSpan': c.down, 'columnSpan': c.across}   # noqa: E731
    none = {'width': points_of(0), 'dashStyle': 'SOLID', 'color': {'color': {'rgbColor': {}}}}
    looks, merges = [], []
    # every border off first: one cell's border is its neighbour's too, so only the ones to show are sent after that
    looks.append({'updateTableCellStyle': {
        'tableRange': {'tableCellLocation': spot(0, 0), 'rowSpan': len(t.rows), 'columnSpan': cols},
        'tableCellStyle': {f'border{s.title()}': none for s in ALL}, 'fields': ','.join(f'border{s.title()}' for s in ALL)}})
    for r, row in enumerate(t.rows):
        for k, c in enumerate(row):
            if c is None:
                continue
            reqs += cell_requests(c, empty(r, k) + typed, heading)
            typed += u16(texts[r, k])
            style = {f'padding{s.title()}': points_of(v) for s, v in zip(ALL, c.pad)}
            style['contentAlignment'] = 'MIDDLE' if c.middle else 'TOP'
            style['backgroundColor'] = rgb(c.fill) if c.fill else {}
            for side in c.sides if c.edge else ():
                style[f'border{side.title()}'] = {'width': points_of(15), 'dashStyle': 'SOLID', 'color': rgb(c.edge)}
            if c.down > 1 or c.across > 1:
                merges.append({'mergeTableCells': {'tableRange': area(r, k, c)}})
            looks.append({'updateTableCellStyle': {'tableRange': area(r, k, c), 'tableCellStyle': style,
                                                   'fields': ','.join(style)}})
    for k, width in enumerate(t.widths):
        reqs.append({'updateTableColumnProperties': {
            'tableStartLocation': {'index': start}, 'columnIndices': [k], 'fields': 'widthType,width',
            'tableColumnProperties': {'widthType': 'FIXED_WIDTH', 'width': points_of(width)}}})
    for r, least in t.tall.items():
        reqs.append({'updateTableRowStyle': {'tableStartLocation': {'index': start}, 'rowIndices': [r],
                                             'tableRowStyle': {'minRowHeight': points_of(least)}, 'fields': 'minRowHeight'}})
    return reqs + merges + looks, start + 2 + len(t.rows) * (1 + 2 * cols) + typed


def low_line(at: int) -> list:
    """The paragraph at `at` as the very low empty line between two tables."""
    rng = {'startIndex': at, 'endIndex': at + 1}
    return [{'deleteParagraphBullets': {'range': rng}},
            {'updateParagraphStyle': {'range': rng, 'fields': 'namedStyleType,' + PAR_FIELDS, 'paragraphStyle': {
                'namedStyleType': 'NORMAL_TEXT', 'alignment': 'START', 'lineSpacing': 100, 'spaceAbove': points_of(0),
                'spaceBelow': points_of(0), 'indentStart': points_of(0), 'indentFirstLine': points_of(0)}}},
            {'updateTextStyle': {'range': rng, 'textStyle': {'fontSize': {'magnitude': 4, 'unit': 'PT'}},
                                 'fields': 'fontSize,bold,backgroundColor'}}]


def retype(par: Par, start: int, end: int, had: str, heading: str) -> list:
    """The paragraph at start..end (its newline is not in `had`) with other words: the smallest replacement, so a
    comment on the words that stay keeps its place, then the look of every run."""
    text = par.text
    p = shared(had, text)
    s = shared(had[p:][::-1], text[p:][::-1])
    reqs, at = [], start + u16(had[:p])
    if len(had) - s > p:
        reqs.append({'deleteContentRange': {'range': {'startIndex': at, 'endIndex': at + u16(had[p:len(had) - s])}}})
    if len(text) - s > p:
        reqs.append({'insertText': {'location': {'index': at}, 'text': text[p:len(text) - s]}})
    return reqs + par_requests(par, start, heading, plain_first=False)


def heading_of(doc: dict, lang: str) -> str:
    """The id of the action items' heading, for the 「＋N 件」 links."""
    for el in doc.get('body', {}).get('content', []):
        par = el.get('paragraph', {})
        style = par.get('paragraphStyle', {})
        if style.get('headingId') and paragraph_words(par)[1].strip().endswith(words(lang)['todo']):
            return style['headingId']
    return ''


def same(a: list, b: list) -> bool:
    """Two tables' words alike, whatever empty lines somebody left in them."""
    full = lambda said: [[c and ([p for p in c if p.strip()] or ['']) for c in row] for row in said]     # noqa: E731
    return full(a) == full(b)


def commented(doc: dict, there: dict, quotes: list) -> set:
    """The names of the block's tables that an open comment is on. A comment tells only the words it is on, not where:
    a name or a date that stands in the minutes as well is taken to be meant there."""
    mine = {t.start for t in there.values()}

    def said(content: list):
        for el in content:
            if 'paragraph' in el:
                yield paragraph_words(el['paragraph'])[1]
            elif 'table' in el and el.get('startIndex') not in mine:
                for row in el['table'].get('tableRows', []):
                    for cell in row.get('tableCells', []):
                        yield from said(cell.get('content', []))
    body = list(said(doc.get('body', {}).get('content', [])))
    asked = [[line.strip() for line in html.unescape(q).split('\n') if line.strip()] for q in quotes]
    has = lambda lines_there, q: all(any(x in y for y in lines_there) for x in q)                      # noqa: E731
    asked = [q for q in asked if q and not (em(''.join(q)) < 5 and has(body, q))]
    return {name for name, t in there.items() if any(has([w for row in t.said for c in row if c for w in c], q) for q in asked)}


def changes(doc: dict, tables: list, had: dict, there: dict, alone: list, quotes: list, lang: str) -> tuple[list, list]:
    """What to send so that the Doc's block reads like `tables`: (requests, names of tables that have to wait).
    `had`: name -> the words each table was last given; a table is touched only where those differ from what it should
    say now. `there`: name -> the table in the Doc (Seen). `alone`: tables a colleague changed the rows of, or deleted.
    A table that has to be drawn again waits while an open comment is on it."""
    heading, order = heading_of(doc, lang), [t.name for t in tables]
    noted = commented(doc, there, quotes)
    after = [el for el in doc.get('body', {}).get('content', [])
             if there and el.get('startIndex', 0) >= max(s.end for s in there.values())]
    ops, waiting = [], []            # (index, which table, requests), sent from the bottom up: what is sent moves only
                                     # what is below it, and of two tables put in at one place the lower goes first
    for n, t in enumerate(tables):
        old = there.get(t.name)
        if t.name in alone or (old and old.shape == t.shape and t.name in had and same(had[t.name], t.said)):
            continue
        if old and old.shape == t.shape:
            for r, row in enumerate(t.rows):
                for k, c in enumerate(row):
                    if c is not None and not (t.name in had and same([[had[t.name][r][k]]], [[t.said[r][k]]])):
                        ops.append((old.cells[r][k][0][0], n, new_words(c, old.cells[r][k], heading)))
            continue
        if old and t.name in noted:
            waiting.append(t.name)
            continue
        if old:                                      # the same place, another number of rows: drawn again
            at = old.above[1] - 1
            made, end = table_requests(t, at, heading)
            ops.append((at, n, [{'deleteContentRange': {'range': {'startIndex': old.start, 'endIndex': old.end}}}] + made
                        + [{'deleteContentRange': {'range': {'startIndex': end, 'endIndex': end + 1}}}]))
            continue
        below = next((there[x] for x in order[n + 1:] if x in there), None)
        if below:                                    # a new table above one that is there: into the line between them
            at = below.above[1] - 1
            made, end = table_requests(t, at, heading)
            ops.append((at, n, made + low_line(end)))
        elif after and 'paragraph' in after[0]:      # or as the last one, right above the first heading
            at = after[0]['startIndex']
            ops.append((at, n, table_requests(t, at, heading)[0] + low_line(at)))
        else:
            waiting.append(t.name)
    for name, old in there.items():
        if name in order or name in alone:
            continue
        if name in noted:
            waiting.append(name)
            continue
        ops.append((old.start, 0, [{'deleteContentRange': {'range': {'startIndex': old.start, 'endIndex': old.end}}}]
                    + ([] if old.above[2].strip() else
                       [{'deleteContentRange': {'range': {'startIndex': old.above[0], 'endIndex': old.above[1]}}}])))
    return [r for _, _, reqs in sorted(ops, key=lambda o: o[:2], reverse=True) for r in reqs], waiting


def new_words(cell: Cell, there: list, heading: str) -> list:
    """A cell's new words line by line, from the bottom up: a line that stays as it is is not touched, so a comment on
    it keeps its place, and an empty line somebody just made stays theirs."""
    old = [p for p in there if p[3].strip()] or there[:1]
    want = [p for p in cell.pars if p.text.strip()] or cell.pars[:1]
    steps = difflib.SequenceMatcher(None, [p[3] for p in old], [p.text for p in want], autojunk=False).get_opcodes()
    becomes = {old[i1 + n][0]: want[j1 + n] for _, i1, i2, j1, j2 in steps for n in range(min(i2 - i1, j2 - j1))}
    last, joined, reqs = there[-1], set(), []
    for tag, i1, i2, j1, j2 in reversed(steps):
        if tag == 'equal':
            continue
        n = min(i2 - i1, j2 - j1)
        if j2 - j1 > n:                              # more lines: under the one above them, or on top
            under = old[i1 + n - 1] if i1 + n else None
            at = under[1] - 1 if under else old[0][0]
            text = '\n'.join(p.text for p in want[j1 + n:j2])
            reqs.append({'insertText': {'location': {'index': at}, 'text': '\n' + text if under else text + '\n'}})
            at += 1 if under else 0
            for par in want[j1 + n:j2]:
                reqs += par_requests(par, at, heading)
                at += u16(par.text) + 1
        for p in reversed(old[i1 + n:i2]):
            up = next((x for x in reversed(there) if x[0] < p[0]), None) if p is last else None
            start, end = (up[1] - 1, p[1] - 1) if up else (p[0], p[1] - (p is last))
            if end > start:
                reqs.append({'deleteContentRange': {'range': {'startIndex': start, 'endIndex': end}}})
            if up:                                   # the end of a cell cannot go: the line above ends there now, and
                last = up                            # is given its own look back
                par = becomes.get(up[0])
                if par and par.text == up[2]:
                    reqs += par_requests(par, up[0], heading)
                joined.add(up[0])
        for (start, end, raw, _), par in reversed(list(zip(old[i1:i1 + n], want[j1:j1 + n]))):
            reqs += retype(par, start, end, raw, heading) + (par_requests(par, start, heading) if start in joined else [])
    return reqs
