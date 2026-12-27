"""The key points on top of the minutes (會議重點): what the meeting came to, what was agreed, what is still open and
who does what by when, read in ten seconds before the full text (Vin 2026-12-25).

make() has the AI pick them from the finished minutes. Every item names the lines it comes from; this program checks
the numbers, dates and names against those lines, and a second run of the AI checks the meaning, since shortening a
sentence is where it goes wrong ("start with part of it" became "finish it"). An item that does not hold is put right
or left out, an action item falls back to its own words in the minutes, and minutes without key points still go out.

They are kept beside the minutes (<minutes>.md.points.json) and drawn by key_points_view.py. When the minutes change:
  follow()     a new owner, and dates, figures and words an item takes from its line as they stand there, go in at
               once; whatever takes judgement is left to the AI
  ask_again()  the AI changes only the items the edit touched (minutes_app.py, in the background, once nobody has
               typed for a moment)
  settle()     when it does not answer, the block says word for word what is sure, and leaves out the rest until it has
What colleagues change in the block itself (heard) is kept on the item they changed (`hand`: what stood there, what
they typed) and printed until the minutes change that very thing; a line they added or deleted stays that way.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import doc_sync  # noqa: E402
import key_points_view as view  # noqa: E402

VERSION = 1
BLANK, GAP = '[__]', '＿＿'       # a fact still missing: the block shows a line, the red one stays in the minutes below
MOST = {'numbers': 3, 'decisions': 5, 'open': 3}
ITEMS = ('headline', 'numbers', 'figure', 'decisions', 'open', 'todo')
LISTS = ('numbers', 'decisions', 'open', 'todo')
SECTION = {'agreed': re.compile(r'共識|決議|Agreements|Decisions', re.I),
           'todo': re.compile(r'行動方案|待辦|Action Items', re.I)}
LIKE = {'agreed': re.compile(r'結論|決定|定案|已決|(?:確認|確定)事項|\b(?:Agreed|Decided)\b|Conclusions?|Resolutions?|Outcomes?', re.I),    # renamed
        'todo': re.compile(r'行動項目|後續|追蹤|分工|工作項目|下一步|\bActions?\b|To-?do|Next Steps?|Follow-?ups?', re.I)}
# agreed? A title that says no: 未決議事項, 待確認事項
NOT_YET = re.compile(r'[尚仍還][未沒]|未(?:決|定|確|達|談|討|有?共識)|沒有?(?:共識|結論|決定|定案|談)|再(?:議|討論|評估)|'
                     r'(?<![接招期對款看虧])待(?:決|定|確|議|討|評|釐|再|補|商|研|協|解|回)|'
                     r'\bOpen (?:Issues?|Items?|Points?|Questions?|Topics?)\b|\bPending\b|\bUndecided\b|\bUnresolved\b|'
                     r'\bNot (?:Yet|Agreed|Decided|Settled)\b|\bTo Be (?:Decided|Confirmed|Discussed)\b', re.I)
# a title that says yes and nothing else
FOR_SURE = re.compile(r'(?=.*(?:共識|決議|決定|結論|定案|議定|已經?(?:決|達成|確認|確定)|agree|decision|decided|conclusion|resolution|outcome))'
                      r'(?:共識|決議|決定|結論|定案|議定|已經?(?:決|達成|確認|確定|議定)|達成|初步|會議|本次|主要|重要|重點|共同|最終|最後|'
                      r'正式|雙方|事項|項目|內容|摘要|[與及和的之、/／＆&,:：（）()\s]|\b(?:agree(?:d|ments?)|decisions?|decided|'
                      r'conclusions?|resolutions?|outcomes?|key|main|initial|preliminary|final|meeting|joint|items?|points?|made|'
                      r'reached|summary|and|of|the|what|we|was)\b)+', re.I)
# still to be done? A title that says no of everything under it
OVER = re.compile(r'(?:[上前](?:一?次|回|週)的?)?(?:皆|均|都|全部|全數)?已經?(?:全部|全數)?(?:取消|完成|解決|結案|處理|執行|關閉|作廢|中止|終止|結束|做完|'
                  r'辦[理完妥畢])的?(?:行動|待辦|追蹤|工作)?(?:事項|項目|工作|任務|方案|部分|清單)?|不(?:再|用|需|必|予|須)?(?:做|處理|執行|辦)了?|[無毋][需須]處理|'
                  r'(?:already |all )?(?:done|completed|closed|cancell?ed|resolved|finished|dropped)'
                  r'(?: (?:action )?(?:items?|actions?|tasks?|work))?'
                  r'(?: (?:(?:this|last|past) (?:week|month|quarter|sprint)|today|yesterday|so far|to date))?', re.I)
# and one that may say so, or only of some of it (已完成與未完成, 上次會議追蹤): that is for the AI to judge
ENDS = r'(?=的?(?:事項|項目|工作|任務|方案|部分|清單|行動|待辦|追蹤)|[\W\d與和及]|$)'
DOUBT = re.compile(rf'(?<![待未沒應需須要前先計定期速快尚])(?<!沒有)(?:(?:完成|結案|取消|作廢|中止|終止|關閉|解決|做完|辦[完妥畢]){ENDS}|'
                   r'(?:做|辦理?|處理|執行)(?:好|完畢))|已|擱置|暫緩|暫停|延後|不(?:再|用|需|必|予|須)?(?:做|處理|執行|辦)|[無毋][需須]|免[辦做]|完成了|'
                   r'^(?!.*(?:未|尚|待(?!辦)|[延接繼]續|\b(?:open|unfinished|outstanding|remaining)\b)).*'
                   r'(?:[上前](?:一?次|回|週(?!末))|\b(?:previous|last|earlier)\b)|'
                   r'(?<!be )(?<!not )(?<!to )(?<!get )\b(?:done|completed|cancell?ed|resolved|finished|dropped|deferred|postponed|parked|'
                   r'shipped|delivered|achieved|accomplish(?:ed|ments?)|abandoned|withdrawn|skipped|paused|obsolete|on hold|'
                   r'no longer|not needed|(?:complete|closed)(?=\W*$|\W*[/&,:;()–-]|\W+(?:items?|issues?|points?|actions?|tasks?|work|'
                   r'and|or|by|in|on|since|this|last|today|so|to|from)\b))\b', re.I)
NUMBERED = re.compile(r'第?(?:[一二三四五六七八九十]{1,3}|\d{1,2}(?:\.\d{1,2})*|[A-Za-z]|[IVX]{1,4})[、.．:：)）](?!\d)\s*|'
                      r'[（(](?:[一二三四五六七八九十]{1,3}|\d{1,2}|[A-Za-z]|[IVX]{1,4})[)）]\s*|\d{1,2}(?:\.\d{1,2})+\s+')
COLUMN = {'owner': re.compile(r'負責|承辦|執行(?:者|人|單位)|主責|窗口|Owner|\bWho\b|Assign|Responsible|\bPIC\b', re.I),
          'raised': re.compile(r'(?:提出|建立|登記|更新|回報|會議|開始|起始).*[日時]|'          # a date, but not by when
                               r'\b(?:Created|Raised|Opened|Updated|Reported|Added|Started?)\b(?: (?:on|at|date|time))?$', re.I),
          'when': re.compile(r'期限|時間|時程|日期|日程|截止|完成日|Deadline|\bDue\b|\bWhen\b|\bDate\b', re.I),
          'number': re.compile(r'(?:編號|項次|序號|No\.?|#|\d*)$', re.I),
          'title': re.compile(r'事項|項目|工作|任務|待辦|行動|內容|Action|Item|Task|What', re.I)}
SPEAKER = re.compile(r'(?:講者|Speaker)\s*[A-Z0-9]{1,2}$')


# --- the file beside the minutes ----------------------------------------------------------------

def path_of(md_path: Path) -> Path:
    return md_path.with_name(md_path.name + '.points.json')


def read(md_path: Path) -> dict:
    try:
        data = json.loads(path_of(md_path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get('v') != VERSION or not isinstance(data.get('headline'), dict):
        return {}
    data = {'lang': 'zh-TW', 'met': '', 'date': '', 'figure': None, 'key': '', 'minutes': '', 'tries': 0,
            'quiet': False, **{k: [] for k in (*LISTS, 'ask', 'earlier')}, **{k: {} for k in ('hand', 'theirs')}, **data}
    whole = all('id' in i and isinstance(i.get('from'), list) for _, i in every_item(data))
    return data if whole else {}


def write(md_path: Path, data: dict):
    data['people'] = view.places(data)               # each name keeps its colour from now on
    path = path_of(md_path)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(path)


def safely(work, log=lambda words: print(words, file=sys.stderr), otherwise=None):
    """The key points are an extra: what goes wrong with them is written down, and the minutes go on without them."""
    try:
        return work()
    except Exception as err:
        log(f'key points: {err.__class__.__name__}: {err}')
        return otherwise


def key(md: str) -> str:
    return hashlib.sha256(' '.join(md.split()).encode('utf-8')).hexdigest()[:16]


def number(data: dict) -> dict:
    """Every item has an id of its own, for good: what a line of the block is of is told by it."""
    for _, item in every_item(data):
        if 'id' not in item:
            data['n'] = item['id'] = data.get('n', 0) + 1
    return data


def every_item(data: dict) -> list:
    """(kind, item) of everything the block says."""
    return [('headline', data['headline'])] + ([('figure', data['figure'])] if data.get('figure') else []) \
        + [(name, i) for name in LISTS for i in data[name]]


def copy(value):
    return json.loads(json.dumps(value))


def clean(words: str) -> str:
    return ' '.join((words or '').replace(view.NB, ' ').split())


def likeness(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


# --- the minutes as lines ------------------------------------------------------------------------

@dataclass
class Line:
    text: str                    # its words; a table row as its cells side by side, without its number
    kind: str = ''               # 'todo' an action item's row, 'agreed' a line under the agreements, 'head' a heading
    under: str = ''              # the section it stands in, by its heading
    title: str = ''              # of an action item: what is to be done, as the minutes call it
    owner: str | None = None     # of an action item: who, as the minutes write it; None when no column says so
    rest: str = ''               # of an action item: the row without that cell
    part: str = ''               # the smaller title right above it, inside its section
    due: str | None = None       # of an action item: what the column for its date says; None when there is none
    doubt: bool = False          # of an action item: its titles may say that nobody has to do it any more


def columns_of(cells: list) -> dict:
    """What each column of a table is by its title: owner, when, title and so on (COLUMN) -> its place."""
    found: dict = {}
    for n, name in enumerate(cells):
        kind = next((k for k, rule in COLUMN.items() if (rule.match if k == 'number' else rule.search)(name)), '')
        if kind:
            found.setdefault(kind, n)
    return found


def lines_of(md: str) -> list:
    """The minutes line by line, a table row as one line, the way the AI is shown them. The action items are the rows
    under 「行動方案」; under another heading like it when somebody renamed it, or the last table that says who does what.
    The agreements go by their heading the same way. What a heading calls undecided, or done, is neither."""
    blocks = doc_sync.parse(md)[1]
    rows, places, heads, sub = {}, {}, [''], ''      # places: of every table and line, (its section, the title right above)
    for n, b in enumerate(blocks):
        if b.kind.startswith('h') and doc_sync.norm(b.plain):
            sub = doc_sync.norm(b.plain)
            if b.kind in ('h1', 'h2'):
                heads.append(sub)
        elif b.kind == 'cell':
            rows.setdefault(b.table, {}).setdefault(b.row, []).append(b.plain.strip())
            places.setdefault(('table', b.table), (heads[-1], sub))
        places[n] = (heads[-1], sub)

    def named(kind: str):
        """Whether a section is this one, going by its heading and by a title inside it."""
        no = over if kind == 'todo' else NOT_YET.search
        yes = lambda rule, head: bool(rule.search(head)) and not no(head)                         # noqa: E731
        rule = SECTION[kind] if any(yes(SECTION[kind], head) for head in heads) else LIKE[kind]
        return lambda place: yes(rule, place[0]) and not no(place[1])
    agreed, to_do = named('agreed'), named('todo')
    todo = {t for t in rows if to_do(places['table', t])}
    if not todo and not any(SECTION['todo'].search(head) for head in heads):
        todo = set([t for t, r in rows.items() if {'owner', 'title'} <= set(columns_of(r.get(0, [])))
                    and not any(over(x) for x in places['table', t])][-1:])

    def row_line(table: int, row: int) -> Line | None:
        cells, (under, part) = rows[table][row], places['table', table]
        columns = columns_of(rows[table].get(0, []))
        skip = 0 if len(cells) > 2 and re.fullmatch(r'\d*', cells[0]) else -1
        body = [(n, x) for n, x in enumerate(cells) if n != skip]
        text = '｜'.join(x for _, x in body)
        if not any(x for _, x in body):
            return None                              # a row nobody filled in
        if row == 0:
            return Line(text, 'head', under)
        if table not in todo:
            return Line(text, 'agreed' if agreed(places['table', table]) else '', under, part=part)
        said = [x for n, x in body if x and n not in map(columns.get, ('owner', 'raised', 'when'))]
        title = cells[columns['title']] if columns.get('title', len(cells)) < len(cells) else ''
        owner, due = columns.get('owner', len(cells)), columns.get('when', len(cells))
        return Line(text, 'todo', under, title or (said or [''])[0], cells[owner] if owner < len(cells) else None,
                    '｜'.join(x for n, x in body if n != owner), part, cells[due] if due < len(cells) else None,
                    any(map(DOUBT.search, (under, part))))

    out, seen = [], set()
    for n, b in enumerate(blocks):
        if b.kind == 'cell':
            if (b.table, b.row) not in seen:
                seen.add((b.table, b.row))
                out.append(row_line(b.table, b.row))
            continue
        text = doc_sync.norm(b.plain)
        if not text:
            continue
        kind = 'head' if b.kind.startswith('h') else 'agreed' if agreed(places[n]) else ''
        out.append(Line(text, kind, places[n][0], part=places[n][1]))
    return [line for line in out if line]


def over(title: str) -> bool:
    """A title that says of everything under it that nobody has to do it any more: 已完成事項, 行動方案（已取消）, Closed."""
    title, inside = unnumbered(title), re.compile('[（(]([^（(）)]*)[）)]')
    return any(OVER.fullmatch(x.strip(' :：')) for x in (inside.sub('', title), *inside.findall(title)))


def unnumbered(title: str) -> str:
    """四、初步共識 as 初步共識: the sections are counted anew whenever one is put in."""
    return title[m.end():] if (m := NUMBERED.match(title)) else title


def titles(line: Line) -> tuple:
    """The titles it stands under, its section's and the smaller one right above it."""
    return unnumbered(line.under), unnumbered(line.part)


def agreed_for_sure(line: Line) -> bool:
    """Its titles say that it is agreed and nothing else. There is no end to the ways of saying that something is not
    (雙方意見整理, Points for the board), so any other title is for the AI to judge."""
    return all(FOR_SURE.fullmatch(x) for x in titles(line))


def tells(was: Line, line: Line) -> bool:
    """Its new titles say something else about how far it is than the old ones."""
    rules = {'open': NOT_YET, 'agreed': SECTION['agreed'], 'agreed, renamed': LIKE['agreed'], 'over': DOUBT}
    far = lambda x: {next((name for name, rule in rules.items() if rule.search(t)), '')[:6] for t in titles(x)} - {''}      # noqa: E731
    return far(was) != far(line)


def numbered(lines: list) -> str:
    return '\n'.join(f'[{n}] {"## " if x.kind == "head" else ""}{x.text}' for n, x in enumerate(lines, 1)) + '\n'


def owners(cell: str | None) -> list:
    """The people in an action item's owner cell, as the minutes write them."""
    cell, had = cell or '', None
    while cell != had:                               # one bracket inside another, as a company calendar writes names
        had, cell = cell, re.sub(r'[（(][^（(）)]*[）)]', '', cell)
    return list(dict.fromkeys(n for n in view.each_name(cell) if BLANK not in n))


# --- dates and figures, written one way ----------------------------------------------------------

MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November',
          'December')
MONTH = (r'\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|'
         r'Nov(?:ember)?|Dec(?:ember)?)\b')
WEEK = r'(?:週|周|星期|禮拜)'
DAY = r'(?:Mon|Tues?|Wed(?:nes)?|Thu(?:rs)?|Fri|Sat(?:ur)?|Sun)(?:day)?\b'
WEEKDAY = re.compile(rf'{WEEK}[一二三四五六日天]|\b{DAY}')
AND = r'\s*[、~～\-–及和與至到]\s*'
MORE_DAYS = AND + r'\d{1,2}(?![\d/.:%])'
SPOKEN = '一二三四五六七八九十元'       # the figures of 三月, 十月十五日 and 元月
SPOKEN_MONTH, SPOKEN_DAY = '十[一二]|[一二三四五六七八九十元]', '[二三]?十[一二三四五六七八九]?|[一二三四五六七八九]'
YEAR = re.compile(rf'(?<![\d.,])((?:19|20)\d\d|1[01]\d)\s*年|(?<![\d.,])(20\d\d)\s*(?:[/-]\s*\d{{1,2}}(?!\d)|\.\s*\d{{1,2}}\.\s*\d)|'
                  rf'{MONTH}\.?(?:\s+\d{{1,2}}(?:st|nd|rd|th)?)?,?\s+(20\d\d)\b')
SIGN = re.compile(r'(?<![0-9A-Za-z])[-−–+±<>＜＞≤≥≦≧≠$＄€£¥](?=\s?\d)|[?？]')


def month_of(name: str) -> int:
    return next(n for n, month in enumerate(MONTHS, 1) if month[:3] == name[:3])


def spoken(words: str) -> int:
    """十二 as 12, 元 (of 元月) as 1."""
    tens, ten, ones = words.replace('元', '一').rpartition('十')
    figure = lambda c, none: '一二三四五六七八九'.index(c) + 1 if c else none                       # noqa: E731
    return figure(tens, 1) * 10 + figure(ones, 0) if ten else figure(ones, 0)


def one_way(text: str) -> str:
    """Dates and figures as they can be compared: 2026 年 10 月 14 日（三）, 2026/10/14, 十月十四日, October 14 and 10/14
    are all 10/14, 10/14、15 兩天 is 10/14 and 10/15, 1、2 月 is 1 月 and 2 月, 2,351 and ２３５１ are 2351."""
    text = text.translate(str.maketrans('０１２３４５６７８９／．％：', '0123456789/.%:'))
    text = re.sub(rf'(?<![{SPOKEN}第週周期拜])({SPOKEN_MONTH})月(?:({SPOKEN_DAY})(?=[日號]))?',
                  lambda m: f'{spoken(m[1])} 月' + (f' {spoken(m[2])} ' if m[2] else ''), text)
    text = re.sub(rf'(?<![{SPOKEN}第週周期拜])({SPOKEN_MONTH})(?={AND}\d{{1,2}} 月)', lambda m: str(spoken(m[1])), text)
    text = re.sub(r'(?<=\d)[,，](?=\d{3}(?!\d))', '', text)
    text = re.sub(r'(?<!\d)\d{2,4}\s*年\s*(?=\d{1,2}\s*月\s*\d)', '', text)
    text = re.sub(r'(?<![\d/.-])20\d\d\s*([/.-])\s*(\d{1,2})\s*\1\s*(\d{1,2})(?!\d)', r'\2/\3', text)
    each = lambda month, days: '、'.join(f'{month}/{d}' for d in re.findall(r'\d+', days))     # noqa: E731
    text = re.sub(rf'(?<!\d)(\d{{1,2}})\s*月\s*(\d{{1,2}}(?:{MORE_DAYS})*)\s*[日號]', lambda m: each(m[1], m[2]), text)
    text = re.sub(MONTH + r'\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?![\d:%])(?:,?\s+20\d\d)?', lambda m: f'{month_of(m[1])}/{m[2]}', text)
    text = re.sub(r'(?<![\d/.:])(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?' + MONTH + r'\.?(?:,?\s+20\d\d)?',
                  lambda m: f'{month_of(m[2])}/{m[1]}', text)
    text = re.sub(rf'(?<![\d/])(\d{{1,2}})/(\d{{1,2}}(?:{MORE_DAYS})+)(?=\s*(?:[日號前起後內]|[兩二三四五這]?\s*天|[，。；、,;）)\]]|$))',
                  lambda m: each(m[1], m[2]), text)
    text = re.sub(rf'(\d{{1,2}}/\d{{1,2}})\s*(?:[（(]\s*{WEEK}?\s*[一二三四五六日天]\s*[）)]|{WEEK}[一二三四五六日天]|'
                  r'[（(]\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\.?\s*[）)])', r'\1 ', text)
    text = re.sub(rf'(?<![\d/.])(\d{{1,2}}(?:{AND}\d{{1,2}})+)\s*月(?!\s*\d)',
                  lambda m: '、'.join(f'{n} 月' for n in re.findall(r'\d+', m[1])), text)
    return re.sub(r'(?<![\d.:])0+(?=\d)', '', text)


def figures(text: str) -> list:
    """Every date and figure in the text: [(kind, value)], a kind being 'date', 'month', 'day', 'time' or 'n'."""
    out = []
    for m in re.finditer(r'(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])|(\d{1,2}:\d{2})|(\d+(?:\.\d+)?)(\s*月|\s*[日號])?', one_way(text)):
        if m[1] and 0 < int(m[1]) <= 12 and 0 < int(m[2]) <= 31:
            out.append(('date', m[0]))
        elif m[4]:
            out.append(('month' if '月' in (m[5] or '') else 'day' if m[5] else 'n', f'{float(m[4]):.10g}'))
        else:
            out.append(('time' if m[3] else 'n', m[0]))
    return out


def years(text: str) -> list:
    """The years of the dates in the text; 115 年 is 2026."""
    return [n if (n := int(m[1] or m[2] or m[4])) > 1000 else n + 1911 for m in YEAR.finditer(text)]


def passed_over(text: str) -> tuple:
    """What a date or a figure loses when it is written one way though it matters: its year, a sign in front of it. And
    whether the line asks."""
    return years(text), SIGN.findall(text)


def holds(text: str, source: str, near: set = frozenset()) -> bool:
    """Every figure the text has is in the lines it comes from, a date as a date and a number as a number: the 10 of
    10/7 is no 10 件. `near`: the dates words like 「明天」 stand for there."""
    if years(source) and set(years(text)) - set(years(source)):
        return False
    have: dict = {k: set() for k in ('date', 'month', 'day', 'time', 'n')}
    for kind, value in figures(source):
        have[kind].add(value)
        if kind == 'date':
            month, day = value.split('/')
            have['month'].add(month)
            have['day'].add(day)
    have['date'] |= set(near)
    return all(value in have[kind] for kind, value in figures(text))


# 每週一次, 一週三天 and 每週五篇 name no day of the week; 每週一回報進度 does
OFTEN, ONCE = r'每個一二兩三四五六七八九十\d', r'次|趟|回(?!\w)|個(?![案人別])'
SO_MANY = ONCE + r'|天|場(?![勘地])|篇|支(?![付援持])|則|件|張(?!貼)|份|頁|小時|堂|節(?!目)|位'


def dates_near(source: str, met: str) -> set:
    """The dates that 今天, 後天, 本週五, next Friday or a mere 17 日 in the source stand for, going by the day of the meeting."""
    try:
        day = date.fromisoformat(met)
    except (TypeError, ValueError):
        return set()
    text, found = source.lower(), []
    found += [day + timedelta(n) for n, words in enumerate((r'今[天日晚早]|本日|當[天日]|\btoday|\btonight', r'明[天日早晚]|\btomorrow', '後天'))
              if re.search(words, text)]
    monday = day - timedelta(day.weekday())
    named = [(m[1], '一二三四五六日天'.index(m[2]) % 7 if m[2] != '天' else 6) for m in
             re.finditer(rf'(?<![{OFTEN}])(本|這|下下|下)?\s*個?{WEEK}([一二三四五六日天])(?!{ONCE})', text)]
    named += [(m[1], ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun').index(m[2])) for m in
              re.finditer(r'(?:\b(this|next)\s+)?\b(mon|tue|wed|thu|fri|sat|sun)(?:s|nes|rs|ur)?(?:day)?\b', text)]
    for which, n in named:
        weeks = {'本': [0], '這': [0], 'this': [0], '下': [1], 'next': [0, 1], '下下': [2]}.get(which, [0, 1])
        found += [then for w in weeks if (then := monday + timedelta(7 * w + n)) >= day or which]
    first, later = day.replace(day=1), re.search(r'下個?月|\bnext month', text)
    for m in re.finditer(r'(?<![\d/.:])([1-9]|[12]\d|3[01])\s*(?:[日號]|(?:st|nd|rd|th)\b)(?!\s*[以之]?內)', one_way(text)):
        months = [first] + ([(first + timedelta(31)).replace(day=1)] if later or int(m[1]) < day.day else [])
        found += [then for month in months if (then := month + timedelta(int(m[1]) - 1)).day == int(m[1])]
    return {f'{d.month}/{d.day}' for d in found}


DAY_OF = re.compile(r'(?:會議|開會)?(?:日期|時間)(?:\s*[與及和、/／]?\s*(?:日期|時間))?\s*[:：｜]|'
                    r'(?:meeting )?(?:date|time|when)(?: (?:and|&) time)?\s*[:：｜]', re.I)


def meeting_day(lines: list, met: str) -> tuple:
    """(the day of the meeting, the line that gives it) as the minutes themselves have it at their top: 2026-10-07 for
    會議日期：2026 年 10 月 7 日（星期三）, without a year the one nearest to `met`; ('', '') when they do not say."""
    for text in (x.text for x in lines[:20] if DAY_OF.match(x.text)):
        day = next((value.split('/') for kind, value in figures(text) if kind == 'date'), None)
        try:
            near = date.fromisoformat(met) if met else None
            days = [date(year, int(day[0]), int(day[1]))
                    for year in years(text)[:1] or ([near.year + n for n in (-1, 0, 1)] if near else [])]
            return min(days, key=lambda d: abs(d - near) if near else 0).isoformat(), text
        except (TypeError, ValueError):
            continue
    return '', ''


TIME = re.compile(rf'(?<![\d/])\d{{1,2}}/\d{{1,2}}(?![\d/])|\d{{1,2}}\s*月(?:初|中旬|中|底|上旬|下旬)?|(?:本|這|下下|下)個?{WEEK}[一二三四五六日天末]?|'
                  rf'(?:\d+|[一二兩三四五六七八九十]+)\s*(?:個?工作[天日]|個?{WEEK}|個月|天|日)內|'
                  rf'每個?{WEEK}[一二三四五六日天](?!{SO_MANY})|(?<![{OFTEN}]){WEEK}[一二三四五六日天](?!{ONCE})|'
                  r'(?:本|這|下)個?月(?:初|中|底)?|今[天日]|明[天日]|後天|[月年][底初]|會後|'
                  r'(?<![\d/.:])\d{1,2}\s*[日號](?=[^，。；、｜]{0,8}前)|'
                  r'\bQ[1-4]\b|第\s*[一二三四1-4]\s*季|(?:元旦|春節|過年|農曆年|清明|端午|中秋|國慶|聖誕節?)[前後]|'
                  # 「we may」 and 「May we」 are no month
                  rf'(?:early |mid-?|late |end of )?(?-i:(?!(?<![\w,] )May\s+(?!and\b|or\b|to\b)[a-z]){MONTH})|'
                  r'(?:this|next) (?:week|month|\w+day)|\btomorrow\b|\btoday\b', re.I)


def times(text: str) -> list:
    """What the text says about time, in its own words, each once."""
    return list(dict.fromkeys(re.sub(r'\s+', ' ', m[0]) for m in TIME.finditer(one_way(text))))


# 10/14 前, 3 天內, 期限：10/14, by May 5; not 10/14 前往客戶端, 10/14 前的訂單 or 11/8 前三天
SOME_DAYS = r'(?:\d+|[一二兩三四五六七八九十]+)\s*個?(?:天|日|週|周|星期|禮拜|月|年|小時|工作[天日])'
DUE = re.compile(rf'(?:{TIME.pattern})(?:(?<=內)(?![可能皆都均的已未不])|\s*(?:以|之)?前(?![往後台端置期半的一兩幾夕晚]|\s*{SOME_DAYS})|'
                 rf'\s*(?:截止|到期)(?!\w))|'
                 rf'(?:期限|時程|截止(?:日期?)?|最遲|最晚)\s*[:：為是在於]?\s*(?:{TIME.pattern})|'
                 rf'(?P<en>\b(?:by|due|before|no later than|deadline)\b)[:,]?\s+(?:on\s+)?(?:{TIME.pattern})', re.I)
CLAUSE = re.compile(r'[｜，,。；;：:、！!？?（(]|\.\s')
# what may stand before them in their clause: 請於 10/14 前
LEAD = re.compile(r'\s*(?:(?:請|需|須|必須|要|應|並|且|再|先|則|預計|預定|希望|盡量|儘量|務必|最[晚遲慢]|在|於)\s*)*')
# and in English what makes them somebody else's: customers who signed up by May 5, orders placed before May 5, two days before May 5
ASIDE = re.compile(r'\b(?:who|whose|that|which|where|when|if|until|after|since)\b|'
                   r'\b(?:\w+ed|made|sent|sold|paid|bought|given|taken|written|days?|weeks?|months?|hours?)(?: (?:up|in|on|off|out))?\s*$', re.I)


def by_when(text: str) -> bool:
    """The words beside a time in it say by when: 10/14 前寄出, 3 天內, 期限：10/14, by May 5. Where a clause begins with
    them: further in they may be about something else (整理 10/14 前報名的名單)."""
    before = lambda m: CLAUSE.split(text[:m.start()])[-1]                                       # noqa: E731
    return any(not before(m).strip() if m['en'] and m['en'].lower() in ('due', 'deadline') else
               not ASIDE.search(before(m)) if m['en'] else LEAD.fullmatch(before(m)) for m in DUE.finditer(text))


DATE = rf'(?<!\d)\d{{1,2}}(?:/\d{{1,2}}(?!\d)|\s*月\s*\d{{1,2}}\s*[日號])|{MONTH}\s+\d{{1,2}}(?:st|nd|rd|th)?(?!\d)'
BESIDE = re.compile(rf'({DATE})\s*(?:[（(]\s*(?:{WEEK}?\s*[一二三四五六日天]|{DAY}\.?)\s*[）)]|{WEEK}[一二三四五六日天](?!{AND}|{ONCE}))')
BEFORE = re.compile(rf'(?<!this )(?<!This )(?<!next )(?<!Next )\b{DAY},?\s+(?={DATE})')


def tidy(value, limit: float = 80) -> str:
    """One line as the block prints it: no Markdown, no full stop at the end, a missing fact as a line to fill in, and
    no wider than `limit` Chinese characters (an English word is never cut in two). A date goes without its day of the
    week, which would stay behind when the date moves."""
    text = value if isinstance(value, (str, int, float)) and value is not True else ''
    text = re.sub(r'\s+', ' ', str(text).replace('**', '').replace(BLANK, GAP)).strip()
    apart = lambda m: m[1] + ' ' * bool(m[1][-1].isdigit() and re.match('[\u3400-\u9fff]', m.string[m.end():]))       # noqa: E731
    text = BEFORE.sub('', BESIDE.sub(apart, text))
    if view.em(text) > limit:
        end = next(n for n in range(len(text), 0, -1) if n == 1 or view.em(text[:n]) <= limit)
        inside = re.fullmatch(r"[\w'’-]{2}", text[end - 1:end + 1], re.A)
        text = text[:end].rsplit(' ', 1)[0] if inside else text[:end]
    return text.rstrip('。.；;，,、 ')


def as_number(value) -> float | None:
    try:
        n = float(str(value).replace(',', '').strip())
    except ValueError:
        return None
    return int(n) if n.is_integer() else n


# --- what has to hold ----------------------------------------------------------------------------

def lines_for(item: dict, count: int) -> list:
    """The line numbers an item names, however the AI wrote them, as indexes; only those the minutes have."""
    named = re.findall(r'\d+', json.dumps(item.get('from'))) if item.get('from') is not None else []
    return list(dict.fromkeys(int(n) - 1 for n in named if 0 < int(n) <= count))


def names(value) -> list:
    """People as the AI wrote them, a list or one string."""
    said = value if isinstance(value, list) else [value]
    return [n for x in said if isinstance(x, str) for w in view.each_name(x) if (n := tidy(w, 20))]


def due(line: Line) -> str | None:
    """By when an action item is to be done, as far as its row says so outright: what the column for it has, or the one
    time in the row when the words beside it say by when. '' when it gives none. None when the time may be something
    else's (整理 9 月訂單報表) or there are several: which one is meant is not for this program to say."""
    said = tidy(line.due, 99) if line.due else ''
    if re.search(r'\w', said) and GAP not in said:
        when = times(said) if not re.search(rf'前\s*{SOME_DAYS}', said) else []       # 11/8 前三天 is not 11/8
        return tidy('、'.join(when[:2]) + ('等' if len(when) > 2 else '') if when else said, 14)
    when = times(line.rest)
    return (tidy(when[0], 14) if len(when) == 1 and by_when(one_way(line.rest)) else None) if when else ''


def own_words(line: Line) -> dict:
    """An action item the way its row has it: its title, its people and by when, as far as that is sure."""
    return {'when': due(line), 'who': owners(line.owner), 'what': tidy(line.title) or tidy(line.rest)}


def whose(who: list, line: Line) -> bool:
    """These are the people the action item's row names, none left out."""
    there = line.text if line.owner is None else line.owner
    return bool(who) and all(n in there for n in who) and all(any(n in one for n in who) for one in owners(line.owner))


def unit_of(value: str, unit: str, source: str) -> str | None:
    """The unit as far as the lines have it; None when the figure stands there with another 萬 or % behind it."""
    scale = r'\s*[多餘]?\s*([十百千]?萬|億|兆|千|%|[KMB]\b)?'
    figure = list(re.finditer(r'\d+(?:\.\d+)?', one_way(value)))[-1]
    behind = {m[1] or '' for m in re.finditer(r'(?<![\d.])' + re.escape(figure[0]) + r'(?!\.?\d)' + scale, one_way(source))}
    if (re.match(scale, one_way(value)[figure.end():] + ' ' + unit)[1] or '') not in behind:
        return None
    words = unit[re.match(scale, unit).end():].strip()
    return unit if one_way(words).lower() in one_way(source).lower() else unit[:len(unit) - len(words)].strip()


def checked(raw: dict, lines: list, met: str = '', log=lambda s: None) -> dict:
    """The AI's answer trusted only as far as the minutes bear it out. `headline` is {} when it does not hold."""
    raw = raw if isinstance(raw, dict) else {}
    count = len(lines)
    entries = lambda name: [i for i in raw[name] if isinstance(i, dict)] if isinstance(raw.get(name), list) else []   # noqa: E731
    texts = lambda item: [lines[n].text for n in lines_for(item, count)]     # noqa: E731

    def left_out(what: str, item):
        log(f'key points: {what} left out, not borne out by its lines: {str(item)[:160]}')

    def sound(item: dict, *said) -> bool:
        words = '\n'.join(texts(item))
        return bool(words) and all(holds(str(x), words, dates_near(words, met)) for x in said)

    out: dict = {'headline': {}, 'numbers': [], 'figure': None, 'decisions': [], 'open': [], 'todo': []}
    top = raw.get('headline') if isinstance(raw.get('headline'), dict) else {}
    text = tidy(top.get('text'))
    if text and sound(top, text):
        out['headline'] = {'text': text, 'from': texts(top)}
    else:
        left_out('headline', top)
    for i in entries('numbers'):
        value, unit, label = tidy(i.get('value'), 12), tidy(i.get('unit'), 8), tidy(i.get('label'), 16)
        if m := re.fullmatch(r'(.*\d)\s*([多餘])', value):       # 「8,800 多」 and 「萬」: the 多 belongs to the unit
            value, unit = m[1], m[2] + unit
        good = re.search(r'\d', value) and label and sound(i, value, label, unit)
        unit = unit_of(value, unit, '\n'.join(texts(i))) if good else None
        if unit is None:
            left_out('figure', i)
        elif len(out['numbers']) < MOST['numbers']:
            out['numbers'].append({'value': value, 'unit': unit, 'label': label, 'from': texts(i)})
    out['figure'] = checked_figure(raw.get('figure'), sound, texts)
    if raw.get('figure') and not out['figure']:
        left_out('chart', raw['figure'])
    for name in ('decisions', 'open'):
        for i in entries(name):
            text = tidy(i.get('text')).replace('|', '')
            if not text or not sound(i, text):
                left_out(name, i)
            elif len(out[name]) < MOST[name]:
                item = {'text': text, 'from': texts(i)}
                if name == 'open':
                    who = names(i.get('who'))
                    item['who'] = '、'.join(who) if all(n in '\n'.join(item['from']) for n in who) else ''
                out[name].append(item)
    given: dict = {}
    for i in entries('todo'):
        row = next((n for n in lines_for({'from': i.get('row')}, count) if lines[n].kind == 'todo'), None)
        if row is not None:
            given.setdefault(row, i)
    rows = [n for n, line in enumerate(lines) if line.kind == 'todo' and not line.doubt]
    order = list(given) + [n for n in rows if n not in given]        # as the AI put them: by time, no date last
    out['todo'] = by_time([checked_todo(given.get(n) or {}, n, lines, met, left_out) for n in order], met)
    return out


def checked_todo(item: dict, n: int, lines: list, met: str, left_out=lambda *a: None) -> dict:
    """One action item: every row of the minutes gets one, in its own words where the AI's do not hold. `from` starts
    with its own row."""
    line = lines[n]
    more = [k for k in lines_for(item, len(lines)) if k != n]
    source = '\n'.join(lines[k].text for k in [n, *more])
    near, own = dates_near(source, met), own_words(line)
    what, when, who = tidy(item.get('what')), tidy(item.get('when'), 14), names(item.get('who'))
    if not what or not holds(what, source, near):
        if item:
            left_out('action item', item)
        what = own['what']
    if not item or when and not holds(when, source, near):
        if item:
            left_out('date', item)
        when = own['when']
    if not whose(who, line):
        who = own['who']
    return {'when': when, 'who': who, 'what': what, 'from': [lines[k].text for k in [n, *more]]}


def checked_figure(fig, sound, texts) -> dict | None:
    if not isinstance(fig, dict) or not tidy(fig.get('title')) or not sound(fig, tidy(fig['title'], 24)):
        return None
    source = one_way('\n'.join(texts(fig))).lower()
    out = {'type': fig.get('type'), 'title': tidy(fig['title'], 24), 'from': texts(fig)}
    given = lambda name: [i for i in fig[name] if isinstance(i, dict)] if isinstance(fig.get(name), list) else []   # noqa: E731
    if fig.get('type') == 'bar':
        items = [{'label': tidy(i.get('label'), 14), 'value': as_number(i.get('value'))} for i in given('items')]
        good = [i for i in items if i['label'] and i['value'] is not None and i['value'] >= 0]
        if not 3 <= len(good) <= 8 or len(good) != len(items) or len({i['label'] for i in good}) != len(good) \
                or not any(i['value'] for i in good) or not sound(fig, *[x for i in good for x in (i['value'], i['label'])]):
            return None
        unit = tidy(fig.get('unit'), 8)
        return {**out, 'unit': unit if one_way(unit).strip().lower() in source else '', 'items': good}
    if fig.get('type') == 'flow':
        steps = [{'label': tidy(s.get('label'), 14), 'note': tidy(s.get('note'), 30)} for s in given('steps')]
        if not 3 <= len(steps) <= 5 or not all(s['label'] for s in steps) \
                or not sound(fig, *[s['label'] + ' ' + s['note'] for s in steps]):
            return None
        for s in steps:                              # a note that only says the step's name again
            note = s['note'].replace('|', '')
            if s['label'] in note and len(note) <= len(s['label']) + 2:
                s['note'] = ''
        return {**out, 'steps': steps}
    return None


def by_time(items: list, met: str) -> list:
    """Sorted by date; what has none keeps its place after the item before it, and work without any time goes last."""
    try:
        day = date.fromisoformat(met)
    except (TypeError, ValueError):
        day = None
    keys, last = [], (0, 0)
    for i in items:
        typed = (i.get('hand') or {}).get('when') or {}
        when = one_way((typed.get('now') if typed.get('was') == i['when'] else '') or i['when'] or '')
        if m := re.search(r'(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)', when):
            month, dom = int(m[1]), int(m[2])
            last = (month + (12 if day and month < day.month - 6 else 0), dom)
        elif m := re.search(r'(?<!\d)(\d{1,2})\s*月', when) or re.search(MONTH, when):
            month = int(m[1]) if m[1].isdigit() else month_of(m[1])
            last = (month + (12 if day and month < day.month - 6 else 0), 1 if re.search('初|early', when, re.I) else 31)
        keys.append((0 if i['when'] else 1, last if i['when'] else (0, 0)))
    return [i for _, _, i in sorted(((k, n, i) for n, (k, i) in enumerate(zip(keys, items))), key=lambda x: x[:2])]


# --- asking the AI -------------------------------------------------------------------------------

MINUTES, POINTS, EDITS = '紀錄.md', '重點.json', '改了哪裡.txt'

RULES = {
    'zh-TW': '''只回答一段 JSON，不要寫別的。格式（欄位都要有）：
{"headline": {"text": "這場會議的結論", "from": [21]},
 "numbers": [{"value": "1,240", "unit": "筆", "label": "累積訂單", "from": [9]}],
 "figure": {"type": "bar", "title": "各通路訂單數", "unit": "筆", "items": [{"label": "官網", "value": 1240}], "from": [9]},
 "decisions": [{"text": "官網改用會員系統登入", "from": [22]}],
 "open": [{"text": "是否加開場次", "who": "Amy", "from": [16]}],
 "todo": [{"row": 30, "when": "10/14", "who": ["Amy"], "what": "寄報價單給客戶", "from": [30]}]}

規則：
- from：這一項是從哪幾行來的，寫行號，每一項都要有。數字、日期、人名都要在這幾行裡找得到。
- headline：這場會議最重要的一個結果，只寫一件事，20 個字以內，寫成一句有主詞的話。不用逗號把兩件事接在一起，不寫「討論了⋯」「檢視了⋯」這種過程。
- numbers：讀的人會拿來判斷好壞的數字，例如成果、達成率、金額、門檻，最多 3 個，label 8 個字以內，看得出是什麼東西的數字。日期、「幾個網站」這種規模不算。已經放在 figure 裡的數字不要重複。沒有就寫 []，不要硬湊。
- figure：最能說明這場會議的一張圖。有三個以上可以比大小的數字用 bar（3 到 8 項，label 6 個字以內）；有四個以上依序的步驟，或三個以上系統、單位怎麼串接，用 flow：
  {"type": "flow", "title": "訂單處理流程", "steps": [{"label": "客服審核", "note": "1 個工作天內完成"}], "from": [12, 13]}，3 到 5 步，label 6 個字以內，單獨讀就知道是哪一步，note 寫這一步做什麼或要注意什麼，12 個字以內，不要重複 label 的字，沒有要補充的就寫空字串。
  沒有適合的就寫 null，不要硬湊。
- decisions：會中確定的事，挑影響最大的，最多 5 項，照重要性排，每項 20 個字以內，寫清楚誰或哪個東西會怎樣。headline 已經寫過的事不要再寫一次。還要再討論、下次再談的事不算。
- todo：「行動方案」表格裡的每一列各寫一項，不漏、不合併，row 寫這一列的行號。標題寫明已經完成、取消、暫緩，或是上次會議已經處理完的事項，不要寫。when 寫紀錄裡講到的時間（「今天」換成日期，例如 12/23；例如「會後」「2 月」「1 月初」），同一天的事寫成同一個日期，不加「起」「內」。紀錄沒講時間就寫空字串，不要推測。when 只能是這個人做這件事的時間，同一列裡別人或別件事的時間不算；紀錄寫某一天「先做其中一部分」，what 就寫先做的部分，不要寫成整件事當天要做完。who 用這一列寫的名字。what 16 個字以內，寫出要做的動作和對象，唸起來要通順，例如「把訂單頁轉到官網」「在週會報告業績」，不要把動詞硬塞到最前面。照時間先後排，沒有時間的放最後，影響大的排前面。
- open：紀錄明寫還沒決定、要再評估或由某人決定的事，最多 3 項，從別的句子推出來的不算，text 14 個字以內，寫成「是否＿＿」或「＿＿由誰＿＿」這種看得出要決定什麼的短句，不能有兩種讀法，who 寫由誰決定，會中沒講就寫空字串。只是下次再談、沒有要決定的事不算。同一件事只寫在 decisions 或 open 其中一邊：會中說先這樣做、之後再檢討，就寫在 decisions。沒有就寫 []。
- 只用紀錄裡有的事，不新增、不推測。數字、日期、專有名詞照抄。還寫著 [__] 的事不要寫。
- 縮短句子時不要造新的簡稱。會中的口頭簡稱換成完整的說法，讓沒參加會議的同仁也看得懂。
- figure 的 note 超過 8 個字時，在詞和詞中間、唸起來會停頓的地方放一個「|」，程式會在那裡換行，前後兩段字數差不多，最多放一個。
- 中文和英文、數字之間空一個半形空格。用台灣的說法，每一句唸起來要像同事講的話。
''',
    'en': '''Answer with one JSON object and nothing else. The format (every field is there):
{"headline": {"text": "What the meeting came to", "from": [21]},
 "numbers": [{"value": "1,240", "unit": "orders", "label": "Orders so far", "from": [9]}],
 "figure": {"type": "bar", "title": "Orders by channel", "unit": "orders", "items": [{"label": "Website", "value": 1240}], "from": [9]},
 "decisions": [{"text": "The website moves to member sign-in", "from": [22]}],
 "open": [{"text": "Whether to add a session", "who": "Amy", "from": [16]}],
 "todo": [{"row": 30, "when": "10/14", "who": ["Amy"], "what": "Send the client the quote", "from": [30]}]}

Rules:
- from: the numbers of the lines the item comes from; every item has them, and its figures, dates and names are in those lines.
- headline: the one result that matters most, one thing only, at most 10 words, a sentence with a subject. Not what was discussed or reviewed.
- numbers: figures a reader judges by (results, rates, amounts, thresholds), at most 3, label at most 4 words. Not dates, not sizes like "four websites", not figures already in the chart. [] when there are none.
- figure: the one chart that explains this meeting. bar for three or more figures to compare (3 to 8 items); flow for four or more steps in order, or how three or more systems or teams connect:
  {"type": "flow", "title": "How an order is handled", "steps": [{"label": "Support checks", "note": "within a working day"}], "from": [12, 13]}, 3 to 5 steps, label at most 3 words that name the step by themselves, note at most 6 words and "" when there is nothing to add to the label. null when nothing fits.
- decisions: what the meeting settled, the ones that matter most, at most 5, most important first, at most 12 words each, saying who or what will be how. Not what the headline says already, not what is still to be discussed.
- todo: one item for every row of the Action Items table, none left out, none merged; row is that row's line number. Leave out what its heading calls done, cancelled or put off, or an earlier meeting's and dealt with. when: the time the minutes give, dates as month/day (today as its date); the same day written the same way; "" when they give none, never a guess. It is the time this person does this thing, not someone else's or another thing's. When the minutes say that only part of it is done by a day, what names that part. who: the names in that row. what: at most 10 words, the action and its object. In order of time, those without a time last.
- open: what the minutes say outright is undecided, to be weighed, or up to someone, at most 3, at most 10 words each, never inferred from other lines; who decides, or "". One matter is in decisions or in open, not in both: agreed for now and looked at again later is a decision. [] when there is none.
- Only what the minutes say; figures, dates and names copied as they are. Nothing that still reads [__].
- No new abbreviations: a colleague who was not there understands every line.
- A figure note longer than 4 words has one "|" where the line may break.
'''}

PICK = {
    'zh-TW': f'''這個資料夾裡的「{MINUTES}」是一場會議的完整會議紀錄，每一行前面的 [數字] 是行號。請從裡面挑出會議重點。
會議重點放在會議紀錄最前面。讀的人是同仁和主管，看十秒就要知道這場會議的結論、會中決定了什麼、接下來誰在什麼時候要做什麼，再決定要不要往下讀全文。版面由程式排，你只挑內容，字越少越好。
寫完再逐項對回紀錄，字數超過就改短。

''',
    'en': f'''{MINUTES} in this folder is the full minutes of a meeting; the [number] in front of each line is its line number. Pick the meeting's key points from it.
They go on top of the minutes. In ten seconds a colleague or a manager should know what the meeting came to, what was settled, and who does what by when, and decide whether to read on. The program lays them out; you only pick, in as few words as you can.
Check every item against the minutes again before you answer.

'''}

FOLLOW = {
    'zh-TW': f'''這個資料夾裡的「{MINUTES}」是一場會議的會議紀錄現在的內容，每一行前面的 [數字] 是行號，使用者剛改過。「{POINTS}」是放在紀錄最前面的會議重點，照修改前的紀錄寫的。「{EDITS}」列出修改前和修改後的句子；句子前面有括號時，括號裡是它所在的段落，這件事決定了沒有、還要不要做，都照現在的段落判斷。
請把會議重點改成跟現在的紀錄一致：只改跟這次修改有關的項目，其他項目的字照抄，一個字都不要動。紀錄的其他段落如果還是修改前的說法，以使用者改過的句子為準。from 和 row 一律寫現在的行號。

''',
    'en': f'''{MINUTES} in this folder is a meeting's minutes as they are now, just edited by the user; the [number] in front of each line is its line number. {POINTS} is the key points on top of the minutes, written for the minutes before the edit. {EDITS} lists the lines before and after; where it says which section a line stands under, go by the section it is in now for whether the matter is settled and whether it is still to be done.
Bring the key points in line with the minutes: change only the items this edit touches and copy every other item word for word. Where the rest of the minutes still says what was there before, the edited lines are right. from and row are the line numbers as they are now.

'''}

VERIFY = {
    'zh-TW': f'''這個資料夾裡的「{MINUTES}」是一場會議的會議紀錄，每一行前面的 [數字] 是行號。「{POINTS}」是另一個人從裡面挑出來的會議重點，每一項的 from 是它的出處。請逐項跟紀錄核對，找出意思跟紀錄不一樣的項目：
- 有沒有把只做一部分的事寫成全部做完，或把還在評估、還沒決定的事寫成已經決定。
- when 是不是這個人做這件事的時間。別人的時間、別件事的時間不算。
- todo 的每一項，它所在段落的標題有沒有寫已經完成、取消或暫緩。有就放進 drop。
- 負責的人、動作的對象對不對。
- open 裡的每一項，紀錄是不是明寫還沒決定或要再評估。從別的句子推出來的不算。decisions 和 open 寫到同一件事時，照紀錄留一邊，另一邊放進 drop。
- numbers 和 figure 的數字，是不是 label 和 title 講的那個東西的數字。
- 沒有參加會議的同仁讀不讀得懂。會中的口頭簡稱要換成完整的說法。
只回答一段 JSON，不要寫別的，例如：
{{"fix": [{{"id": "decisions-2", "text": "退貨期限改成 14 天", "why": "紀錄寫的是 14 天"}}, {{"id": "todo-3", "what": "先整理商品頁的分類", "why": "紀錄寫當天只先整理分類"}}], "drop": [{{"id": "open-2", "why": "紀錄沒有寫還沒決定"}}]}}
fix 只寫要改的欄位（headline、decisions、open 是 text，open 還有 who，todo 是 when、who、what，numbers 是 value、unit、label），照紀錄改，字數不要變多。只是換一種說法、意思一樣的不要改。全部正確就回答 {{"fix": [], "drop": []}}。
''',
    'en': f'''{MINUTES} in this folder is a meeting's minutes; the [number] in front of each line is its line number. {POINTS} is the key points someone else picked from them, "from" being the lines each item comes from. Check every item against the minutes and find the ones that say something else:
- part of a job written as all of it, or something still being weighed or undecided written as settled;
- when: the time this person does this thing, not someone else's or another thing's;
- todo: the heading above its row calls it done, cancelled or put off: drop it;
- the wrong person or the wrong object;
- open: the minutes say outright that it is undecided or to be weighed; not inferred from other lines; the same matter in decisions and in open: keep the one the minutes bear out and drop the other;
- numbers and figure: the figures are those of what the label and the title name;
- a colleague who was not there would not understand it.
Answer with one JSON object and nothing else, for example:
{{"fix": [{{"id": "decisions-2", "text": "Returns are accepted for 14 days", "why": "the minutes say 14 days"}}, {{"id": "todo-3", "what": "Sort the product categories first", "why": "only the categories are due that day"}}], "drop": [{{"id": "open-2", "why": "the minutes do not say it is undecided"}}]}}
In fix only the fields to change (headline, decisions, open: text; open: who; todo: when, who, what; numbers: value, unit, label), as the minutes have it and no longer than before. Leave an item alone when it only words the same thing another way. When all is right: {{"fix": [], "drop": []}}.
'''}
JUST_EDITED = {
    'zh-TW': f'「{EDITS}」列出使用者剛改過的句子。紀錄的其他段落跟改過的句子不一致時，以改過的句子為準，不要把重點改回修改前的說法。\n',
    'en': f'{EDITS} lists the lines the user has just edited. Where the rest of the minutes says otherwise, the edited lines are '
          f'right: do not change an item back to what was there before.\n'}
FIELDS = {'headline': ('text',), 'numbers': ('value', 'unit', 'label'), 'decisions': ('text',), 'open': ('text', 'who'),
          'todo': ('when', 'who', 'what')}
WORDS = {'headline': 'text', 'decisions': 'text', 'open': 'text', 'todo': 'what'}          # which of them says what it is


def asker(env: dict, task: str, log=lambda s: None, most: float = 1200):
    """How the AI is asked: in a folder of its own holding only these files, reading and answering, nothing else.
    `task` is what the use is counted under (usage.py), `most` the seconds all the questions may take together."""
    end = time.time() + most

    def ask(prompt: str, files: dict) -> str:
        import ai_runner
        left = min(300, end - time.time())
        if left < 15:
            log('key points: no time left to ask')
            return ''
        with tempfile.TemporaryDirectory(prefix='vinutes-points-') as tmp:
            work = Path(tmp).resolve()
            for name, text in files.items():
                (work / name).write_text(text, encoding='utf-8')
            try:
                done = ai_runner.run(prompt, work, write=False, read_only=True, timeout=left, env=env, task=task)
            except (SystemExit, subprocess.TimeoutExpired) as err:
                log(f'key points: the AI did not answer ({str(err)[:200]})')
                return ''
        if done.returncode or ai_runner.leaks(done.stdout):
            log(f'key points: no usable answer (exit {done.returncode})')
            return ''
        return done.stdout
    return ask


def language(lang: str) -> str:
    return 'en' if lang == 'en' else 'zh-TW'


def answer_of(text: str) -> dict:
    """The JSON object in the AI's answer, whatever it put around it."""
    text = text or ''
    start, end = text.find('{'), text.rfind('}')
    try:
        data = json.loads(text[start:end + 1]) if 0 <= start < end else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


HIDDEN = ('from', 'type', 'again', 'id', 'hand', 'gone', 'typed')     # of an item: no words of its own


def for_the_ai(data: dict, lines: list) -> dict:
    """The items as the AI reads them: an id each, and their lines by number."""
    where: dict = {}
    for n, line in enumerate(lines, 1):
        where.setdefault(line.text, n)

    def shown(name: str, n: int, item: dict) -> dict:
        at = [where[x] for x in item.get('from', []) if x in where]
        out = {'id': name if name in ('headline', 'figure') else f'{name}-{n}',
               **{k: v for k, v in item.items() if v is not None and (k == 'type' or k not in HIDDEN)}, 'from': at}
        return {**out, 'row': at[0]} if name == 'todo' and at else out

    return {name: [shown(name, n, i) for n, i in enumerate(data[name], 1)] if isinstance(data[name], list)
            else data[name] and shown(name, 1, data[name]) for name in ITEMS}


def verified(data: dict, lines: list, lang: str, met: str, ask, log=lambda s: None, edits: str = '') -> dict | None:
    """The AI reads the items against the minutes once more, in a run that did not write them. What it changes has to
    hold against the lines too. What it finds wrong and cannot put right goes, an action item back to its own words;
    `headline` is {} when that is the one. None when it gave no answer: nothing goes on top of the minutes that nobody
    checked. `edits`: what the user has just changed, which is right even where the rest of the minutes says otherwise."""
    files = {MINUTES: numbered(lines), POINTS: json.dumps(for_the_ai(data, lines), ensure_ascii=False, indent=1),
             **({EDITS: edits} if edits else {})}
    for _ in range(2):
        said = answer_of(ask(VERIFY[language(lang)] + (JUST_EDITED[language(lang)] if edits else ''), files))
        if 'fix' in said or 'drop' in said:
            break
    else:
        log('key points: nobody checked them')
        return None
    entries = lambda name: [i for i in said[name] if isinstance(i, dict)] if isinstance(said.get(name), list) else []   # noqa: E731
    rows = {line.text: line for line in lines if line.kind == 'todo'}
    wrong: set = set()

    def find(ident) -> tuple:
        name, _, n = str(ident or '').partition('-')
        if name in ('headline', 'figure'):
            return (name, 0) if data[name] else ('', 0)
        return (name, int(n) - 1) if name in FIELDS and n.isdigit() and 0 < int(n) <= len(data[name]) else ('', 0)

    def own(item: dict) -> dict:
        row = rows.get(item['from'][0]) if item['from'] else None
        return own_words(row) if row else {}

    for fix in entries('fix'):
        name, n = find(fix.get('id'))
        if not name:
            continue
        if name == 'figure':                         # there is no putting a chart right by a word
            wrong.add((name, n))
            continue
        item = data[name] if name == 'headline' else data[name][n]
        if WORDS.get(name) not in (None, *fix):      # the right words under another kind's name for them
            fix = {**fix, **{WORDS[name]: fix[k] for k in ('text', 'what') if k in fix}}
        words = '\n'.join(item['from'])
        near, row, bad = dates_near(words, met), rows.get(item['from'][0]) if item['from'] else None, []
        for k in FIELDS[name]:
            if k not in fix:
                continue
            who = names(fix[k]) if k == 'who' else []
            new = who if name == 'todo' and k == 'who' else '、'.join(who) if k == 'who' else tidy(fix[k])
            if k == 'who':
                good = whose(who, row) if row else all(x in words for x in who)
            else:
                good = holds(new, words, near) and (new or k in ('when', 'unit'))
            if good:
                item[k] = new
            elif name == 'open' and k == 'who':      # not that person, and the line does not say who
                item[k] = ''
            else:
                bad.append(k)
        good = not bad and bool(set(FIELDS[name]) & set(fix))
        if not good:
            if name == 'todo':
                item.update({k: v for k, v in own(item).items() if k in bad or not bad})
            else:
                wrong.add((name, n))
        log(f'key points: {"put right" if good else "not right, and nothing the minutes bear out instead"}, {fix.get("id")}: {str(fix.get("why"))[:120]}')
    for drop in entries('drop'):
        name, n = find(drop.get('id'))
        if not name:
            continue
        row = rows.get(next(iter(data[name][n]['from']), '')) if name == 'todo' else None
        if name == 'todo' and not (row and row.doubt):       # somebody has to do it: in the words of its row
            data[name][n].update(own(data[name][n]))
        else:
            wrong.add((name, n))
        log(f'key points: left out, {drop.get("id")}: {str(drop.get("why"))[:120]}')
    data['headline'] = {} if ('headline', 0) in wrong else data['headline']
    data['figure'] = None if ('figure', 0) in wrong else data['figure']
    for name in LISTS:
        data[name] = [i for n, i in enumerate(data[name]) if (name, n) not in wrong]
    data['todo'] = by_time(data['todo'], met)
    return data


def with_headline(data: dict) -> bool:
    """A headline that did not hold gives its place to what was agreed first. False when nothing can stand there."""
    if not data['headline'].get('text'):
        first = next((i for i in data['decisions'] if not i.get('gone') and not i.get('typed') and not i.get('again')), None)
        if first:
            data['decisions'] = [i for i in data['decisions'] if i is not first]
            data['headline'] = {k: first[k] for k in ('id', 'text', 'from', 'hand') if k in first}
    return bool(data['headline'].get('text'))


def headed(data: dict):
    """The same for minutes that are out already: without an agreement the first thing to do. Without either there is no
    block (view.layout)."""
    if not with_headline(data):
        action = next((i for i in data['todo'] if not i.get('gone') and not i.get('typed') and i['what']), None)
        data['headline'] = {'text': tidy(action['what'], 44), 'from': list(action['from'])} if action else {'text': '', 'from': []}


def day_shown(met: str, lang: str) -> str:
    """The meeting's date in the corner: 12/23（三）, Dec 23 (Wed)."""
    try:
        day = date.fromisoformat(met)
    except (TypeError, ValueError):
        return ''
    return f'{day:%b} {day.day} ({day:%a})' if lang == 'en' else f'{day.month}/{day.day}（{"一二三四五六日"[day.weekday()]}）'


def make(md_path: Path, lang: str, met: str, ask, log=lambda s: None) -> bool:
    """The key points of finished minutes, picked, checked and kept beside them; False when there are none."""
    path_of(md_path).unlink(missing_ok=True)         # an earlier run's belong to other minutes
    md = md_path.read_text(encoding='utf-8')
    lines = lines_of(md)
    met = meeting_day(lines, met)[0] or met          # the minutes say which day it was
    items: dict = {}
    for _ in range(2):                               # an answer that is no JSON, or whose headline does not hold
        items = checked(answer_of(ask(PICK[language(lang)] + RULES[language(lang)], {MINUTES: numbered(lines)})),
                        lines, met, log)
        if items['headline']:
            break
    if not items['headline']:
        log('key points: none')
        return False
    items = verified(items, lines, lang, met, ask, log)
    if not items or not with_headline(items):
        return False
    write(md_path, number({'v': VERSION, 'lang': language(lang), 'met': met, 'date': day_shown(met, lang), **items,
                           'key': key(md), 'minutes': md, 'ask': [], 'tries': 0, 'hand': {}, 'theirs': {}, 'earlier': []}))
    return True


# --- the minutes changed: what follows without the AI --------------------------------------------

TOKEN = re.compile(r'\[__\]|\d{1,2}\s*月|\d+\s*[日號]|\d+(?:[/:.]\d+)*|[A-Za-z]+(?:[\'’][a-z]+)?|%|[^\W_]')
LATER = (60, 3600, 3600, 86400, 86400)      # seconds until the AI is asked again after no answer; then with the next edit


def cut(text: str) -> list:
    """The words one by one, dates and figures whole and written one way; no spaces, no punctuation."""
    return [re.sub(r'\s+', '', m[0]).lower() for m in TOKEN.finditer(one_way(text.replace(GAP, BLANK)))]


def is_figure(token: str) -> bool:
    return token[0].isdigit() or token == '%'


def places_of(words: list, there: list) -> list:
    """Where these words stand in a row in the others."""
    return [n for n in range(len(there) - len(words) + 1) if words and there[n:n + len(words)] == words]


def verbatim(text: str, line: str) -> bool:
    """The text is made of the line's own words in their order, with some left out. A single Chinese character on its
    own does not count: any line has those."""
    a, b, i, p = cut(text), cut(line), 0, 0
    while i < len(a):
        best = (0, p)
        for s in range(p, len(b)):
            n = 0
            while i + n < len(a) and s + n < len(b) and a[i + n] == b[s + n]:
                n += 1
            best = max(best, (n, s + n), key=lambda x: x[0])
        if best[0] == 0 or best[0] == 1 and len(a[i]) == 1 and not is_figure(a[i]):
            return False
        i, p = i + best[0], best[1]
    return bool(a)


@dataclass
class Edit:
    """Words of a line replaced by others, as the line writes them and one by one."""
    old: str
    new: str
    was: list
    now: list
    left: str = ''               # the word before and the one after, which stayed
    right: str = ''

    @property
    def only_figures(self) -> bool:
        return bool(self.was) and bool(self.now) and all(is_figure(t) for t in self.was + self.now)

    @property
    def another_kind(self) -> bool:
        """A figure gave way to words, or words to a figure: 達成率 124% now reads 達成率還在核對."""
        return self.was != [BLANK] and any(map(is_figure, self.was)) != any(map(is_figure, self.now))


def edits_of(before: str, after: str) -> list:
    """What was changed in a line, dates and figures one by one."""
    sides = []
    for text in (one_way(before), one_way(after)):
        found = list(TOKEN.finditer(text))
        sides.append((text, found, [re.sub(r'\s+', '', m[0]).lower() for m in found]))
    (text_a, at_a, a), (text_b, at_b, b) = sides
    spans: list = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        if tag == 'replace' and i2 - i1 == j2 - j1 and any(is_figure(t) for t in a[i1:i2]):
            spans += [[i1 + n, i1 + n + 1, j1 + n, j1 + n + 1] for n in range(i2 - i1) if a[i1 + n] != b[j1 + n]]
            continue
        if spans and i1 - spans[-1][1] <= 1 and j1 - spans[-1][3] <= 1 \
                and not any(is_figure(t) for t in a[spans[-1][0]:i2] + b[spans[-1][2]:j2]):
            spans[-1][1], spans[-1][3] = i2, j2      # one replacement, a character alike inside
        else:
            spans.append([i1, i2, j1, j2])

    def said(text: str, at: list, x: int, y: int) -> str:
        """The words as the line writes them, a bracket that opens among them with its other half."""
        if y <= x:
            return ''
        start, end = at[x].start(), at[y - 1].end()
        many = lambda pair: sum(text.count(c, start, end) for c in pair)                      # noqa: E731
        while text[end:end + 1] in (')', '）') and many('(（') > many(')）'):
            end += 1
        return text[start:end]
    return [Edit(said(text_a, at_a, i1, i2), said(text_b, at_b, j1, j2), a[i1:i2], b[j1:j2],
                 a[i1 - 1] if i1 else '', a[i2] if i2 < len(a) else '') for i1, i2, j1, j2 in spans]


def written(token: str) -> list:
    """The ways a date or a figure may stand in a sentence."""
    if m := re.fullmatch(r'(\d{1,2})/(\d{1,2})', token):
        if 0 < int(m[1]) <= 12:
            month = MONTHS[int(m[1]) - 1]
            return [token, f'{m[1]} 月 {m[2]} 日', f'{m[1]}月{m[2]}日', f'{month} {m[2]}', f'{month[:3]} {m[2]}']
    if m := re.fullmatch(r'(\d+)(月|日|號)', token):
        return [f'{m[1]} {m[2]}', f'{m[1]}{m[2]}']
    if re.fullmatch(r'\d{4,}', token):
        return [f'{int(token):,}', token]
    return [token]


def spots(text: str, edit: Edit, before: list, others: list, hits: int = 1) -> list | None:
    """Where the text says what this edit replaced: [(from, to, what comes there)], none when it does not say it, None when
    it cannot be told whether it means that place. `before`: the words of the line, `others`: those of the item's other
    lines, `hits`: how often the line had this very change."""
    have, was, new, left, right = cut(text), edit.was, edit.new, '', ''
    if was == [BLANK]:
        at = [m.span() for m in re.finditer(GAP, text)]
        return [(*x, new) for x in at] if not at or before.count(BLANK) == hits else None
    if len(was) == 1 and not is_figure(was[0]) and len(was[0]) == 1:       # one character: only with its neighbour
        sides = [(x, y) for x, y in ((edit.left, edit.right), (edit.left, ''), ('', edit.right))
                 if (x or y) and all(len(t) == 1 and not is_figure(t) for t in (x, y) if t)
                 and places_of([t for t in (x, *was, y) if t], have)]
        if not sides:
            return []
        left, right = sides[0]
        was = [t for t in (left, *was, right) if t]
    if not places_of(was, have):
        return []
    if len(places_of(was, before)) != hits or any(places_of(was, cut(x)) for x in others):
        return None
    ways = list(zip(written(was[0]), written(edit.now[0]))) if len(was) == len(edit.now) == 1 and edit.only_figures \
        and len(written(was[0])) == len(written(edit.now[0])) else [(x, new) for x in (written(was[0]) if len(was) == 1 else [edit.old])]
    for x, y in ways:
        find = re.compile((r'(?<![\d/.,:])' if x[:1].isdigit() else '') + re.escape(left) + '(' + re.escape(x) + ')'
                          + re.escape(right) + (r'(?![/.,:]?\d)' if x[-1:].isdigit() else ''), re.I)
        if at := [m.span(1) for m in find.finditer(text)]:       # the day of the week would have to move with the date
            return None if '/' in was[0] and WEEKDAY.search(text) else [(*x, y) for x in at]
    return None


def found_in(text: str, edits: list, before: list, others: list = ()) -> list | None:
    """The spots of every edit, one list each; None when one of them cannot be told."""
    found = [spots(text, e, before, others, sum(x.was == e.was and x.now == e.now for x in edits)) for e in edits]
    return None if any(at is None for at in found) else found


def put(text: str, found: list) -> str | None:
    """The text with what was found in it replaced, all of it at once: what one edit puts in may be what the next one
    replaces (10/14 is 10/21 now, and 10/21 is 10/28). None when two of them are about the same words."""
    chinese = re.compile('[\u3400-\u9fff]').match
    out, end = '', 0
    for start, stop, new in sorted({x for at in found for x in at}):
        if start < end:
            return None
        before = ' ' if re.match('[A-Za-z]', new) and chinese(text[start:stop]) and chinese(text[start - 1:start]) else ''
        after = ' ' if re.search('[A-Za-z]$', new) and chinese(text[stop - 1:stop]) and chinese(text[stop:]) else ''
        out, end = out + text[end:start] + before + new + after, stop       # App 改用, where 官網改用 stood
    return out + text[end:]


def carried(text: str, edits: list, before: str, after: str, others: list = (), said: list = ()) -> str | None:
    """A sentence made of the line's own words, after the line was edited; None when that takes judgement: words were
    put in or taken out, or replaced where the sentence leaves them out and `said` (the edits another part of the item
    says) does not have them. A figure it leaves out may change when the line has the sentence in one piece: put
    together from here and there it may be what that figure meant (達成率 124% as 達成目標)."""
    if not verbatim(text, before):
        return None
    words = cut(before)
    whole, found = bool(places_of(cut(text), words)), found_in(text, edits, words, others)
    for e, at in zip(edits, found) if found is not None else ():
        if not e.was or not e.now or (e.another_kind if at else not (whole and e.only_figures or e.was == [BLANK] or e in said)):
            return None
    text = put(text, found) if found is not None else None
    return text if text is not None and verbatim(text, after) else None


def beside_label(label: str, line: str) -> float | None:
    """The figure right after a bar's name in its line; None when the name is not there exactly once."""
    words, name = cut(line), cut(label)
    at = places_of(name, words)
    if len(at) != 1:
        return None
    return next((as_number(t) for t in words[at[0] + len(name):] if re.fullmatch(r'\d+(?:\.\d+)?', t)), None)


def line_changed(name: str, item: dict, before: str, after: str, others: list, met: str) -> bool:
    """One line an item comes from was changed: the same change goes into the item. False when that takes judgement;
    then the item stays as it was until the AI has looked."""
    edits, trial, said, roles = edits_of(before, after), copy(item), [], {}
    if any(not e.was or not e.now for e in edits) or passed_over(before) != passed_over(after):
        return False
    words = cut(before)
    if name == 'open' and any(not e.only_figures and not places_of(e.was, cut(trial.get('who') or '')) for e in edits):
        return False                                 # a question may have its answer now

    def renamed(text: str) -> str | None:
        """A name, a label or a figure: it changes where it has the words, and not otherwise."""
        found = found_in(text, edits, words, others)
        if found is None or any(at and e.another_kind for e, at in zip(edits, found)):
            return None
        said.extend(e for e, at in zip(edits, found) if at)
        return put(text, found)

    if name == 'figure':
        for part in [trial, *trial.get('items', []), *trial.get('steps', [])]:
            for k in ('title', 'unit', 'label', 'note'):
                if k in part:
                    old, part[k] = part[k], renamed(part[k])
                    if part[k] is None:
                        return False
                    if k == 'label':
                        roles.update({f'{of}:{old}': f'{of}:{part[k]}' for of in ('label', 'figure')})
                    if k == 'label' and trial['type'] == 'bar' and (had := beside_label(old, before)) is not None:
                        now = beside_label(part[k], after)
                        if had != part['value'] or now is None:
                            return False
                        part['value'] = now
                    elif k == 'label' and trial['type'] == 'bar' and beside_label(old, '\n'.join(others)) != part['value']:
                        return False
        if trial.get('hand'):                        # what a colleague typed at a bar stays there
            trial['hand'] = {roles.get(role, role): h for role, h in trial['hand'].items()}
    elif name == 'numbers':
        for k in ('value', 'unit', 'label'):
            trial[k] = renamed(trial[k])
            if trial[k] is None:
                return False
        trial['value'] = view.shown_number(n) if (n := as_number(trial['value'])) is not None else trial['value']
    else:
        if trial.get('who'):
            who = renamed(trial['who'])
            trial['who'] = who if who is None else '、'.join(owners(who))      # as in the actions: without a bracket
        trial['text'] = carried(trial['text'], edits, before, after, others, said)
        if trial['text'] is None or trial.get('who', '') is None:
            return False
    if name in ('figure', 'numbers') and any(e not in said and not e.only_figures for e in edits):
        return False
    source = '\n'.join([after, *others])
    if not holds(words_of(trial), source, dates_near(source, met)):
        return False
    item.update(trial)
    return True


def row_changed(item: dict, was: Line, line: Line, met: str) -> bool:
    """An action item's own row was changed. Who it is the row says outright, and a date that was replaced by another
    is as clear; both go in even when what is to be done has to be looked at (False)."""
    if line.owner is not None and line.owner != was.owner:
        item['who'] = owners(line.owner)
    edits, words, others = edits_of(was.rest, line.rest), cut(was.rest), item['from'][1:]
    sure = passed_over(was.rest) == passed_over(line.rest)
    when = item['when'] or ''
    dated = [e for e in edits if e.was and spots(when, e, words, []) != []]
    if when and verbatim(when, was.rest):
        found = found_in(when, [e for e in edits if e.was], words)
        when = put(when, found) if found is not None else None
        if when and verbatim(when, line.rest):
            item['when'] = '' if BLANK in when else tidy(when, 14)
        else:
            sure = False
    elif times(was.rest) != times(line.rest):
        sure = False                                 # it may have a time now, or another one than was meant
    what = carried(item['what'], edits, was.rest, line.rest, [], dated)
    if what is None:
        return sure and not edits
    item['what'] = tidy(what)
    source = '\n'.join([line.text, *others])
    return sure and holds(f'{item["when"] or ""} {item["what"]}', source, dates_near(source, met))


def words_of(item: dict) -> str:
    """Everything an item says, to check its figures."""
    parts: list = []

    def walk(value, name=''):
        if name in HIDDEN:
            return
        if isinstance(value, (str, int, float)):
            parts.append(str(value))
        for k, v in value.items() if isinstance(value, dict) else [('', x) for x in value] if isinstance(value, list) else ():
            walk(v, k)
    walk(item)
    return ' '.join(parts)


def changed_lines(old: list, new: list) -> list:
    """(old line or None, new line or None) for every line that reads otherwise now, was put in or taken out, or has the
    same words under another title. Each goes with the one most like it wherever that stands now: a row whose date
    changes may go to another place in the table at the same time."""
    place = lambda x: (x.kind, *titles(x))                                                      # noqa: E731
    there: dict = {}
    for y in new:
        there.setdefault(y.text, []).append(y)
    became, taken = {}, set()                        # by id(): the same words, first where they stood, then elsewhere
    for here in (True, False):
        for x in old:
            y = next((y for y in there.get(x.text, []) if id(y) not in taken and (place(x) == place(y) or not here)), None) \
                if id(x) not in became else None
            if y:
                became[id(x)] = y
                taken.add(id(y))
    gone, come = [x for x in old if id(x) not in became], [y for y in new if id(y) not in taken]
    beside = set()                                   # one line gave its place to one other
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [x.text for x in old], [y.text for y in new], autojunk=False).get_opcodes():
        a, b = [x for x in old[i1:i2] if id(x) not in became], [y for y in new[j1:j2] if id(y) not in taken]
        beside |= {(id(x), id(y)) for x, y in zip(a, b)} if tag != 'equal' and len(a) == len(b) else set()
    plain = lambda text: ''.join(t for t in cut(text) if not is_figure(t))                      # noqa: E731
    words = {id(x): plain(x.rest or x.text) for x in gone + come}
    says = {id(x): {plain(part) for part in CLAUSE.split(one_way(x.rest or x.text))} - {''} for x in old + new}
    was_said, now_said = (Counter(part for x in some for part in says[id(x)]) for some in (old, new))

    def score(x: Line, y: Line) -> tuple:
        """How sure it is that y is what became of x, () when it is not. An action item is the same one by its title,
        whatever else its row says now, or by its words but for their dates and figures; anything else by how alike the
        two are, and in another place an action item is not. Who has to do an action, and by when, makes it no more the
        same one: somebody may write another one of theirs over it. Of rows with one title, two belong together by what no other
        row says, then by whose they are, then by how alike they are. Where a line stands, and then its dates and
        figures, only tell two apart whose words are equally alike: rows that change places are often alike but for one
        word."""
        near, title = (id(x), id(y)) in beside, x.kind == y.kind == 'todo' and x.title == y.title != ''
        same = title or words[id(x)] == words[id(y)] != ''
        if not same and not near and (x.kind == 'todo' or difflib.SequenceMatcher(None, x.text, y.text).quick_ratio() < 0.5):
            return ()
        like, alike = likeness(x.text, y.text), likeness(words[id(x)], words[id(y)])
        alone = title and sum(was_said[part] == now_said[part] == 1 for part in says[id(x)] & says[id(y)])
        sure = same or (like if x.kind != 'todo' else max(likeness(x.title, y.title), alike)) >= (0.4 if near else 0.5)
        return (title, alone, title and x.owner == y.owner, alike, near, like, place(x) == place(y)) if sure else ()
    best = sorted(((score(x, y), -abs(n - m), -n, -m) for n, x in enumerate(gone) for m, y in enumerate(come)), reverse=True)
    for sure, _, n, m in best:
        x, y = gone[-n], come[-m]
        if sure and id(x) not in became and id(y) not in taken:
            became[id(x)] = y
            taken.add(id(y))
    return [(x, became.get(id(x))) for x in gone] + [(None, y) for y in come if id(y) not in taken] \
        + [(x, became[id(x)]) for x in old if id(x) in became and became[id(x)].text == x.text and place(x) != place(became[id(x)])]


def voices_named(pairs: list, new: list) -> dict:
    """The voices these edits gave a name, 講者 A -> 王小明（Ming）: only when it is one name, wherever the voice stood, and
    no line has the voice any more. Else a line of somebody else's would get that name too."""
    named: dict = {}
    for was, line in pairs:
        for e in edits_of(was.text, line.text) if was and line else ():
            if SPEAKER.match(e.old.strip()):
                named.setdefault(e.old.strip(), set()).add(e.new.strip())
    one = {voice: next(iter(who)) for voice, who in named.items() if len(who) == 1}
    return {voice: who for voice, who in one.items() if len(owners(who)) == 1 and re.fullmatch(r"[^\W\d_][\w .'’-]{0,29}", owners(who)[0])
            and not any(has_voice(voice).search(x.text) for x in new)}


def has_voice(voice: str) -> re.Pattern:
    return re.compile(re.escape(voice) + r'(?![A-Z0-9])')


def with_names(value, voices: dict, name: str = ''):
    """The same words with the voices by their names; the lines an item comes from stay as they are."""
    if isinstance(value, str):
        for voice, who in voices.items() if name != 'from' else ():
            value = has_voice(voice).sub(lambda m: who, value)       # noqa: B023
        return value
    if isinstance(value, list):
        return [with_names(v, voices, name) for v in value]
    return {with_names(k, voices) if name == 'hand' else k: with_names(v, voices, k) for k, v in value.items()} \
        if isinstance(value, dict) else value


def follow(data: dict, md: str) -> bool:
    """The minutes now read `md`: bring the items up to date as far as that takes no judgement, and leave the rest in
    data['ask'] for the AI, its items marked `again`. True when anything changed."""
    now = key(md)
    if now == data['key']:
        return False
    earlier = [e for e in data.get('earlier') or [] if e['key'] != data['key']]
    if not data.get('ask'):
        earlier.append({'key': data['key'], 'items': {k: copy(data.get(k)) for k in ITEMS}})
    data['earlier'] = earlier[-4:]
    known = next((e['items'] for e in data['earlier'] if e['key'] == now), None)
    old, new, met = lines_of(data['minutes']), lines_of(md), data.get('met', '')
    data.update(key=now, minutes=md, tries=0, later=0, ask_later=0)
    (day, day_line), line_before, met_before = meeting_day(new, met), meeting_day(old, met)[1], met
    if day and day != met:                           # somebody put the day of the meeting right
        met = day
        data.update(met=met, date=day_shown(met, data['lang']))
    if known:                                        # an undo: the items as they were with these very words
        data.update(copy(known), ask=[], quiet=False)
        let_go(data)
        return True
    asked, own = list(data.get('ask') or []), set()
    still, pairs = {x.text for x in new}, changed_lines(old, new)
    settled, agreed = ({x.text for x in lines if x.kind == 'agreed'} for lines in (old, new))
    voices = voices_named(pairs, new)
    for _, item in every_item(data) if voices else ():         # the block has names without what stands in brackets
        item.update(with_names(item, {voice: owners(who)[0] for voice, who in voices.items()}))

    def judged(item: dict, why: str | bool = True):
        """The AI has to look at it. `why`: 'title' when its line stands under another title now, 'day' when only by when
        an action is to be done is in doubt."""
        if not item.get('gone'):                     # nobody reads that one any more
            again.append(item)
            had = item.get('again')
            item['again'] = 'title' if 'title' in (why, had) else why if had in (None, why) else True

    for was, line in pairs:
        again: list = []
        text = line.text if line else ''
        if was is None:
            if line.kind in ('todo', 'agreed'):
                asked.append({'was': '', 'now': text})
            continue
        same, moved = was.text == text, line is not None and (was.kind, *titles(was)) != (line.kind, *titles(line))
        before = Line(**with_names(vars(was), voices))
        for e in asked if not same else ():          # what the AI is to look at is this line as it is now
            e['now'] = text if e['now'] == was.text else e['now']
        # an action goes by its own row alone; of two rows alike each has one
        mine = next((i for i in data['todo'] if i.get('from') and i['from'][0] == was.text and id(i) not in own), None) \
            if was.kind == 'todo' else None
        stands = bool(mine)                          # an action or an agreement of the block is this line
        if mine:
            own.add(id(mine))
            if line is None or line.kind != 'todo':  # deleted, or done with
                data['todo'] = [i for i in data['todo'] if i is not mine]
            elif not same and not row_changed(mine, before, line, met):
                judged(mine)
            if moved and line.doubt:                 # its title may say now that nobody has to do it any more
                judged(mine, 'title')
            mine['from'][0] = text
        for name, item in every_item(data):
            if item is mine or was.text not in item.get('from', []):
                continue
            top = name in ('headline', 'decisions')
            by_it = top and was.text in settled      # it goes by the agreement, not by the same words elsewhere
            if by_it and was.kind != 'agreed':
                continue
            stands = stands or top
            other_title = moved and (by_it and not agreed_for_sure(line) or (top or name == 'open') and tells(was, line))
            if was.text in (agreed if by_it else still):       # the same words stand in the minutes still
                if other_title and same:
                    judged(item, 'title')
                continue
            others = [x for x in item['from'] if x != was.text]
            item['from'] = [x for x in (text if x == was.text else x for x in item['from']) if x]
            source = '\n'.join(item['from'])
            if name == 'todo':                       # it goes by its own row, unless the date came from this line
                if not holds(f'{item["when"] or ""} {item["what"]}', source, dates_near(source, met)):
                    judged(item)
                elif not has_day(item, item['from'][0], met) and beside_times(was.text) != beside_times(text):
                    judged(item, 'day')              # it may be put off, the old day still named, or have one now
                continue
            if top and not by_it and any(x in agreed and verbatim(item['text'], x) for x in others):
                continue                             # the agreement itself stands, word for word
            if line is None:
                if others or name in ('headline', 'figure'):
                    judged(item)
                else:
                    data[name] = [i for i in data[name] if i is not item]
            elif other_title:
                judged(item, 'title')
            elif item.get('again') or not line_changed(name, item, before.text, text, others, met):
                judged(item)
        if again:
            told = next((e for e in asked if text and e['now'] == text and e['was']), None)
            if told is None:
                told = {'was': was.text, 'now': text}
                asked.append(told)
            if moved:
                told['under'] = [was.under, line.under] if titles(was)[0] != titles(line)[0] else [was.part, line.part]
        if line and line.kind in ('agreed', 'todo') and {'was': '', 'now': text} not in asked \
                and (line.kind != was.kind or not stands and (not same or was.doubt and moved)):
            asked.append({'was': '', 'now': text})   # agreed now, to be done, or put another way: there may be a new item in it
    for name, item in every_item(data) if met != met_before else ():         # 明天 is another day now
        source, words = '\n'.join(item['from']), words_of(item)
        if holds(words, source, dates_near(source, met_before)) and not holds(words, source, near := dates_near(source, met)):
            item['again'] = item.get('again') or ('day' if name == 'todo' and holds(item['what'], source, near) else True)
            asked += [{'was': line_before, 'now': day_line}] if not any(e['now'] == day_line for e in asked) else []
    data['todo'] = by_time(data['todo'], met)
    waits = next((i for _, i in every_item(data) if i.get('again')), None)
    data['ask'] = [e for e in asked if e['now'] or e['was'] and waits][-40:]      # a line that is gone, and nothing with it
    if waits and not data['ask']:
        data['ask'].append({'was': '', 'now': next(iter(waits['from']), '')})
    if data.get('quiet') and data['ask']:            # the AI still owes an answer
        settle(data)
    data['quiet'] = bool(data.get('quiet') and data['ask'])
    let_go(data)
    return True


# --- and what the AI makes of the rest -----------------------------------------------------------

def twins(fresh: list, old: list, name: str) -> dict:
    """index in `fresh` -> the item of the block it is a new version of, one to one: an action item by its row,
    anything else by its lines and its words (two figures may come from one line)."""
    def alike(a: dict, b: dict) -> float:
        if name == 'todo':
            return float(a['from'][:1] == b['from'][:1])
        words, mine, its = likeness(words_of(a), words_of(b)), set(a['from']), set(b['from'])
        return 1 + words if mine == its else words if words >= (0.5 if mine & its else 0.8) else 0

    found, used = {}, set()
    for score, n, k in sorted(((alike(a, b), n, k) for n, a in enumerate(fresh) for k, b in enumerate(old)),
                              key=lambda x: (-x[0], x[1], x[2])):
        if score and n not in found and k not in used:
            found[n] = old[k]
            used.add(k)
    return found


def ask_again(data: dict, ask, log=lambda s: None) -> dict | None:
    """The AI looks at the edits in data['ask']: what is to change in the block (take_in), or None when it gave nothing
    that holds. An item the edits left alone keeps its words, whatever the AI made of it; a new one comes from the
    lines they touched. `data` is only read: colleagues may change the block while the AI is thinking."""
    lang, met, lines = data['lang'], data.get('met', ''), lines_of(data['minutes'])
    label = ('修改前：', '修改後：', '（刪除）', '（新增）') if lang != 'en' else ('Before: ', 'After: ', '(deleted)', '(added)')
    under = (lambda e, n: (f'under “{e["under"][n]}”: ' if lang == 'en' else f'（{e["under"][n]}）') if e.get('under') else '')     # noqa: E731
    edits = '\n\n'.join(f'{label[0]}{under(e, 0)}{e["was"] or label[3]}\n{label[1]}{under(e, 1)}{e["now"] or label[2]}'
                        for e in data['ask']) + '\n'
    own = {name: [i for i in data[name] if not i.get('typed')] for name in LISTS}
    now = for_the_ai({**data, **{name: [i for i in own[name] if not i.get('gone')] for name in LISTS}}, lines)
    raw = answer_of(ask(FOLLOW[language(lang)] + RULES[language(lang)], {
        MINUTES: numbered(lines), EDITS: edits, POINTS: json.dumps(now, ensure_ascii=False, indent=1)}))
    if not raw:
        return None
    top, fig = data['headline'], data.get('figure') or {}
    if not top.get('again'):
        raw['headline'] = now['headline']            # not touched: whatever the AI made of it
    fresh = checked(raw, lines, met, log)
    if top.get('again') and not fresh['headline']:
        return None
    touched = {e['now'] for e in data['ask']} | {x for _, i in every_item(data) if i.get('again') for x in i['from']}
    chart = fresh['figure'] or {}
    look: dict = {'headline': fresh['headline'] if top.get('again') else {},
                  'figure': chart if chart and (fig.get('again') or not fig and touched & set(chart['from'])) else None}
    doubt = {x.text for x in lines if x.kind == 'todo' and x.doubt}
    place, stay = {}, {}                             # id() of an item to look at -> (the one it is a version of, the
    for name in LISTS:                               # one above it); the items the AI kept
        known, look[name], above = twins(fresh[name], own[name], name), [], None
        stay[name] = [i for i in known.values() if not i.get('again')]
        for n, item in enumerate(fresh[name]):
            had = known.get(n)
            more = had and name in ('decisions', 'open') and touched & set(item['from']) - set(had['from'])     # a new line is about it too
            if had and not had.get('gone') and not had.get('again') and not more:
                above = had['id']
            elif had and had.get('gone') or not had and (name != 'todo' or item['from'][0] in doubt) and not touched & set(item['from']):
                continue                             # a colleague deleted it, or nobody asked for it
            else:
                look[name].append(item)
                place[id(item)] = (had, above)
                above = had['id'] if had else above
    right: dict | None = look
    if look['headline'] or look['figure'] or any(look[name] for name in LISTS):
        right = verified(look, lines, lang, met, ask, log, edits)
    if right is None:
        return None
    change: dict = {'items': {i['id']: None for _, i in every_item(data) if i.get('again') and not i.get('gone')}, 'new': []}
    if top.get('again'):
        change['items'][top['id']] = right['headline']
    if right['figure'] and fig:
        change['items'][fig['id']] = right['figure']
    elif right['figure']:
        change['new'].append(('figure', None, right['figure']))
    for name in LISTS:
        for item in right[name]:
            had, above = place[id(item)]
            if had:
                change['items'][had['id']] = item
            else:
                change['new'].append((name, above, item))
        steady = [i for i in own[name] if not i.get('gone') and not i.get('again') and i['id'] not in change['items']]
        for item in steady if name in ('decisions', 'open') else ():       # it is in the other list now, not in both
            if not any(item is x for x in stay[name]) and any(set(x['from']) & set(item['from']) and alike(x['text'], item['text'])
                                                              for x in right['open' if name == 'decisions' else 'decisions']):
                change['items'][item['id']] = None
        over = len(steady) + len(right[name]) - MOST.get(name, 99)
        for item in [i for i in steady if not any(i is x for x in stay[name])][::-1][:max(over, 0)]:
            change['items'][item['id']] = None       # too many: those it left out go
    return change


def take_in(data: dict, change: dict | None):
    """What came of ask_again: into the block, or another try later, and until then only what is sure (settle)."""
    if change is None:
        data['tries'] = data.get('tries', 0) + 1
        data['ask_later'] = time.time() + (LATER[data['tries'] - 1] if data['tries'] <= len(LATER) else 10 ** 9)
        settle(data)
        return
    fresh, waited = [], parts_shown(data) if data.get('quiet') else {}

    def newer(item: dict) -> dict | None:
        new = change['items'].get(item.get('id'), item)
        if new and new is not item:                  # the same item in other words: what colleagues did to it stays
            new = {**new, **{k: item[k] for k in ('id', 'hand', 'gone') if k in item}}
            fresh.append((new, says(item)))
        return new

    for name, above, item in reversed(change['new']):
        fresh.append((item, ''))
        if name == 'figure':
            data['figure'] = data.get('figure') or item
        else:
            data[name].insert(next((n + 1 for n, i in enumerate(data[name]) if i.get('id') == above), 0), item)
    data['headline'] = newer(data['headline']) or {'text': '', 'from': []}
    data['figure'] = newer(data['figure']) if data.get('figure') else None
    for name in LISTS:
        data[name] = [new for i in data[name] if (new := newer(i))]
    headed(data)
    looked_at(data, fresh, waited)


def says(item: dict) -> str:
    return clean(item.get('what') or item.get('text') or '')


def looked_at(data: dict, fresh: list, waited: dict):
    """The edits are dealt with. A line a colleague had put in the block already gives its place to the item the
    minutes now have for it: that one goes on following them. `fresh`: (an item with new words, those it had before);
    `waited`: what the block said while it waited for this. What colleagues typed over that stays on the new words."""
    def now_in_the_minutes(line: str, item: dict, before: str) -> bool:
        """The same words, one of the two perhaps with a few more; not one thing where the other has another."""
        like = likeness(line, says(item))
        return like >= 0.85 and like > likeness(line, before) and not any(e.was and e.now for e in edits_of(line, says(item)))
    for name in ('decisions', 'open', 'todo'):
        new = [(i, before) for i, before in fresh if any(i is x for x in data[name])]
        data[name] = [i for i in data[name] if not (i.get('typed') and any(now_in_the_minutes(says(i), *x) for x in new))]
    for _, item in every_item(data):
        item.pop('again', None)
    data.update(ask=[], tries=0, ask_later=0, quiet=False, todo=by_time(data['todo'], data.get('met', '')))
    number(data)
    now = parts_shown(data) if waited else {}
    for _, item in every_item(data):
        for role, h in (item.get('hand') or {}).items():
            if h['was'] == waited.get((item['id'], role)) and (item['id'], role) in now \
                    and not (h['now'] or '').startswith(h['was'] + '\n'):         # a line under them: let_go()
                h['was'] = now[item['id'], role]
    let_go(data)


MORE_SENTENCES = re.compile(r'[。！？!?；;]|\.\s')


def whole(line: str, most: float) -> str:
    """A line word for word, when it is one sentence, no question, no row of a table, and short enough for the block.
    Of more than one sentence the next may take the first one back."""
    text = tidy(line, 999)
    return text if view.em(text) <= most and '｜' not in text and not MORE_SENTENCES.search(text) else ''


def settle(data: dict):
    """The AI has not answered, or the minutes leave before it does. From here until it has, the block says word for word
    what is sure (as_shown), a new action item at once, and a new agreement when it is one sentence."""
    if not data.get('ask') and not any(i.get('again') for _, i in every_item(data)):
        return
    data['quiet'] = True
    lines, had = lines_of(data['minutes']), [i['from'][0] for i in data['todo'] if i['from'] and not i.get('typed')]
    for row in [x for x in lines if x.kind == 'todo']:
        if row.text in had:
            had.remove(row.text)
        elif not row.doubt:
            data['todo'].append({**own_words(row), 'from': [row.text], 'again': True})
    new = {e['now'] for e in data.get('ask') or [] if not e['was']} - {x for i in data['decisions'] for x in i['from']}
    for line in lines:
        room = sum(not i.get('typed') and not i.get('gone') for i in data['decisions']) < MOST['decisions']
        if line.text in new and line.kind == 'agreed' and agreed_for_sure(line) and room and (text := whole(line.text, 60)):
            data['decisions'].append({'text': text, 'from': [line.text], 'again': True})
            new.remove(line.text)
    number(data)


def has_day(item: dict, text: str, met: str) -> bool:
    """By when the action is to be done stands in this line."""
    return bool(item['when']) and holds(item['when'], text, dates_near(text, met))


def beside_times(text: str) -> list:
    """Every time in a line with the two words before and after it in its clause: what may tell that it is by when."""
    text = one_way(text)
    return [(m[0], cut(CLAUSE.split(text[:m.start()])[-1])[-2:], cut(CLAUSE.split(text[m.end():])[0])[:2]) for m in TIME.finditer(text)]


def as_shown(data: dict) -> dict:
    """The items as the block says them. While the AI owes an answer (`quiet`), what waits for it says what its line says,
    word for word, or nothing: an action item is its row, an agreement or the headline a line that is one sentence and
    stands where things are agreed. The items themselves wait as they were, with what colleagues typed over them."""
    if not data.get('quiet'):
        return data
    data, lines, met = copy(data), lines_of(data['minutes']), data.get('met', '')
    rows = {x.text: x for x in lines if x.kind == 'todo'}
    agreed = {why: [x.text for x in lines if x.kind == 'agreed' and (why is True or agreed_for_sure(x))] for why in (True, 'title')}
    before = {e['now']: e['was'] for e in data.get('ask') or [] if e['was']}
    for item in data['todo']:
        row = rows.get(next(iter(item['from']), '')) if item.get('again') else None
        if row:
            source, seen = '\n'.join(item['from']), before.get(row.text, row.text)
            sure = holds(item['when'] or '', source, dates_near(source, met)) \
                and all(beside_times(before.get(x, x)) == beside_times(x) for x in item['from'])       # of its date, as it was
            own = own_words(row)                     # its row names no time: one of its other lines may
            if times(seen) and item['when'] is not None and not has_day(item, seen, met) and not has_day(item, row.text, met) \
                    and not (item['when'] and dates_near(own['when'] or '', met)):       # 明天, when the meeting's day was put right
                own['when'] = None                   # the AI has seen the time in the row: it is not by when
            as_it_was = item['again'] == 'day' or before.get(row.text) == row.text       # only its day or its title is in doubt
            item.update({**({} if as_it_was else own),
                         'when': item['when'] if sure else own['when'] or (None if times(source) else '')})
    for item, most in [(data['headline'], 44), *((i, 60) for i in data['decisions'])]:
        if item.get('again'):
            item['text'] = next((s for x in item['from'] if x in agreed[item['again']] and (s := whole(x, most))), '')
    data['decisions'] = [i for i in data['decisions'] if i['text']]
    for name in ('numbers', 'open'):
        data[name] = [i for i in data[name] if not i.get('again')]
    data['figure'] = None if (data.get('figure') or {}).get('again') else data.get('figure')
    data['todo'], top = by_time(data['todo'], data.get('met', '')), data['headline']['id']
    if data['headline'].get('again') and not data['headline']['text']:
        for item in data['decisions'] if not with_headline(data) else ():     # one that waits too, word for word
            item.pop('again', None)
        headed(data)
        data['headline'] = {'id': top, **data['headline'], 'text': data['headline']['text'] or view.NB}
    return data


# --- what colleagues change in the block itself --------------------------------------------------

def parts_shown(data: dict) -> dict:
    """(item's id, role) -> this program's own words for it as they are now, for everything the block shows."""
    return {(i, role): own for t in view.layout(as_shown(data)) for row in t.refs for cell in row if cell
            for par in cell[1] for role, ids, own, _ in par for i in ids}


def keep(item: dict, hand: dict):
    """What colleagues typed over the item's words (the block's own: `data`)."""
    if hand or item.get('id') is None:
        item['hand'] = hand
    else:
        item.pop('hand', None)


def let_go(data: dict):
    """The minutes win: what a colleague typed over words that have since changed gives way to the new ones. A line they
    put in under them stays, and what they deleted stays away."""
    shown, kept = parts_shown(data), parts_shown({**data, 'quiet': False})      # what waits for the AI may stay as it was
    for item, ident in [(data, 0)] + [(i, i.get('id')) for _, i in every_item(data)]:
        hand = dict(item.get('hand') or {})
        for role, h in list(hand.items()):
            own = shown.get((ident, role))
            if own is None or h['was'] in (own, kept.get((ident, role))):
                continue
            if not (h['now'] or '').strip():
                hand[role] = {**h, 'was': own}
            elif h['now'].startswith(h['was'] + '\n'):
                hand[role] = {'was': own, 'now': own + h['now'][len(h['was']):]}
            else:
                del hand[role]
                if clean(h['now']) == clean(own):    # the minutes say it too now: an undo there is not to bring it back
                    forget(data, ident, role)
        keep(item, hand)
    top = as_shown(data)['headline'].get('id')
    for item in data['decisions']:                   # one that stood in for the headline (as_shown) is in its list again:
        h = (item.get('hand') or {}).get('text')     # deleted there it is gone, and a line put in under it stays there
        first, *under = (h['now'] or '').split('\n') if h and item['id'] != top else [None]
        if first == '' or under:
            hand = {k: v for k, v in item['hand'].items() if k != 'text'}
            keep(item, {**hand, 'text': {**h, 'now': first}} if first.strip() and first != h['was'] else hand)
            if not first.strip():
                item['gone'] = clean(h['was'])
            for head in [i for _, i in every_item(data) if i['id'] == top] if under else ():
                own = shown.get((top, 'text'), '')
                now = (head.get('hand') or {}).get('text') or {'was': own, 'now': own}
                keep(head, {**(head.get('hand') or {}), 'text': {**now, 'now': '\n'.join([now['now'] or '', *under])}})


def forget(data: dict, ident: int, role: str):
    for e in data.get('earlier') or []:
        for _, i in every_item(e['items']):
            if i.get('id') == ident:
                keep(i, {k: h for k, h in (i.get('hand') or {}).items() if k != role})


def on_top(base: str, ours: str, theirs: str) -> str:
    """A colleague's change to words this program was about to change too: both, or only theirs when it is the same place."""
    (a, b, c), (x, y, z) = doc_sync.edit_span(base, ours), doc_sync.edit_span(base, theirs)
    if b <= x:
        return ours[:c] + base[b:x] + theirs[x:]
    return theirs[:z] + base[y:a] + ours[a:] if y <= a else theirs


def type_over(item: dict, part: list, now: str | None, shown: dict) -> list:
    """A colleague made `now` of the words `part` stood for (None: deleted them). The part as the Doc has it from here."""
    role, ids, own, was = part
    if item.get('typed') and role in ('text', 'what'):
        item[role] = now or ''                       # their own line
        return [role, ids, now, now]
    here, had = shown.get((ids[0], role), own), (item.get('hand') or {}).get(role) or {}
    there = had['now'] if had.get('was') == here else here                    # what the block says there by now
    want = on_top(was, there, now) if there != was and was and now else now   # not in the Doc yet: on top of that
    hand = {**(item.get('hand') or {}), role: {'was': here, 'now': want}}
    if want == here:
        del hand[role]
    keep(item, hand)
    return [role, ids, here, now]


def alike(a: str, b: str) -> bool:
    """One line in other words, not another line."""
    m = difflib.SequenceMatcher(None, cut(a), cut(b), autojunk=False)
    return m.ratio() >= 0.4 or m.find_longest_match().size >= 3


def side_by_side(old: list, new: list, pair) -> list:
    """The lines of a cell as they were and as a colleague left them: (index or None, index or None), top to bottom.
    Lines that stayed go together, and in what is left, in order, the ones most alike that `pair` allows."""
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == 'equal':
            out += zip(range(i1, i2), range(j1, j2))
            continue
        m, n = i2 - i1, j2 - j1
        best = [[(0.0, 'end')] * (n + 1) for _ in range(m + 1)]
        for i in range(m, -1, -1):
            for j in range(n, -1, -1):
                ways = [(best[i + 1][j][0], 'old')] if i < m else []
                ways += [(best[i][j + 1][0], 'new')] if j < n else []
                if i < m and j < n and pair(old[i1 + i], new[j1 + j]):
                    ways.append((best[i + 1][j + 1][0] + 0.01 + likeness(old[i1 + i], new[j1 + j]), 'both'))
                best[i][j] = max(ways, key=lambda w: w[0], default=(0.0, 'end'))
        i = j = 0
        while (way := best[i][j][1]) != 'end':
            out.append((i1 + i if way != 'new' else None, j1 + j if way != 'old' else None))
            i, j = i + (way != 'new'), j + (way != 'old')
    return out


def divided(was: str, now: str, at: int) -> int:
    """Where the second part of a line begins after a change (the names behind an open question); it was at `at`."""
    if now.endswith(was[at:]):
        return len(now) - len(was) + at
    if now.startswith(was[:at]):
        return at
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes():
        if i2 > at:
            return j1 + at - i1 if tag == 'equal' else j2
    return len(now)


def heard(data: dict, doc: dict):
    """What colleagues changed in the block itself, kept on the very item: other words are printed as they typed them
    (`hand`), a line they put in is an item of its own (`typed`), one they deleted stays away (`gone`). A table whose rows
    they changed, or that they deleted, is theirs (`theirs`), never drawn again; when all of them are gone, the block is."""
    if not data.get('sent') and not data.get('sending'):
        return                                       # never drawn in a Doc
    there, theirs = view.seen(doc), data['theirs']
    arrived(data, doc, there)
    data['gone'] = not there and bool(data.get('sent') or data.get('gone'))
    if data['gone']:
        return
    for name in list(data['sent']):
        table = there.get(name)
        if table is None:
            theirs[name] = None
        elif table.shape != data['shape'][name]:
            theirs[name] = {'said': table.said, 'shape': table.shape}
        else:
            theirs.pop(name, None)                   # the rows are as they were drawn (again)
            if table.said != data['drawn'][name]:
                read_cells(data, name, table.said)
                data['drawn'][name] = table.said


def read_cells(data: dict, name: str, said: list):
    """The cells of one table that do not say any more what they were given."""
    items, shown, added = {0: data, **{i['id']: i for _, i in every_item(data)}}, parts_shown(data), []
    sent, refs = data['sent'][name], data['refs'][name]
    for r, row in enumerate(said):
        for k, words_there in enumerate(row):
            if words_there is None or words_there == data['drawn'][name][r][k]:
                continue
            of, parts = refs[r][k]
            old = [p for w, p in zip(sent[r][k], parts) if w.strip()] or parts[:1]
            new = [w for w in words_there if w.strip()]
            if new == [w for w in sent[r][k] if w.strip()]:
                continue                             # an empty line, nothing else
            data['earlier'] = []                     # an undo in the minutes does not undo this
            now = read_list(of, old, new, items, shown, added, r) if of else read_parts(old, new, items, shown)
            sent[r][k], refs[r][k] = new or [''], [of, now]
    for line in added:
        put_in(data, name, line, items)
    if added:                                        # what the lines put in are of, as the block prints them
        there = {p[1][0]: par for t in view.layout(as_shown(data)) for row in t.refs for c in row if c and c[0]
                 for par in c[1] for p in par[:1]}
        for line in added:
            line['parts'][:] = there.get(line['id']) or line['parts']
    for of in ('decisions', 'open', 'todo'):
        data[of] = [i for i in data[of] if not (i.get('typed') and i.get('gone'))]


def printed(parts: list) -> str:
    return ''.join(p[3] or '' for p in parts)


def read_parts(old: list, new: list, items: dict, shown: dict) -> list:
    """A cell with a few things in it (a figure, and what it counts): every line belongs to one of them. Returns what
    each line is of."""
    parts = [par[0] for n, par in enumerate(old) if par[0] not in [x[0] for x in old[:n]]]
    whose: list = []
    for i, j in side_by_side([line for part in parts for line in (part[3] or '').split('\n')], new, lambda a, b: True):
        if j is not None:
            owners_of = [part for part in parts for _ in (part[3] or '').split('\n')]
            whose.append(owners_of[i] if i is not None else whose[-1] if whose else parts[0])
    left = {}
    for n, part in enumerate(parts):
        text = '\n'.join(line for line, of in zip(new, whose) if of is part) if any(of is part for of in whose) else None
        text = text.lstrip(view.NB) if text and part[0].startswith('figure:') else text       # without the bar itself
        left[n] = part
        for ident in part[1] if text != part[3] else ():
            left[n] = type_over(items[ident], part, text, shown) if ident in items else [*part[:3], text]
    return [[next(left[n] for n, part in enumerate(parts) if part is of)] for of in whose] or [[left[0]]]


def read_list(of: str, old: list, new: list, items: dict, shown: dict, added: list, r: int) -> list:
    """A cell of agreements, open questions or actions: every line is an item. The lines put in go to `added`: one may
    have been cut somewhere else in the table."""
    titled, now, above = old[0][0][1] == [0], [], {'id': None}
    count = next((p[1][3] for p in old if len(p) > 1 and p[1][0] == 'more' and p[1][3]), None)     # ＋1 件: still behind the
    pairs = side_by_side([printed(p) or p[0][2] for p in old], new, lambda a, b: alike(a, b) or    # words typed over its line
                         bool(count) and a.endswith(count) and b.endswith(count))
    first = [next((n for n, pair in enumerate(pairs) if pair[side] is not None), None) for side in (0, 1)]
    if titled and None not in first and None in pairs[first[0]] and None in pairs[first[1]]:
        pairs[min(first)] = (0, 0)                   # the title in quite other words
        del pairs[max(first)]
    for i, j in pairs:
        parts = old[i] if i is not None else []
        ident = parts[0][1][0] if parts else None
        item = items.get(ident)
        if j is None:
            if ident == 0:
                type_over(item, parts[0], None, shown)
            elif item and not new and not titled and i == 0:     # an action's words were taken out: its row stands
                now = [[type_over(item, p, '', shown) for p in parts]]
            elif item and not item.get('gone'):
                role, _, own, was = parts[0]
                item['gone'] = clean(printed(parts) or own)
                if not was:                          # an action whose words had been taken out: another line has its place
                    keep(item, {r_: h for r_, h in (item.get('hand') or {}).items() if r_ != role})
            continue
        line = new[j]
        if not parts or item is None and line != printed(parts):
            parts = []
            above = {'id': None, 'of': of, 'above': above, 'words': line, 'parts': parts, 'row': r, 'cell': [p[0][1][0] for p in old]}
            added.append(above)
        elif item and line != printed(parts):
            at = divided(printed(parts), line, len(parts[0][3] or '')) if len(parts) > 1 else len(line)
            parts = [type_over(item, p, words, shown) if words != p[3] else p for p, words in zip(parts, (line[:at], line[at:]))]
        if parts and item:
            above = {'id': ident or None}
        now.append(parts)
    return now or [[[*old[0][0][:3], None]]]


def put_in(data: dict, name: str, line: dict, items: dict):
    """A line a colleague put into a list: one that was cut somewhere else in the table, or one of their own. Among the
    action items it takes the date and the people of the row it stands in."""
    of, role = line['of'], 'what' if line['of'] == 'todo' else 'text'
    lists = ('todo',) if of == 'todo' else ('decisions', 'open')
    item = next((i for name_ in lists for i in data[name_] if i.get('gone') == clean(line['words'])), None)
    if item:
        for name_ in lists:
            data[name_] = [i for i in data[name_] if i is not item]
        del item['gone']
    else:
        data['n'] += 1
        item = items[data['n']] = {'id': data['n'], role: line['words'], 'from': [], 'typed': True}
    if of == 'todo':
        who = data['refs'][name][line['row']][1][1]
        beside = [i for par in who for part in par for i in part[1]]
        if item['id'] not in beside:
            now = {i['id']: i for i in as_shown(data)['todo']}
            like = next((now[i] for i in beside if i in now), None) or {'when': '', 'who': []}
            as_row(item, like, data['lang'])
    at = next((n + 1 for n, i in enumerate(data[of]) if i['id'] == line['above']['id']), None)
    if at is None:                                   # nothing above it in its cell: on top of what the cell had
        at = next((n for n, i in enumerate(data[of]) if i['id'] in line['cell']), 0)
    data[of].insert(at, item)
    line['id'] = item['id']
    line['parts'].append([role, [item['id']], item[role], line['words']])


def as_row(item: dict, like: dict, lang: str):
    """The action item reads the date and the people of another one, in whose row a colleague put it."""
    if item.get('typed'):
        item.update({'when': like['when'], 'who': list(like['who'])})
    own, its, hand = view.own_row(item, lang), view.own_row(like, lang), dict(item.get('hand') or {})
    for role in ('when', 'who'):
        h = (like.get('hand') or {}).get(role) or {}
        words = h['now'] if h.get('was') == its[role] else its[role]
        hand[role] = {'was': own[role], 'now': words}
        if words == own[role]:
            del hand[role]
    keep(item, hand)


# --- the block in the Doc ------------------------------------------------------------------------

DRAWN = ('sent', 'shape', 'refs')                    # of every table in the Doc: its words as they were given (or a
                                                     # colleague left them), its rows, what the words are of


def tables(data: dict) -> list:
    """The block's tables as they should read now: one whose rows a colleague changed as they left it, one they deleted
    not at all, and none when they deleted the block."""
    made, theirs, out = {t.name: t for t in view.layout(as_shown(data))}, data.get('theirs') or {}, []
    if theirs.get('chart') and 'figures' not in (data.get('sent') or {}):
        made.pop('figures', None)                    # they stand beside the bars of the chart a colleague keeps
    for name in view.ORDER if not data.get('gone') else ():
        if name in theirs:
            out += [view.as_left(made.get(name) or view.bare(name), theirs[name])] if theirs[name] else []
        elif name in made:
            out.append(made[name])
    return out


def for_a_copy(md_path: Path, md: str = '', final: bool = False) -> list:
    """The tables for a copy of the minutes: the preview, or a Word file made from `md` (minutes edited outside the app:
    names, dates and figures at least follow). `final`: nothing changes in it later, so what still waits for the AI
    says what is sure (settle)."""
    def made() -> list:
        data = read(md_path)
        if data and md:
            follow(data, md)
        if data and final:
            settle(data)
        return tables(data) if data else []
    return safely(made, otherwise=[])


def sending(data: dict, wanted: list, doc: dict | None = None, waiting: list = ()):
    """What the Doc is about to say, kept (and written down) before it is sent: when no answer comes back, the next look
    at the Doc tells whether it arrived, and this program's own words are never taken for a colleague's (arrived)."""
    new = {t.name: t for t in wanted if t.name not in waiting and t.name not in data['theirs']}
    was = {n: said for n, said in (data.get('sent') or {}).items() if n not in new and (n in waiting or n in data['theirs'])}
    data['sending'] = {'revision': (doc or {}).get('revisionId', ''), **{
        k: {n: {'sent': new[n].said, 'shape': new[n].shape, 'refs': new[n].refs}[k] if n in new else data[k][n]
            for n in view.ORDER if n in new or n in was} for k in DRAWN}}


def drew(data: dict, doc: dict | None):
    """The Doc has taken what was sent. `drawn`: how it reads every line back, which is what a colleague's change is told
    by; words that are not what was sent were typed since, and heard() finds them. `doc`: None when it cannot be read."""
    new, there = data.pop('sending'), view.seen(doc) if doc else {}
    bare = lambda said: [re.sub(r'\s+', '', w) for w in said if w.strip()]                     # noqa: E731
    drawn = {}
    for n, said in new['sent'].items():
        table = there.get(n)
        drawn[n] = said if n not in data['theirs'] else data['drawn'][n]
        if table and table.shape == new['shape'][n] and n not in data['theirs']:
            drawn[n] = [[c if c is None or bare(c) != bare(got) else got for c, got in zip(*rows)] for rows in zip(said, table.said)]
    data.update({k: new[k] for k in DRAWN}, drawn=drawn)


def arrived(data: dict, doc: dict, there: dict):
    """A change was sent and no answer came back (the network, a crash): whether the Doc has it shows in its words."""
    out = data.pop('sending', None)
    if not out or doc.get('revisionId') == out['revision']:
        return
    flat = lambda said: '\n'.join(line for row in said or [] for cell in row if cell for line in cell)     # noqa: E731
    had = data.get('sent') or {}
    names = {*there, *out['sent'], *had}
    like = lambda said: sum(likeness(flat(there[n].said if n in there else None), flat(said.get(n))) for n in names)   # noqa: E731
    if like(out['sent']) > like(had):
        data.update({k: out[k] for k in DRAWN}, drawn=copy(out['sent']))


def uploading(md_path: Path):
    """The whole document is about to be uploaded (md_to_gdoc.py), by the app or by hand: what its block says."""
    data = read(md_path)
    if data and not data.get('gone'):
        follow(data, md_path.read_text(encoding='utf-8'))
        sending(data, tables(data))
        write(md_path, data)


def remember(data: dict, doc: dict | None) -> bool:
    """The block has just been drawn with the whole document (the minutes were uploaded); `doc` None when it could not
    be read back. False when the Doc does not have it: then it is left alone."""
    wanted = tables(data)
    if not wanted:
        return True
    sending(data, wanted)
    drew(data, doc)
    data['gone'] = doc is not None and not view.ours(doc)
    return not data['gone']


def touched(data: dict, doc: dict) -> bool:
    """Someone changed the block itself in the Doc since it was drawn (or a change of this program's got no answer)."""
    trial = copy(data)
    heard(trial, doc)
    return trial != copy(data)


def pending(data: dict) -> bool:
    """The Doc's block does not say yet what it should."""
    if data.get('gone') or not data.get('sent'):
        return False
    want = {t.name: t.said for t in tables(data) if t.name not in data['theirs']}
    have = {n: said for n, said in data['sent'].items() if n not in data['theirs']}
    return want.keys() != have.keys() or not all(view.same(want[n], have[n]) for n in want)


def requests(data: dict, doc: dict, quotes: list) -> tuple[list, list]:
    """(what to send so the Doc's block says what it should, the tables that wait for an open comment)."""
    return view.changes(doc, tables(data), data['sent'], view.seen(doc), list(data['theirs']), quotes, data['lang'])


def stumbled(md_path: Path, md: str):
    """Something went wrong with the key points of these minutes that no rule foresaw: they are looked at again when the
    minutes change, or in an hour, and not at every look at the Doc."""
    data = read(md_path)
    if data:
        data['odd'] = [key(md), time.time() + 3600]
        write(md_path, data)


def behind(data: dict, md: str, doc: dict | None = None) -> bool:
    """Something is left to do: the minutes changed, someone changed the block itself, the AI has not looked at an
    edit yet, or the Doc does not say yet what it should. What had to wait is tried again when its time comes."""
    odd = data.get('odd') or ['', 0]
    if odd[0] == key(md) and time.time() < odd[1]:
        return False
    if doc and touched(data, doc):
        return True
    if data.get('gone'):
        return False
    now = time.time()
    return key(md) != data['key'] or bool(data.get('ask')) and now >= data.get('ask_later', 0) \
        or now >= data.get('later', 0) and pending(data)
