"""Checks for the key points on top of the minutes (key_points.py, key_points_view.py): what the AI picks is only
trusted as far as the minutes bear it out, the block follows the minutes, colleagues' own changes in it stay, and the
Doc's tables are changed the way Google does it (docsim.py). The meeting, its people and its numbers are made up.

Run: python3 -m unittest discover -s tests
"""
import copy
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('VINUTES_LANG', 'zh-TW')
os.environ.setdefault('MINUTES_HOME', tempfile.mkdtemp(prefix='minutes-test-'))
os.environ.setdefault('VINUTES_LOG_DIR', os.path.join(os.environ['MINUTES_HOME'], 'logs'))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import auto_minutes  # noqa: E402
import doc_sync as ds  # noqa: E402
import docsim  # noqa: E402
import key_points as kp  # noqa: E402
import key_points_view as view  # noqa: E402
import minutes_app  # noqa: E402
import minutes_html  # noqa: E402
from test_app import fake_doc  # noqa: E402

MD = '''# 線上商店改版 週會

# 會議紀錄

## 一、會議基本資料

- **會議時間**：2026/10/07（三）14:00～15:00
- **與會人員**：王小明、陳小華、林大同

## 二、會議目的

確認線上商店改版的進度，並決定下個月的活動檔期。

## 三、討論重點

### （一）訂單成效

9 月累積訂單 2,480 筆，達成率 124%，目標是 2,000 筆。官網 1,240 筆、App 860 筆、門市 380 筆。

### （二）改版時程

購物車頁面 10/14 先換新版的結帳按鈕，其他頁面 11 月再換。是否加開夜間客服還要再評估，由林大同決定。

## 四、初步共識

1. 官網改用會員系統登入，訪客不能直接結帳。
2. 雙十一活動提前到 11/8 開跑。
3. 退貨申請改由客服統一處理。

## 五、行動方案

| 編號 | 追蹤事項 | 負責 | 說明與執行方向 |
|---|---|---|---|
| 1 | 更換結帳按鈕 | 王小明 | 10/14 前先換購物車頁面的結帳按鈕，其他頁面 11 月再換。 |
| 2 | 寄報價單 | 陳小華 | 10/14 前寄報價單給客戶。 |
| 3 | 活動頁面初稿 | 陳小華 | 10/21 前完成雙十一活動頁面初稿。 |
| 4 | 夜間客服評估 | 林大同 | 評估是否加開夜間客服。 |
| 5 | 整理退貨流程 | 王小明、林大同 | 把退貨流程寫成一頁說明。 |
| 6 | 更新商品照片 | 王小明 | 更新 20 件商品的照片。 |

## 六、下次會議

下次會議 10/14（三）14:00。
'''
AI = {
    'headline': {'text': '9 月訂單達成率 124%', 'from': [10]},
    'numbers': [{'value': '2,480', 'unit': '筆', 'label': '9 月累積訂單', 'from': [10]},
                {'value': '124', 'unit': '%', 'label': '達成率', 'from': [10]}],
    'figure': {'type': 'bar', 'title': '各通路訂單數', 'unit': '筆', 'from': [10],
               'items': [{'label': '官網', 'value': 1240}, {'label': 'App', 'value': 860}, {'label': '門市', 'value': 380}]},
    'decisions': [{'text': '官網改用會員系統登入', 'from': [14]}, {'text': '雙十一活動提前到 11/8 開跑', 'from': [15]},
                  {'text': '退貨申請改由客服統一處理', 'from': [16]}],
    'open': [{'text': '是否加開夜間客服', 'who': '林大同', 'from': [12]}],
    'todo': [{'row': 19, 'when': '10/14', 'who': ['王小明'], 'what': '更換購物車頁面的結帳按鈕', 'from': [19]},
             {'row': 20, 'when': '10/14', 'who': ['陳小華'], 'what': '寄報價單給客戶', 'from': [20]},
             {'row': 21, 'when': '10/21', 'who': ['陳小華'], 'what': '完成雙十一活動頁面初稿', 'from': [21]},
             {'row': 22, 'when': '', 'who': ['林大同'], 'what': '評估是否加開夜間客服', 'from': [22]},
             {'row': 23, 'when': '', 'who': ['王小明', '林大同'], 'what': '把退貨流程寫成一頁說明', 'from': [23]},
             {'row': 24, 'when': '', 'who': ['王小明'], 'what': '更新 20 件商品的照片', 'from': [24]}]}
FINE = '{"fix": [], "drop": []}'
PHOTOS = '| 6 | 更新商品照片 | 王小明 | 更新 20 件商品的照片。 |\n'       # the last action item: deleted, or one more under it
MET = '2026-10-07'


class Points(unittest.TestCase):
    """A meeting whose key points were picked by a stand-in AI."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='points-'))
        self.md_path = self.root / '20261007_線上商店改版週會_會議紀錄.md'
        self.md_path.write_text(MD, encoding='utf-8')
        self.asked, self.answers, self.logged = [], [], []

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def ask(self, prompt, files):
        self.asked.append((prompt, files))
        answer = self.answers.pop(0) if self.answers else ''
        return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)

    def picked(self, answer=None, *more, md: str = MD, met: str = MET) -> dict:
        self.md_path.write_text(md, encoding='utf-8')
        self.answers = [answer or AI, *(more or [FINE])]
        kp.make(self.md_path, 'zh-TW', met, self.ask, self.logged.append)
        return kp.read(self.md_path)

    def changed(self, **fields) -> dict:
        return {**copy.deepcopy(AI), **fields}

    @staticmethod
    def at(md: str) -> dict:
        """The stand-in's answer for other minutes: its line numbers moved to where the same lines are in them."""
        now = [x.text for x in kp.lines_of(md)]
        where = {n: now.index(x.text) + 1 for n, x in enumerate(kp.lines_of(MD), 1) if x.text in now}

        def moved(value, name=''):
            if isinstance(value, dict):
                return {k: moved(v, k) for k, v in value.items()}
            if isinstance(value, list):
                return [moved(v, name) for v in value]
            return where.get(value, value) if name in ('from', 'row') else value
        return moved(AI)

    @staticmethod
    def todo(data: dict) -> list:
        return [(i['when'], '、'.join(i['who']), i['what']) for i in data['todo']]


class Picking(Points):
    def test_the_minutes_are_shown_to_the_ai_line_by_line(self):
        lines = kp.lines_of(MD)
        self.assertEqual(lines[9].text, '9 月累積訂單 2,480 筆，達成率 124%，目標是 2,000 筆。官網 1,240 筆、App 860 筆、門市 380 筆。')
        self.assertEqual([x.kind for x in lines[13:16]], ['agreed'] * 3)
        rows = [x for x in lines if x.kind == 'todo']
        self.assertEqual([(x.title, x.owner) for x in rows[:2]], [('更換結帳按鈕', '王小明'), ('寄報價單', '陳小華')])
        self.assertEqual(rows[1].text, '寄報價單｜陳小華｜10/14 前寄報價單給客戶。')
        self.assertIn('[20] 寄報價單｜陳小華', kp.numbered(lines))

    def test_what_holds_goes_in_as_picked(self):
        data = self.picked()
        self.assertEqual(data['headline']['text'], '9 月訂單達成率 124%')
        self.assertEqual([n['value'] for n in data['numbers']], ['2,480', '124'])
        self.assertEqual([i['value'] for i in data['figure']['items']], [1240, 860, 380])
        self.assertEqual(len(data['decisions']), 3)
        self.assertEqual(data['open'][0]['who'], '林大同')
        self.assertEqual(self.todo(data)[:3], [('10/14', '王小明', '更換購物車頁面的結帳按鈕'), ('10/14', '陳小華', '寄報價單給客戶'),
                                              ('10/21', '陳小華', '完成雙十一活動頁面初稿')])
        self.assertEqual(data['date'], '10/7（三）')
        self.assertEqual(len(self.asked), 2)                             # picked once, checked once
        self.assertIn('[10] 9 月累積訂單', self.asked[0][1][kp.MINUTES])
        self.assertIn('todo-1', self.asked[1][1][kp.POINTS])

    def test_a_figure_or_a_date_its_lines_do_not_have_is_left_out(self):
        ai = self.changed(numbers=[{'value': '2,840', 'unit': '筆', 'label': '9 月累積訂單', 'from': [10]},
                                   {'value': '124', 'unit': '%', 'label': '達成率'}],       # no line named
                          decisions=[{'text': '雙十一活動提前到 11/9 開跑', 'from': [15]}, {'text': '官網改用會員系統登入', 'from': [14]}])
        ai['figure']['items'][0]['value'] = 1420
        ai['todo'][2]['when'] = '10/28'
        data = self.picked(ai)
        self.assertEqual((data['numbers'], data['figure']), ([], None))
        self.assertEqual([i['text'] for i in data['decisions']], ['官網改用會員系統登入'])
        self.assertIn(('10/21', '陳小華', '完成雙十一活動頁面初稿'), self.todo(data))    # the one date its row has

    def test_every_action_item_is_there_and_falls_back_to_its_own_words(self):
        ai = self.changed(todo=[AI['todo'][0], {**AI['todo'][1], 'who': ['王小明'], 'what': '寄 3 份報價單給客戶'}])
        data = self.picked(ai)
        self.assertEqual(len(data['todo']), 6)
        self.assertIn(('10/14', '陳小華', '寄報價單'), self.todo(data))      # the wrong person and an invented 3
        self.assertIn(('', '王小明、林大同', '整理退貨流程'), self.todo(data))  # left out by the AI

    def test_action_items_are_in_order_of_time_over_the_new_year_too(self):
        md = MD.replace('10/21 前完成', '1/5 前完成').replace('10/14 前寄', '12 月底前寄')
        ai = self.changed()
        ai['todo'][2]['when'], ai['todo'][1]['when'] = '1/5', '12 月底'
        ai['todo'].insert(0, ai['todo'].pop(2))
        data = self.picked(ai, md=md)
        self.assertEqual([i['when'] for i in data['todo']], ['10/14', '12 月底', '1/5', '', '', ''])

    def test_dates_in_english_minutes(self):
        for text, source, good in (('9/15', 'Final by September 15.', True), ('9/15', 'due 15 Sept. 2026', True),
                                   ('October 6', 'Launch on 10/6', True), ('9/16', 'Final by September 15.', False),
                                   ('9/12', 'Separate 12 orders', False), ('3/20', 'since March 2026', False)):
            self.assertEqual(kp.holds(text, source), good, (text, source))
        items = [{'when': w} for w in ('October 6', 'early October', 'Sep 30', '', 'November', '10/1')]
        self.assertEqual([i['when'] for i in kp.by_time(items, '2026-09-08')],
                         ['Sep 30', 'early October', '10/1', 'October 6', 'November', ''])

    def test_no_headline_that_holds_leaves_the_minutes_without_key_points(self):
        wrong = self.changed(headline={'text': '9 月訂單達成率 142%', 'from': [10]})
        self.assertEqual(self.picked(wrong, wrong), {})
        self.assertEqual(len(self.asked), 2)                             # asked twice, then no more
        self.assertFalse(kp.path_of(self.md_path).exists())
        self.asked.clear()
        self.assertEqual(self.picked('抱歉，我沒有辦法', AI, FINE)['headline']['text'], '9 月訂單達成率 124%')

    def test_the_second_look_puts_right_and_leaves_out(self):
        data = self.picked(AI, {'fix': [{'id': 'todo-1', 'what': '先換購物車頁面的結帳按鈕'}, {'id': 'todo-2', 'when': '10/31'},
                                        {'id': 'todo-3', 'who': ['林大同']}],
                                'drop': [{'id': 'decisions-3'}, {'id': 'open-1'}, {'id': 'todo-5'}]})
        self.assertEqual(self.todo(data)[0], ('10/14', '王小明', '先換購物車頁面的結帳按鈕'))
        self.assertEqual(self.todo(data)[1][0], '10/14')                 # 10/31 is not in the minutes: refused
        self.assertEqual(self.todo(data)[2][1], '陳小華')
        self.assertEqual(len(data['decisions']), 2)
        self.assertEqual(data['open'], [])
        self.assertIn(('', '王小明、林大同', '整理退貨流程'), self.todo(data))   # an action item is never dropped

    def test_what_nobody_checked_does_not_go_out(self):
        self.assertEqual(self.picked(AI, '', '好的'), {})
        self.assertIn('key points: nobody checked them', self.logged)
        self.assertTrue(self.picked(AI, '', FINE))                       # one more try

    def test_a_flow_and_what_is_no_chart(self):
        steps = [{'label': '會員登入', 'note': '訪客不能直接結帳'}, {'label': '下單', 'note': ''}, {'label': '出貨', 'note': ''}]
        data = self.picked(self.changed(figure={'type': 'flow', 'title': '訂購流程', 'steps': steps, 'from': [14]}))
        self.assertEqual([s['label'] for s in data['figure']['steps']], ['會員登入', '下單', '出貨'])
        for figure in ({'type': 'flow', 'title': '訂購流程', 'steps': steps[:2], 'from': [14]},
                       {'type': 'pie', 'title': '占比', 'items': AI['figure']['items'], 'from': [10]},
                       {**AI['figure'], 'items': AI['figure']['items'][:2]}, 'bar', None):
            self.assertIsNone(self.picked(self.changed(figure=figure))['figure'], figure)

    def test_small_things_the_ai_does_not_write_the_way_they_are_printed(self):
        steps = [{'label': '會員登入', 'note': '先會員登入'}, {'label': '下單', 'note': '下單後|不能改'}, {'label': '出貨', 'note': ''}]
        md = MD.replace('9 月累積訂單 2,480 筆', '9 月累積訂單 2,480 多筆')
        data = self.picked(self.changed(numbers=[{'value': '2,480 多', 'unit': '筆', 'label': '9 月累積訂單', 'from': [10]}],
                                        figure={'type': 'flow', 'title': '訂購流程', 'steps': steps, 'from': [14]}), md=md)
        self.assertEqual((data['numbers'][0]['value'], data['numbers'][0]['unit']), ('2,480', '多筆'))
        self.assertEqual([s['note'] for s in data['figure']['steps']], ['', '下單後|不能改', ''])

    def test_words_too_long_for_their_place_end_between_two_words(self):
        self.assertEqual(kp.tidy('Share of the video budget held back until spring', 14), 'Share of the video budget')
        self.assertEqual(kp.tidy('new sign-ups', 8), 'new sign-ups')                 # six letters are not six characters
        self.assertEqual(kp.tidy('9 月累積訂單筆數含門市與外送平台', 8), '9 月累積訂單筆數')
        self.assertEqual(kp.tidy('**已完成。**'), '已完成')

    def test_two_people_who_decide_have_a_tag_each(self):
        ai = self.changed()
        ai['open'][0]['who'] = '林大同、王小明'
        block = {t.name: t for t in kp.tables(self.picked(ai, md=MD.replace('由林大同決定', '由林大同、王小明決定')))}
        look = lambda pars: {r.text.strip(view.NB): (r.back, r.ink) for p in pars for r in p.runs if r.back}   # noqa: E731
        deciding = look(block['points'].rows[0][1].pars)
        acting = look([p for row in block['todo'].rows for c in row if c for p in c.pars])
        self.assertEqual(sorted(deciding), ['林大同', '王小明'])
        self.assertEqual(deciding, {name: acting[name] for name in deciding})      # in the colours they have below

    def test_the_names_of_the_steps_stay_on_one_line(self):
        for n, letters in ((3, 8), (4, 8), (5, 6)):
            t = view.flow({'id': 1, 'title': 'A', 'steps': [{'label': chr(0x5831) * letters, 'note': ''}] * n})
            box, name = t.rows[1][1], t.rows[1][1].pars[0].runs[0]
            self.assertLess(letters * name.size, (t.widths[1] - box.pad[1] - box.pad[3]) / 20, (n, name.size))
            self.assertEqual(sum(t.widths), view.WIDE)
        t = view.flow({'id': 1, 'title': 'A', 'steps': [{'label': 'Support checks', 'note': ''}] * 5})
        self.assertEqual(t.rows[1][1].pars[0].runs[0].size, 11.5)          # two words may be two lines

    def test_a_long_time_gets_a_wider_column(self):
        data = self.picked()
        self.assertEqual(kp.tables(data)[3].widths[0], 1350)
        data['todo'][0]['when'] = '2027 年 1、2 月'
        self.assertGreater(kp.tables(data)[3].widths[0], 1800)
        self.assertEqual(sum(kp.tables(data)[3].widths), view.WIDE)

    def test_dates_and_figures_are_compared_as_what_they_are(self):
        for text, source, good in (
                ('1/15', '2027/1/15 前完成初稿', True), ('1/15', '2027 年 1 月 15 日前完成', True), ('1/15', '元月十五日前完成', True),
                ('10/15', '10 月 14、15 日辦說明會', True), ('10/16', '10/14-16 三天', True), ('10 月底', '十月底前完成', True),
                ('6 月', '五、六月各辦一場', True), ('10 件', '10/7（三）前寄出', False), ('7 家', '10/7（三）前寄出', False),
                ('3 月', '每週三月會報告', False), ('3 月', '三個月內完成', False), ('10/9', '本週五前寄出', False)):
            self.assertEqual(kp.holds(text, source), good, (text, source))
        for text, source, good in (('10/9', '本週五前寄出', True), ('10/17', '17 日說明會前寄出', True), ('11/17', '17 日說明會前寄出', False),
                                   ('11/5', '5 號前寄出', True), ('11/17', '下個月 17 日前寄出', True), ('10/17', '17 日內寄出', False)):
            self.assertEqual(kp.holds(text, source, kp.dates_near(source, MET)), good, (text, source))

    def test_words_that_only_look_like_a_time(self):
        for text, times in (('每週一次回報進度', []), ('一週五天到班', []), ('每週五篇貼文', []), ('每週一回報進度', ['每週一']), ('每個週三開會', ['每個週三']),
                            ('下個週一寄出', ['下個週一']), ('雙十十月檔期', []), ('三十十日', []), ('We may send the quote', []),
                            ('partners may join', []), ('May we send it?', []), ('by May we launch', ['May']), ('in May and June', ['May', 'June']),
                            ('Launch in May.', ['May']), ('by May 5', ['5/5']), ('每週五支付貨款', ['每週五']), ('每週一回', [])):
            self.assertEqual(kp.times(text), times, text)
        self.assertEqual(kp.dates_near('每週一次', MET), set())

    def test_headings_that_say_the_opposite(self):
        kinds = lambda md: {k: sum(x.kind == k for x in kp.lines_of(md)) for k in ('agreed', 'todo')}       # noqa: E731
        for old, new, agreed, todo in (('四、初步共識', '四、結論', 3, 6), ('四、初步共識', '四、決定事項', 3, 6), ('四、初步共識', '四、尚未決議', 0, 6),
                                       ('四、初步共識', '四、待確認事項', 0, 6), ('五、行動方案', '五、已完成的行動方案', 3, 0),
                                       ('五、行動方案', '五、待完成事項', 3, 6), ('## 四、初步共識\n', '## 四、初步共識\n\n### 還沒定案\n', 0, 6),
                                       ('## 四、初步共識\n', '## 四、初步共識\n\n### 未來的接待流程\n', 3, 6),
                                       ('## 四、初步共識\n', '## 四、尚未決議\n\n### （一）結帳流程\n', 0, 6), ('五、行動方案', '五、上次已完成', 3, 0)):
            self.assertEqual(kinds(MD.replace(old, new)), {'agreed': agreed, 'todo': todo}, new)
        rows = MD[MD.index('| 編號 |'):MD.index('## 六')]                  # nothing to do, and a table of something else
        self.assertEqual(kinds(MD.replace(rows, '本次沒有新的事項。\n\n') + '\n' + rows)['todo'], 0)

    def test_titles_over_what_is_not_to_be_done(self):
        """What a title calls over is no action; when it may say so, or only of some of them, the AI judges."""
        def rows(md: str) -> tuple:
            found = [x for x in kp.lines_of(md) if x.kind == 'todo']
            return len(found), sum(x.doubt for x in found)
        above = lambda title: MD.replace('## 五、行動方案\n', f'## 五、行動方案\n\n### {title}\n')      # noqa: E731
        section = lambda title: MD.replace('五、行動方案', title)                                     # noqa: E731
        for title in ('已取消', '（一）已做完', '不做了', '已完成的工作事項', '全部已結案', '不予處理', '無須處理', 'Closed', 'Done',
                      'Completed action items', 'Done this week', 'Completed work so far'):
            self.assertEqual(rows(above(title)), (0, 0), title)
        for title in ('暫緩項目', '上次行動方案', '結案工作', '上次活動的改善事項', '已完成與未完成', '完成事項', '已辦理完畢', '本週執行完畢', '做好的部分', '免辦事項', 'On Hold',
                      'Completed/Not completed yet', 'Follow-ups from last week', 'Closed on October 7', 'Tasks shipped this week'):
            self.assertEqual(rows(above(title)), (6, 6), title)
        for title in ('取消訂單的流程', '完成度追蹤', '結案報告', '前台改版', '上週末活動檢討', 'Closed beta', '（二）網站',      # what it is about
                      '10/14 前完成事項', '本週須完成事項', '優先完成事項', '10 月底前完成', '上次未完成事項',                # still to be done
                      '上線前要做好的事項', '還沒做好的事項', '尚未處理好的客訴', '本週要辦好的事', '還沒有完成的工作',
                      'Last week’s open items', 'Not completed yet', 'To complete this week', 'To be shipped this week'):
            self.assertEqual(rows(above(title)), (6, 0), title)
        for title, many in (('五、行動方案（已取消）', (0, 0)), ('五、行動方案（已完成 3 項，剩 3 項）', (6, 6)), ('五、前次會議待辦追蹤', (6, 6)),
                            ('五、上次會議追蹤與本次行動方案', (6, 6)), ('五、上週進度與本週行動方案', (6, 6)), ('五、會後須完成事項', (6, 0)),
                            ('五、行動方案（10 月底前完成事項）', (6, 0)), ('5. Action Items to be completed', (6, 0)),
                            ('五、上次會議追蹤\n\n### （一）網站', (6, 6)), ('五、行動方案\n\n### （一）暫緩', (6, 6))):
            self.assertEqual(rows(section(title)), many, title)
        ai = self.changed()
        ai['todo'] = ai['todo'][2:]                  # the AI left two of them out: only then are those not to be done
        for title, many in (('五、行動方案', 6), ('五、行動方案（已完成 2 項，剩 4 項）', 4)):
            self.assertEqual(len(self.picked(ai, md=section(title))['todo']), many, title)
        drop = {'fix': [], 'drop': [{'id': 'todo-1'}]}                   # and the same when the second look says so
        for title, many in (('五、行動方案', 6), ('五、行動方案（已完成 2 項，剩 4 項）', 5)):
            self.assertEqual(len(self.picked(AI, drop, md=section(title))['todo']), many, title)

    def test_by_when_an_action_is_to_be_done_in_the_words_of_its_row(self):
        """Without the AI a time stands there only when the row says outright that it is by then. None: a time it names
        may be something else's, or it names several; '' when it names none."""
        def when(md: str):
            return kp.own_words(next(x for x in kp.lines_of(md) if x.title == '寄報價單'))['when']
        for said, by in (('10/14 前寄給客戶。', '10/14'), ('10/14（三）以前寄給客戶。', '10/14'), ('3 天內寄給客戶。', '3 天內'), ('本週五前寄給客戶。', '本週五'),
                         ('寄給客戶，期限：10/14。', '10/14'), ('最晚 10/14 寄給客戶。', '10/14'), ('先確認價格，再於 10/14 前寄給客戶。', '10/14'),
                         ('Send the client the quote by May 5.', '5/5'),
                         ('寄給客戶，附上 3 份型錄。', ''),
                         ('整理 9 月訂單報表，寄給客戶。', None), ('準備 11/8 開跑要用的活動素材。', None), ('10/14 前往客戶端說明。', None),
                         ('整理 10/14 前的訂單。', None), ('10/14 前寄初稿，10/21 前寄正式版。', None),
                         ('整理 10/14 前報名的客人名單。', None), ('列出 10 月底前到期的合約。', None), ('7 天內可以退貨的規則放到商品頁。', None),
                         ('10/14 前三天到現場確認。', None), ('公告 10/14 截止報名。', None), ('10/14 截止的優惠先下架。', None),
                         ('Invite customers who signed up by May 5.', None), ('Call those who must pay by May 5.', None),
                         ('Reply to orders placed before May 5.', None),
                         ('Refund orders due May 5.', None), ('Send it two days before May 5.', None)):
            self.assertEqual(when(MD.replace('10/14 前寄報價單給客戶。', said)), by, said)
        for column, cell, said, by in (('期限', '10/14', '整理 9 月訂單，寄給客戶。', '10/14'), ('期限', '簽約前', '寄給客戶。', '簽約前'),
                                       ('期限', '11/8 前三天', '寄給客戶。', '11/8 前三天'),
                                       ('期限', '', '10/14 前寄給客戶。', '10/14'), ('期限', '10/[__]', '寄給客戶。', ''),
                                       ('提出日期', '10/7', '寄給客戶。', None), ('Date raised', '10/7', '寄給客戶。', None)):
            table = f'| 追蹤事項 | 負責 | {column} | 說明 |\n|---|---|---|---|\n| 寄報價單 | 陳小華 | {cell} | {said} |\n'
            self.assertEqual(when(MD[:MD.index('| 編號 |')] + table + MD[MD.index('\n## 六'):]), by, (column, cell))
        table = '| 追蹤事項 | 負責 | 提出日期 | 完成期限 |\n|---|---|---|---|\n| 寄報價單 | 陳小華 | 10/7 | 10/14 |\n'
        self.assertEqual(when(MD[:MD.index('| 編號 |')] + table + MD[MD.index('\n## 六'):]), '10/14')

    def test_which_line_became_which(self):
        """By its title or its words; where it stands, then its dates, only tell apart what is worded alike."""
        def became(old: list, new: list) -> dict:
            put = lambda some: kp.lines_of(MD.replace('1. 官網改用會員系統登入，訪客不能直接結帳。\n2. 雙十一活動提前到 11/8 開跑。\n3. 退貨申請改由客服統一處理。',      # noqa: E731
                                                      '\n'.join(f'{n}. {x}' for n, x in enumerate(some, 1))))
            return {old.index(x.text): y and new.index(y.text) for x, y in kp.changed_lines(put(old), put(new)) if x}
        a, b = '台北場講座改到 {} 舉辦', '台中場講座改到 {} 舉辦'
        self.assertEqual(became([a.format('10/20'), b.format('10/27')], [b.format('11/3'), a.format('11/10')]), {0: 1, 1: 0})     # two that change places
        c = '講座訂在 {} 舉辦'
        self.assertEqual(became([c.format('10/27'), '簡報由會員部準備', c.format('11/30')], ['簡報由會員部準備', c.format('11/27')]), {0: None, 2: 1})
        self.assertEqual(became([c.format('10/30'), c.format('11/30')], [c.format('11/27')]), {0: None, 1: 0})    # by the date nearest to it
        self.assertEqual(became(['退貨期限改成 14 天，下週一開始實施', '門市可以代收退貨，下個月開始試辦'], ['門市可以代收退貨與換貨，下週一開始實施']),
                         {0: None, 1: 0})
        a, b, c = '退貨申請改由客服統一處理', '退貨一律找客服', '簡報由會員部準備'                   # not much alike: only in its place
        self.assertEqual((became([a], [b]), became([a, c], [c, b])), ({0: 0}, {0: None}))
        self.assertEqual(became(['約 3,012,480 人', c], [c, '約 97 人']), {0: 1})                    # the same but for its figure

    def test_which_action_became_which(self):
        def became(old: list, new: list) -> dict:
            """By their place; a row is what is to be done, who does it, and the rest."""
            put = lambda some: [x for x in kp.lines_of(MD[:MD.index('| 1 |')] + ''.join(f'| {n} | {" | ".join(row)}。 |\n' for n, row in enumerate(some, 1)))    # noqa: E731
                                if x.kind == 'todo']
            old, new = put(old), put(new)
            return {old.index(x): y and new.index(y) for x, y in kp.changed_lines(old, new) if x}
        # of rows with one title by what no other row says, though the rest of it is more like another one; then by whose it is
        report = lambda who, said: ('寄月報', who, said)                                             # noqa: E731
        self.assertEqual(became([report('陳小華', '10/14 前寄給甲客戶，附上運費說明'), report('林大同', '10/21 前寄給乙客戶，附上安裝說明')],
                                [report('周美玲', '10/21 前寄給乙客戶，附上運費說明和型錄'), report('李小芳', '10/14 前寄給甲客戶，附上安裝說明和保固')]), {0: 1, 1: 0})
        self.assertEqual(became([report('陳小華', '附上運費說明'), report('林大同', '附上安裝說明')],
                                [report('林大同', '附上運費說明和型錄'), report('陳小華', '附上安裝說明和保固')]), {0: 1, 1: 0})
        old = ('夜間客服評估', '林大同', '評估是否加開夜間客服')                 # another title, or another description, is enough; both are not
        for title, said, same in (('人力規劃', '評估是否加開夜間客服和假日客服', 0), ('夜間客服的評估', '會員部先問過三家外包廠商，再把費用寫成一頁', 0),
                                  ('點數功能', '會員部先問過三家外包廠商，再把費用寫成一頁', None)):
            self.assertEqual(became([old], [(title, '林大同', said)]), {0: same}, title)

    def test_titles_that_say_agreed_and_nothing_else(self):
        sure = lambda title: [kp.agreed_for_sure(x) for x in kp.lines_of(MD.replace('四、初步共識', title))       # noqa: E731
                              if x.text.startswith('雙十一')]
        for title in ('四、初步共識', '三、會議結論', '（四）已確認事項', '4. 本次會議決議事項', '共識與決議', 'IV. Key Decisions', 'What was decided',
                      'Agreements and Conclusions'):
            self.assertEqual(sure(title), [True], title)
        for title in ('四、雙方意見整理', '四、待主管決定事項', '四、暫緩決議', '四、上次決議', '四、初步共識（草案）', '四、無法達成共識',
                      '四、Decisions Needed', '四、Points for the Board', '四、討論內容', '四、會議重點摘要'):
            self.assertEqual(sure(title), [False], title)
        lines = kp.lines_of(MD.replace('2. 雙十一', '### 保留\n\n2. 雙十一'))
        self.assertEqual([kp.agreed_for_sure(x) for x in lines if x.kind == 'agreed'], [True, False, False])

    def test_the_day_of_the_meeting_as_the_minutes_have_it(self):
        for text, day in (('- **會議時間**：2026/10/07（三）14:00～15:00', MET), ('- **會議日期：** 2026 年 10 月 7 日（星期三）14:00–15:00', MET),
                          ('日期與時間：115 年 10 月 7 日', MET), ('Date: Wednesday, October 7, 2026, 13:30–15:00', MET),
                          ('| 日期 | 10/7（三） |\n|---|---|\n| 地點 | 會議室 |', MET), ('會議時間：14:00～15:00', ''),
                          ('下次會議時間：2026/10/14', ''), ('會議時間：2026/2/30', '')):
            self.assertEqual(kp.meeting_day(kp.lines_of(f'# 週會\n\n{text}\n'), MET)[0], day, text)
        read = lambda md, met: kp.meeting_day(kp.lines_of(md), met)[0]                            # noqa: E731
        self.assertEqual(read('會議日期：1/5（二）\n', '2026-12-30'), '2027-01-05')                    # no year: the nearest one
        self.assertEqual((read('會議日期：10/7\n', ''), read('會議日期：2026/10/7\n', '')), ('', MET))
        self.assertEqual(read('討論內容\n\n' * 20 + '日期：2026/11/5\n', MET), '')                   # of something else, further down
        data = self.picked(met='2026-10-09')         # the recording was put in two days later
        self.assertEqual((data['met'], data['date']), (MET, '10/7（三）'))

    def test_the_day_of_the_meeting_or_another_unit_bears_nothing_out(self):
        ai = self.changed(numbers=[{'value': '7', 'unit': '家', 'label': '試辦門市', 'from': [16]},
                                   {'value': '2,480', 'unit': '萬', 'label': '9 月累積訂單', 'from': [10]},
                                   {'value': '2,480', 'unit': '筆', 'label': '8 月累積訂單', 'from': [10]}])
        ai['decisions'][2] = {'text': '退貨先在 10 家門市試辦', 'from': [16]}
        ai['todo'][5].update(when='10/8', what='更新 7 件商品的照片')
        data = self.picked(ai, md=MD.replace('改由客服統一處理。', '改由客服統一處理，9 家門市先試辦。'))
        self.assertEqual((data['numbers'], len(data['decisions'])), ([], 2))
        self.assertIn(('', '王小明', '更新商品照片'), self.todo(data))

    def test_what_the_second_look_cannot_put_right_goes(self):
        data = self.picked(AI, {'fix': [], 'drop': [{'id': 'headline'}, {'id': 'todo-1'}]})
        self.assertEqual((data['headline']['text'], len(data['decisions'])), ('官網改用會員系統登入', 2))
        self.assertIn((None, '王小明', '更換結帳按鈕'), self.todo(data))   # its row names two times: nobody has said which
        kp.follow(data, MD.replace('1. 官網改用會員系統登入', '1. 官網不改用會員系統登入'))
        kp.ask_again(data, self.ask)
        self.assertNotIn('null', self.asked[-1][1][kp.POINTS])           # nor is that shown to the AI as a word
        data = self.picked(AI, {'fix': [{'id': 'decisions-3', 'text': '退貨申請 30 天內由客服處理'}, {'id': 'figure'}, {'id': 'decisions-2', 'why': '不是提前'},
                                        {'id': 'numbers-1', 'value': '2,840'}, {'id': 'open-1', 'who': '陳小華'}], 'drop': []})
        self.assertEqual([i['text'] for i in data['decisions']], ['官網改用會員系統登入'])
        self.assertEqual(([n['label'] for n in data['numbers']], data['figure']), (['達成率'], None))
        self.assertEqual(data['open'][0]['who'], '')                     # still open, and nobody is named for it

    def test_a_correction_under_the_name_another_kind_of_item_has_for_its_words(self):
        """The AI writes `what` for an agreement too, and `text` for an action item: what it put right is not lost."""
        data = self.picked(AI, {'fix': [{'id': 'headline', 'what': '官網與活動時程都已定案'}, {'id': 'decisions-2', 'what': '雙十一活動 11/8 開跑'},
                                        {'id': 'open-1', 'what': '夜間客服要不要加開'}, {'id': 'todo-2', 'text': '把報價單寄給客戶'},
                                        {'id': 'decisions-3', 'what': '退貨申請 30 天內由客服處理'}], 'drop': []})
        self.assertEqual((data['headline']['text'], [i['text'] for i in data['decisions']], data['open'][0]['text']),
                         ('官網與活動時程都已定案', ['官網改用會員系統登入', '雙十一活動 11/8 開跑'], '夜間客服要不要加開'))
        self.assertIn(('10/14', '陳小華', '把報價單寄給客戶'), self.todo(data))
        for lang in kp.VERIFY:                       # and the AI is shown one of each
            self.assertRegex(kp.VERIFY[lang], r'"id": "decisions-2", "text": ".+?"id": "todo-3", "what": "')

    def test_line_numbers_and_people_however_the_ai_writes_them(self):
        ai = self.changed()
        ai['headline']['from'], ai['decisions'][0]['from'] = '10', ['[14]']
        ai['todo'][1]['who'], ai['todo'][4]['who'] = [''], ['王小明']       # nobody; and one of the two its row names
        data = self.picked(ai, {'fix': [{'id': 'open-1', 'who': ['林大同']}], 'drop': []})
        self.assertEqual((data['headline']['text'], len(data['decisions'])), ('9 月訂單達成率 124%', 3))
        self.assertEqual(self.todo(data)[1], ('10/14', '陳小華', '寄報價單給客戶'))
        self.assertIn(('', '王小明、林大同', '把退貨流程寫成一頁說明'), self.todo(data))
        self.assertEqual(data['open'][0]['who'], '林大同')

    def test_action_items_under_another_heading_or_with_other_columns(self):
        for old, new in (('五、行動方案', '五、待辦事項'), ('五、行動方案', '五、後續追蹤'), ('五、行動方案', '五、散會前確認'),
                         ('| 負責 |', '| 承辦人 |'), ('| 追蹤事項 |', '| 工作內容 |')):
            rows = [x for x in kp.lines_of(MD.replace(old, new)) if x.kind == 'todo']
            self.assertEqual((len(rows), rows[1].title, rows[1].owner), (6, '寄報價單', '陳小華'), new)
        later = MD.replace('五、行動方案', '五、後續追蹤') + '\n| 會議項目 | 負責人 |\n|---|---|\n| 準備簡報 | 周美玲 |\n'
        self.assertEqual(len([x for x in kp.lines_of(later) if x.kind == 'todo']), 6)      # the heading says which table it is
        table = ('| 工作項目 | 負責人 | 期限 |\n|---|---|---|\n| 寄報價單給客戶 | 陳小華 | 10/14 |\n| 更新商品照片 | 王小明 | 10/21 |\n'
                 '|  |  |  |\n\n')                                        # a row nobody filled in is no action item
        data = self.picked(self.changed(todo=[]), md=MD[:MD.index('| 編號 |')] + table + MD[MD.index('## 六'):])
        self.assertEqual(self.todo(data), [('10/14', '陳小華', '寄報價單給客戶'), ('10/21', '王小明', '更新商品照片')])

    def test_a_run_that_goes_wrong_leaves_the_minutes_as_they_are(self):
        job = self.root / 'job'
        job.mkdir()
        with mock.patch.object(kp, 'make', side_effect=ValueError('x')):
            auto_minutes.pick_key_points(job, self.md_path, 'zh-TW', {'started': '2026-10-07T14:00:00+08:00'})
        self.assertIn('key points: none (ValueError: x)', (job / 'log.txt').read_text(encoding='utf-8'))
        with mock.patch.object(kp, 'asker', lambda *a, **kw: self.ask):
            self.answers = [AI, FINE]
            auto_minutes.pick_key_points(job, self.md_path, 'zh-TW', {'started': '2026-10-07T14:00:00+08:00'})
        self.assertEqual(kp.read(self.md_path)['met'], '2026-10-07')


class Following(Points):
    """The minutes are edited: what takes no judgement goes in at once, the rest is the AI's."""

    OWNER = ('| 寄報價單 | 陳小華 |', '| 寄報價單 | 林大同 |')

    def edit(self, data: dict, *pairs) -> str:
        md = data['minutes']
        for old, new in pairs:
            self.assertIn(old, md)
            md = md.replace(old, new)
        self.assertTrue(kp.follow(data, md))
        return md

    def test_an_owner_a_date_and_a_figure_follow_at_once(self):
        data = self.picked()
        self.edit(data, ('| 寄報價單 | 陳小華 | 10/14 前', '| 寄報價單 | 林大同 | 10/12 前'), ('2,480 筆', '2,580 筆'), ('App 860', 'App 960'))
        self.assertEqual(self.todo(data)[0], ('10/12', '林大同', '寄報價單給客戶'))       # and first now
        self.assertEqual(data['numbers'][0]['value'], '2,580')
        self.assertEqual([i['value'] for i in data['figure']['items']], [1240, 960, 380])
        self.assertEqual(self.waiting(data), ['9 月訂單達成率 124%'])         # put together from that line: the AI looks at it

    @staticmethod
    def waiting(data: dict) -> list:
        """The items the AI has to look at again."""
        return [i.get('text') or i.get('what') or i.get('title') or i.get('label') for _, i in kp.every_item(data) if i.get('again')]

    def test_a_figure_left_out_that_the_words_may_rest_on(self):
        for text, md, edit, asks in (
                ('9 月訂單達成目標', MD, ('達成率 124%', '達成率 74%'), True),         # put together from here and there
                ('雙十一活動提前到 11/8 開跑', MD, ('11/8 開跑', '11/8 開跑，預算 30 萬'), True),
                ('官網改用會員系統登入', MD.replace('訪客不能直接結帳', '14 天內完成'), ('14 天', '21 天'), False)):
            ai = self.at(md)
            line = next(n for n, x in enumerate(kp.lines_of(md), 1) if kp.verbatim(text, x.text))
            ai['headline'] = {'text': text, 'from': [line]}
            data = self.picked(ai, md=md)
            self.edit(data, edit)
            self.assertEqual((data['headline']['text'], data['headline'].get('again', False)), (text, asks), text)

    def test_words_replaced_by_others_follow_and_the_ones_not_there_ask(self):
        data = self.picked()
        self.edit(data, ('退貨申請改由客服統一處理', '退貨申請改由門市統一處理'))
        self.assertEqual((data['decisions'][2]['text'], data['ask']), ('退貨申請改由門市統一處理', []))
        self.edit(data, ('訪客不能直接結帳', '訪客也能直接結帳'))          # the item does not say this part
        self.assertEqual(data['decisions'][0]['text'], '官網改用會員系統登入')
        self.assertEqual(len(data['ask']), 1)
        self.assertTrue(data['decisions'][0]['again'])

    def test_a_new_line_that_changes_again_is_asked_about_once(self):
        data = self.picked()
        self.edit(data, ('退貨申請改由客服統一處理。', '退貨申請改由客服統一處理。\n4. 贈品改由倉庫寄出。'))
        self.edit(data, ('贈品改由倉庫寄出。', '贈品改由倉庫寄出，下週開始。'))
        self.assertEqual(data['ask'], [{'was': '', 'now': '贈品改由倉庫寄出，下週開始。'}])

    def test_a_title_in_other_words_asks_about_no_line_the_block_left_out(self):
        ai = self.changed()
        del ai['decisions'][2]
        data = self.picked(ai)
        self.edit(data, ('## 四、初步共識', '## 四、會議共識'))
        self.assertEqual((data['ask'], self.waiting(data)), ([], []))

    def test_a_not_put_in_is_never_taken_for_a_new_word(self):
        data = self.picked()
        self.edit(data, ('雙十一活動提前到 11/8 開跑', '雙十一活動不提前到 11/8 開跑'))
        self.assertEqual(data['decisions'][1]['text'], '雙十一活動提前到 11/8 開跑')   # as it was, until the AI has looked
        self.assertEqual(data['ask'][0]['now'], '雙十一活動不提前到 11/8 開跑。')

    def test_one_of_two_same_figures_changes_only_its_own_place(self):
        md = MD.replace('10/14 前先換購物車頁面的結帳按鈕，其他頁面 11 月再換', '10/14 前先換購物車頁面的結帳按鈕，10/14 後換其他頁面')
        data = self.picked(md=md)
        self.edit(data, ('10/14 後換其他頁面', '10/20 後換其他頁面'))
        self.assertEqual(self.todo(data)[0][0], '10/14')
        self.assertEqual(len(data['ask']), 1)                            # which of the two the item means is the AI's

    def test_rows_and_lines_added_or_deleted(self):
        data = self.picked()
        self.edit(data, ('| 6 | 更新商品照片 | 王小明 | 更新 20 件商品的照片。 |\n',
                         '| 7 | 訂下次會議室 | 陳小華 | 訂 10/14 的會議室。 |\n'), ('3. 退貨申請改由客服統一處理。\n', ''))
        self.assertNotIn('更新 20 件商品的照片', [i['what'] for i in data['todo']])
        self.assertEqual(len(data['decisions']), 2)
        self.assertEqual(data['ask'], [{'was': '', 'now': '訂下次會議室｜陳小華｜訂 10/14 的會議室。'}])

    def test_a_date_written_out_follows_too(self):
        md = MD.replace('雙十一活動提前到 11/8 開跑', '雙十一活動提前到 11 月 8 日開跑')
        ai = self.changed()
        ai['decisions'][1]['text'] = '雙十一活動 11 月 8 日開跑'
        data = self.picked(ai, md=md)
        self.edit(data, ('11 月 8 日', '11 月 6 日'))
        self.assertEqual((data['decisions'][1]['text'], data['ask']), ('雙十一活動 11 月 6 日開跑', []))

    def test_a_voice_gets_its_name_everywhere(self):
        md = MD.replace('林大同', '講者 B').replace('訪客不能直接結帳', '講者 B 會通知客戶')      # which no item says
        data = self.picked(json.loads(json.dumps(AI, ensure_ascii=False).replace('林大同', '講者 B')), md=md)
        self.edit(data, ('講者 B', '周美玲'), ('10/14 先換新版', '10/15 先換新版'))
        self.assertEqual(data['ask'], [])
        self.assertEqual(data['open'][0]['who'], '周美玲')
        self.assertEqual([i['who'] for i in data['todo'] if '周美玲' in i['who']], [['周美玲'], ['王小明', '周美玲']])
        self.assertNotIn('講者', json.dumps([data[k] for k in kp.ITEMS], ensure_ascii=False))

    def test_a_voice_gets_a_name_with_brackets(self):
        md = MD.replace('林大同', '講者 B')
        ai = json.loads(json.dumps(AI, ensure_ascii=False).replace('林大同', '講者 B'))
        for name in ('周美玲（Amy）', '周美玲(Amy(Mei))'):
            data = self.picked(ai, md=md)
            data['open'].append({'text': '講者 B 週五請假', 'who': '', 'from': [], 'typed': True, 'id': 99})
            self.edit(data, ('講者 B', name))
            self.assertEqual((data['open'][0]['who'], data['ask']), ('周美玲', []), name)
            self.assertEqual(data['open'][1]['text'], '周美玲 週五請假', name)        # a colleague typed that one
            self.assertEqual([i['who'] for i in data['todo'][3:5]], [['周美玲'], ['王小明', '周美玲']], name)
        data = self.picked()                         # somebody else decides, written the same way
        self.edit(data, ('由林大同決定', '由周美玲（Amy）決定'))
        self.assertEqual((data['open'][0]['who'], data['ask']), ('周美玲', []))

    def test_a_voice_named_in_one_place_only_stays_a_voice_in_the_others(self):
        md = MD.replace('陳小華', '講者 A').replace('先換新版的結帳按鈕，', '先換新版的結帳按鈕，講者 A 建議先不換，')
        ai = json.loads(json.dumps(AI, ensure_ascii=False).replace('陳小華', '講者 A'))
        who = lambda data: [i['who'] for i in data['todo'][1:3]]           # noqa: E731
        for edits, now in (((('| 寄報價單 | 講者 A |', '| 寄報價單 | 周美玲 |'),), [['周美玲'], ['講者 A']]),
                           ((('| 寄報價單 | 講者 A |', '| 寄報價單 | 周美玲 |'), ('講者 A', '黃建國')), [['周美玲'], ['黃建國']]),
                           ((('講者 A 建議先不換', '大家建議先不換'),), [['講者 A'], ['講者 A']]),
                           ((('| 寄報價單 | 講者 A |', '| 寄報價單 | [__] |'),), [[], ['講者 A']]),
                           ((('講者 A', '[__]'),), [[], []]), ((('講者 A', '陳小華'),), [['陳小華'], ['陳小華']])):
            data = self.picked(ai, md=md)
            self.edit(data, *edits)
            self.assertEqual(who(data), now, edits)

    def test_an_agreement_goes_by_its_own_line_though_another_says_the_same(self):
        md = MD.replace('其他頁面 11 月再換。是否', '其他頁面 11 月再換。雙十一活動提前到 11/8 開跑，讓會員先預購。是否')
        ai = self.at(md)
        ai['decisions'][1]['from'] = [12, 15]
        agreed = '2. 雙十一活動提前到 11/8 開跑。\n'
        for new in ('2. 雙十一活動提前到 11/6 開跑。\n', '2. 雙十一活動不提前，維持 11/11 開跑。\n', ''):
            data = self.picked(ai, md=md)
            self.edit(data, (agreed, new))
            self.assertEqual(self.waiting(data), ['雙十一活動提前到 11/8 開跑'], new)
            self.assertEqual(data['ask'][0]['was'], '雙十一活動提前到 11/8 開跑。')
        data = self.picked(ai, md=md)
        self.edit(data, ('雙十一活動提前到 11/8 開跑，讓會員先預購。', ''))     # the agreement itself still stands
        self.assertEqual([i['text'] for i in data['decisions'] if i.get('again')], [])

    def test_the_same_words_as_an_agreement_and_elsewhere(self):
        twin = '\n- 退貨申請改由客服統一處理。\n'
        md = MD.replace('二、會議目的\n', '二、會議目的\n' + twin)
        for old, new, stays in ((twin, '', True), ('- 退貨申請改由客服統一處理。', '- 退貨申請的處理方式。', True),
                                ('3. 退貨申請改由客服統一處理。\n', '', False)):
            data = self.picked(self.at(md), md=md)
            self.edit(data, (old, new))
            self.assertEqual((len(data['decisions']), self.waiting(data)), (3 if stays else 2, []), (old, new))
        data = self.picked(self.at(md), md=md)       # the twin reworded and the agreement deleted at the same time
        self.edit(data, ('- 退貨申請改由客服統一處理。', '- 退貨申請改由門市統一處理。'), ('3. 退貨申請改由客服統一處理。\n', ''))
        self.assertEqual((len(data['decisions']), self.waiting(data)), (2, []))
        line = next(x for x in MD.splitlines(True) if x.startswith('購物車頁面 10/14'))
        md = MD.replace('二、會議目的\n', '二、會議目的\n\n- ' + line)
        data = self.picked(self.at(md), md=md)
        self.edit(data, ('\n- ' + line, ''))         # a question stands as long as one line says it
        self.assertEqual((len(data['open']), data['ask']), (1, []))

    def test_a_year_a_sign_or_a_question_takes_judgement(self):
        for was, now in (('合約延長到 2026/12/31', '合約延長到 2027/12/31'), ('合約延長到 115 年底', '合約延長到 116 年底'),
                         ('比去年成長 12%', '比去年成長 -12%'), ('退貨率 <5% 的商品續約', '退貨率 >5% 的商品續約'),
                         ('退貨申請改由客服統一處理。', '退貨申請改由客服統一處理？')):
            md = MD.replace('退貨申請改由客服統一處理。', was)
            ai = self.at(md)
            ai['decisions'][2] = {'text': was.rstrip('。'), 'from': [16]}
            data = self.picked(ai, md=md)
            self.edit(data, (was, now))
            self.assertEqual(self.waiting(data), [was.rstrip('。')])
            self.assertEqual((data['ask'][0]['was'], data['ask'][0]['now']), (was, now))
        self.assertFalse(kp.holds('合約延長到 2026/12/31', '合約延長到 2027/12/31。'))        # and the AI cannot leave it so
        self.assertTrue(kp.holds('合約延長到 12/31', '合約延長到 2027/12/31。'))
        self.assertTrue(kp.holds('合約延長到 2026/12/31', '合約延長到 12/31。'))              # the lines name no year at all

    def test_a_date_goes_without_its_day_of_the_week(self):
        for text, plain in (('記者會改到 10/15（三）舉行', '記者會改到 10/15 舉行'), ('10 月 15 日（星期三）前', '10 月 15 日前'),
                            ('10/15 週三前', '10/15 前'), ('10/15 週三至週五', '10/15 週三至週五'), ('本週三（10/15）', '本週三（10/15）'),
                            ('by Wednesday, October 15', 'by October 15'), ('Oct 15 (Wed)', 'Oct 15'), ('every Monday', 'every Monday')):
            self.assertEqual(kp.tidy(text), plain)
        ai = self.changed()
        ai['decisions'][2]['text'] = '記者會改到 10/14（三）舉行'
        data = self.picked(ai, md=MD.replace('退貨申請改由客服統一處理', '記者會改到 10/14（三）舉行'))
        self.edit(data, ('10/14（三）舉行', '10/15（四）舉行'))
        self.assertEqual((data['decisions'][2]['text'], data['ask']), ('記者會改到 10/15 舉行', []))
        ai['decisions'][2]['text'] = '本週三（10/14）舉行記者會'
        data = self.picked(ai, md=MD.replace('退貨申請改由客服統一處理', '本週三（10/14）舉行記者會'))
        self.edit(data, ('本週三（10/14）', '本週三（10/15）'))
        self.assertEqual(self.waiting(data), ['本週三（10/14）舉行記者會'])       # is it the day or the date that is right?
        ai['decisions'][2]['text'] = '本週三寄 3 份報價單'
        data = self.picked(ai, md=MD.replace('退貨申請改由客服統一處理', '本週三寄 3 份報價單'))
        self.edit(data, ('寄 3 份', '寄 5 份'))
        self.assertEqual((data['decisions'][2]['text'], data['ask']), ('本週三寄 5 份報價單', []))

    def test_an_agreement_that_is_none_any_more(self):
        third = '3. 退貨申請改由客服統一處理。\n'
        moved = (('\n## 四、初步共識', f'\n### （三）還沒定案\n\n{third[3:]}\n## 四、初步共識'), (third, ''))
        ai = self.changed(headline={'text': '退貨申請改由客服統一處理', 'from': [16]})
        for edits, many in ((moved, 1), ((('四、初步共識', '四、尚未定案，下次再議'),), 3),
                            ((('2. 雙十一活動提前', '\n### 未決議\n\n2. 雙十一活動提前'),), 2)):
            data = self.picked(ai)
            md = data['minutes']
            for old, new in edits:                   # the line itself is not to go before it stands in its new place
                md = md.replace(old, new) if old != third else md[::-1].replace(third[::-1], '', 1)[::-1]
            self.assertTrue(kp.follow(data, md))
            self.assertEqual(len(self.waiting(data)), many + 1, edits)      # and the headline
            entry = data['ask'][0]
            self.assertEqual((entry['was'], len(entry['under'])), (entry['now'], 2))
            kp.settle(data)                          # and when the AI does not answer
            shown = kp.as_shown(data)
            self.assertEqual(len(shown['decisions']), max(3 - many - 1, 0))      # one of them is the headline now
            self.assertNotEqual(shown['headline']['text'], '退貨申請改由客服統一處理')
            self.assertEqual((len(data['decisions']), len(data['ask'])), (3, many))      # they wait for the AI as they were

    def test_agreements_under_a_title_no_list_knows(self):
        for new in ('四、雙方意見整理', '四、待主管決定事項', '四、上次決議', '四、Decisions Needed'):
            data = self.picked()
            self.edit(data, ('四、初步共識', new))
            self.assertEqual(self.waiting(data), [i['text'] for i in data['decisions']], new)
            self.assertEqual(data['ask'][0]['under'], ['四、初步共識', new])
            kp.settle(data)                          # the AI does not answer: nobody can say that they are agreed
            self.assertEqual(kp.as_shown(data)['decisions'], [], new)
        data = self.picked()
        self.edit(data, ('2. 雙十一', '### 保留\n\n2. 雙十一'))
        self.assertEqual(self.waiting(data), ['雙十一活動提前到 11/8 開跑', '退貨申請改由客服統一處理'])
        for new in ('三、會議結論', '四、共識與決議', '四、Key Decisions'):
            data = self.picked()
            self.edit(data, ('四、初步共識', new))
            self.assertEqual((data['ask'], len(data['decisions'])), ([], 3), new)

    def test_what_is_not_settled_is_never_printed_as_agreed(self):
        agreed = lambda data: [i['text'] for i in kp.as_shown(data)['decisions']]                    # noqa: E731
        for new, said in (('統一處理？', []), ('統一處理。不過客戶還沒同意。', []),
                          ('統一處理，還要等主管同意。', ['退貨申請改由客服統一處理，還要等主管同意'])):
            data = self.picked()
            self.edit(data, ('統一處理。', new))
            self.assertEqual(len(agreed(data)), 3, new)                  # as it was, for the minute the AI takes
            kp.settle(data)
            self.assertEqual(agreed(data)[2:], said, new)
            self.answered(data, self.changed(decisions=AI['decisions'][:2]), FINE)
            self.assertEqual(agreed(data), ['官網改用會員系統登入', '雙十一活動提前到 11/8 開跑'], new)      # and by its answer
        data = self.picked()
        self.edit(data, ('統一處理。\n', '統一處理。\n4. 門市週末要不要延長營業？\n5. 每週五寄出週報。\n'))
        kp.settle(data)
        self.assertEqual(agreed(data)[3:], ['每週五寄出週報'])
        data = self.picked()
        long = '退貨申請改由客服統一處理，' + '客服每天早上先整理前一天的申請，再依商品類別轉給倉庫和會計，' * 2 + '每週五向主管回報'
        self.edit(data, ('退貨申請改由客服統一處理', long))
        kp.settle(data)
        self.assertEqual(len(agreed(data)), 2)
        self.edit(data, (f'3. {long}。\n', ''.join(f'{n}. 門市 {n} 月起延長營業。\n' for n in range(3, 9))))
        self.assertEqual((len(agreed(data)), len(data['ask'])), (5, 6))  # as many as the block has room for

    def test_agreements_that_stand_in_a_table(self):
        rows = '| 項目 | 結果 |\n|---|---|\n| 會員登入 | 官網改用會員系統登入 |\n| 雙十一活動 | 提前到 11/8 開跑 |\n'
        start, end = MD.index('1. 官網改用'), MD.index('\n## 五')
        ai = self.changed(decisions=[{'text': '官網改用會員系統登入', 'from': [15]}, {'text': '雙十一活動提前到 11/8 開跑', 'from': [16]}])
        ai['todo'] = []
        data = self.picked(ai, md=MD[:start] + rows + MD[end:])
        self.assertEqual([i['from'] for i in data['decisions']], [['會員登入｜官網改用會員系統登入'], ['雙十一活動｜提前到 11/8 開跑']])
        self.edit(data, ('官網改用會員系統登入 |\n', '官網改用會員系統登入，訪客也要先註冊 |\n| 退貨 | 改由客服統一處理 |\n'))
        self.assertEqual([e['now'] for e in data['ask']], ['會員登入｜官網改用會員系統登入，訪客也要先註冊', '退貨｜改由客服統一處理'])
        kp.settle(data)                              # a row of a table is no sentence: it waits for the AI
        self.assertEqual([i['text'] for i in kp.as_shown(data)['decisions']], ['雙十一活動提前到 11/8 開跑'])
        data = self.picked(ai, md=MD[:start] + rows + MD[end:])
        self.edit(data, ('四、初步共識', '四、待確認事項'))
        self.assertEqual(self.waiting(data), ['官網改用會員系統登入', '雙十一活動提前到 11/8 開跑'])
        kp.settle(data)
        self.assertEqual(kp.as_shown(data)['decisions'], [])

    def test_a_line_that_takes_an_agreement_back(self):
        last = '3. 退貨申請改由客服統一處理。'
        more = (last, last + '\n   - 這一項要等主管同意才算數。')
        data = self.picked()
        ai = self.at(self.edit(data, more))
        question = {'text': '退貨是否改由客服處理', 'who': '', 'from': [16, 17]}
        self.answered(data, {**ai, 'decisions': ai['decisions'][:2], 'open': [*ai['open'], question]}, FINE)
        self.assertEqual(([i['text'] for i in data['decisions']], [i['text'] for i in data['open']]),
                         (['官網改用會員系統登入', '雙十一活動提前到 11/8 開跑'], ['是否加開夜間客服', '退貨是否改由客服處理']))
        data = self.picked()
        self.edit(data, more)
        ai['decisions'][2] = {'text': '退貨申請改由客服統一處理，等主管同意', 'from': [16, 17]}
        self.answered(data, ai, FINE)
        self.assertEqual([i['text'] for i in data['decisions']][2:], ['退貨申請改由客服統一處理，等主管同意'])

    def test_a_draft_of_the_agreements(self):
        data = self.picked(md=MD.replace('四、初步共識', '四、初步共識（草案）'))
        self.edit(data, ('統一處理。\n', '統一先處理。\n4. 每週五寄出週報。\n'))
        kp.settle(data)                              # no answer: what is there says what its line says, and nothing is added
        self.assertEqual([i['text'] for i in kp.as_shown(data)['decisions']][2:], ['退貨申請改由客服統一先處理'])

    def test_the_words_of_an_agreement_in_the_discussion_too(self):
        said = '退貨申請改由客服統一處理。'
        md = MD.replace('## 四、初步共識', f'{said}\n\n## 四、初步共識')
        for more, asks in (('', []), ('\n4. 每週五寄出週報。', [{'was': '', 'now': '每週五寄出週報。'}])):
            data = self.picked(self.at(md), md=md)   # deleted there, and changed here
            self.edit(data, (f'{said}\n\n## 四', '## 四'), (f'3. {said}', f'3. 退貨申請改由門市統一處理。{more}'))
            self.assertEqual((data['decisions'][2]['text'], data['ask']), ('退貨申請改由門市統一處理', asks))

    def test_a_typed_line_gives_way_to_the_same_words_only(self):
        line, other = '北區與南區門市的退貨申請由客服統一處理', '北區門市的換貨由客服處理'
        now = line.replace('申請由', '申請先由')
        for typed in (line + '，急件除外', other.replace('北區', '南區')):         # it says more, or it is about another place
            ai = self.changed()
            ai['decisions'][2]['text'] = line
            data = self.picked(ai, md=MD.replace('退貨申請改由客服統一處理', line))
            data['decisions'].append({'text': typed, 'from': [], 'typed': True, 'id': 99})
            ai = self.at(self.edit(data, (f'{line}。\n', f'{now}。\n4. {other}。\n')))
            ai['decisions'][2:] = [{'text': now, 'from': [16]}, {'text': other, 'from': [17]}]
            self.answered(data, ai, FINE)
            self.assertEqual({i['text'] for i in data['decisions'][2:]}, {now, other, typed})

    def test_what_the_ai_is_told_of_an_agreement_that_moved(self):
        data = self.picked()
        self.edit(data, ('退貨申請改由客服統一處理', '退貨申請不改由客服統一處理'))
        self.edit(data, ('四、初步共識', '四、尚未定案'), ('退貨申請不改由客服', '退貨申請先不改由客服'), ('11/8 開跑', '11/6 開跑'))
        self.assertEqual(self.waiting(data), [i['text'] for i in data['decisions']])
        self.assertEqual(data['decisions'][1]['text'], '雙十一活動提前到 11/8 開跑')     # the date alone does not go in
        self.assertEqual(len(data['ask']), 3)
        self.answers = [{**self.changed(), 'decisions': [], 'open': []}] * 2
        kp.ask_again({**data, 'lang': 'en'}, self.ask)
        self.assertIn('After: under “四、尚未定案”: 官網改用會員系統登入，訪客不能直接結帳。', self.asked[-1][1][kp.EDITS])
        kp.take_in(data, kp.ask_again(data, self.ask))
        edits = self.asked[-1][1][kp.EDITS]
        self.assertIn('修改前：（四、初步共識）官網改用會員系統登入，訪客不能直接結帳。', edits)
        self.assertIn('修改後：（四、尚未定案）雙十一活動提前到 11/6 開跑。', edits)
        self.assertIn('修改前：（四、初步共識）退貨申請改由客服統一處理。\n修改後：（四、尚未定案）退貨申請先不改由客服統一處理。', edits)
        self.assertEqual((data['decisions'], data['ask']), ([], []))

    def test_a_question_that_was_settled(self):
        data = self.picked()
        line = next(x for x in MD.splitlines(True) if x.startswith('購物車頁面 10/14'))
        self.edit(data, (line, ''), ('3. 退貨申請改由客服統一處理。\n', '3. 退貨申請改由客服統一處理。\n4. ' + line))
        self.assertEqual(self.waiting(data), ['是否加開夜間客服'])
        self.assertIn({'was': '', 'now': line.strip()}, data['ask'])

    def test_a_question_answered_in_its_own_line(self):
        asks = '是否加開夜間客服還要再評估，由林大同決定'
        for new in ('決定加開夜間客服，由林大同負責', '夜間客服 11 月起加開，由林大同負責', '已決定不加開夜間客服'):
            data = self.picked()
            self.edit(data, (asks, new))
            self.assertEqual((self.waiting(data), data['open'][0]['text']), (['是否加開夜間客服'], '是否加開夜間客服'), new)
        data = self.picked()
        self.edit(data, (asks, asks.replace('林大同', '王小明')))           # still open, and somebody else decides
        self.assertEqual((data['open'][0]['who'], data['ask']), ('王小明', []))
        data = self.picked(self.changed(open=[{'text': '夜間客服由誰負責', 'who': '', 'from': [12]}]), md=MD.replace(asks, '夜間客服由誰負責'))
        self.edit(data, ('夜間客服由誰負責', '夜間客服由王小明負責'))                         # one word for another
        self.assertEqual((self.waiting(data), data['open'][0]['text']), (['夜間客服由誰負責'], '夜間客服由誰負責'))

    def test_a_question_that_moved_into_the_agreements_with_another_figure(self):
        line = '- 夜間客服先試辦 2 週。\n'
        md = MD.replace('## 五、行動方案', f'## 待確認事項\n\n{line}\n## 五、行動方案')
        ai = self.at(md)
        ai['open'] = [{'text': '夜間客服先試辦 2 週', 'who': '', 'from': [next(n for n, x in enumerate(kp.lines_of(md), 1) if '試辦' in x.text)]}]
        for edits in ((('## 待確認事項', '## 補充決議'), ('2 週。', '4 週。')),
                      ((f'## 待確認事項\n\n{line}\n', ''), ('統一處理。\n', '統一處理。\n4. 夜間客服先試辦 4 週。\n'))):
            data = self.picked(ai, md=md)
            self.edit(data, *edits)
            self.assertEqual(self.waiting(data), ['夜間客服先試辦 2 週'])
            self.assertIn({'was': '', 'now': '夜間客服先試辦 4 週。'}, data['ask'])      # it may be an agreement now
        data = self.picked(ai, md=md)
        self.edit(data, ('## 待確認事項', '## 待釐清事項'))                        # another title that says as much
        self.assertEqual(data['ask'], [])

    def test_an_action_that_is_done(self):
        row = '| 2 | 寄報價單 | 陳小華 | 10/14 前寄報價單給客戶。 |\n'
        done = '\n## 六、已完成事項\n\n| 編號 | 追蹤事項 | 負責 | 說明與執行方向 |\n|---|---|---|---|\n' + row
        for new in (done.replace('前寄報價單', '已寄報價單'), done):          # in other words, and as it was
            data = self.picked()
            data['todo'].append({'id': 99, 'when': '', 'who': [], 'what': '先問攝影師檔期', 'from': [], 'typed': True})
            self.edit(data, (row, ''), ('\n## 六、下次會議', new + '\n## 七、下次會議'))
            self.assertEqual([i['what'] for i in data['todo'] if '報價單' in i['what']], [])
            self.assertEqual((len(data['todo']), data['ask']), (6, []))
        self.edit(data, (row, ''), ('| 3 | 活動頁面初稿', row + '| 3 | 活動頁面初稿'))      # not done after all
        self.assertEqual(data['ask'], [{'was': '', 'now': '寄報價單｜陳小華｜10/14 前寄報價單給客戶。'}])

    def test_an_action_in_other_words_than_its_row(self):
        ai = self.changed()
        ai['todo'][1]['what'] = '把報價單寄給客戶'
        for edit, now, asks in ((self.OWNER, ('10/14', '林大同', '把報價單寄給客戶'), []),            # who it is the row says outright
                                (('寄報價單給客戶', '寄報價單給經銷商'), ('10/14', '陳小華', '把報價單寄給客戶'), ['把報價單寄給客戶'])):
            data = self.picked(ai)
            self.edit(data, edit)
            self.assertIn(now, self.todo(data))
            self.assertEqual(self.waiting(data), asks)

    def test_a_headline_from_a_figure_and_an_agreement(self):
        data = self.picked(self.changed(headline={'text': '達成率 124%', 'from': [10, 14]}))
        self.edit(data, ('達成率 124%', '達成率 126%'))
        self.assertEqual((data['headline']['text'], data['ask']), ('達成率 126%', []))

    def test_a_blank_filled_in(self):
        md = MD.replace('10/14 前寄報價單給客戶', '[__] 前寄報價單給客戶')
        ai = self.changed()
        ai['todo'][1].update(when='', what='寄報價單給客戶')
        data = self.picked(ai, md=md)
        self.edit(data, ('[__] 前寄報價單', '10/16 前寄報價單'))
        self.assertEqual(len(data['ask']), 1)                            # 「日期未定」 would be wrong from here on
        self.answers = [self.changed(todo=[{**AI['todo'][1], 'when': '10/16'}]), FINE]
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.assertIn(('10/16', '陳小華', '寄報價單給客戶'), self.todo(data))

    def test_a_blank_in_a_sentence_filled_in(self):
        ai = self.changed()
        ai['decisions'][2]['text'] = '退貨期限改為 [__] 天'
        data = self.picked(ai, md=MD.replace('退貨申請改由客服統一處理', '退貨期限改為 [__] 天'))
        self.assertEqual(data['decisions'][2]['text'], '退貨期限改為 ＿＿ 天')
        self.edit(data, ('改為 [__] 天', '改為 14 天'))
        self.assertEqual((data['decisions'][2]['text'], data['ask']), ('退貨期限改為 14 天', []))
        data = self.picked(md=MD.replace('訪客不能直接結帳', '[__] 前完成'))      # which the item leaves out
        self.edit(data, ('[__] 前完成', '10/20 前完成'))
        self.assertEqual((data['decisions'][0]['text'], data['ask']), ('官網改用會員系統登入', []))

    def test_an_edit_elsewhere_changes_nothing(self):
        data = self.picked()
        before = copy.deepcopy({k: data[k] for k in kp.ITEMS})
        self.edit(data, ('確認線上商店改版的進度', '確認線上商店改版的進度與預算'))
        self.assertEqual(({k: data[k] for k in kp.ITEMS}, data['ask']), (before, []))

    def test_an_undo_brings_the_items_back_without_the_ai(self):
        data = self.picked()
        before = copy.deepcopy({k: data[k] for k in kp.ITEMS})
        self.edit(data, ('雙十一活動提前到 11/8 開跑', '雙十一活動不提前'), ('| 寄報價單 | 陳小華', '| 寄報價單 | 林大同'))
        self.assertTrue(data['ask'])
        kp.follow(data, MD)
        self.assertEqual(({k: data[k] for k in kp.ITEMS}, data['ask']), (before, []))

    def test_the_ai_changes_only_what_the_edit_touched(self):
        data = self.picked()
        md = self.edit(data, ('雙十一活動提前到 11/8 開跑', '雙十一活動延後到 11/18 開跑，先辦會員預購'))
        ai = self.changed(headline={'text': '9 月訂單比目標多 480 筆，達成率 124%', 'from': [10]})    # reworded for no reason
        ai['decisions'][1]['text'] = '雙十一活動延後到 11/18 開跑'
        ai['todo'][0]['what'] = '換按鈕'
        self.answers = [ai, FINE]
        self.asked.clear()
        fresh = kp.ask_again(data, self.ask)
        kp.take_in(data, fresh)
        self.assertEqual([i['text'] for i in data['decisions']],
                         ['官網改用會員系統登入', '雙十一活動延後到 11/18 開跑', '退貨申請改由客服統一處理'])
        self.assertEqual(data['headline']['text'], '9 月訂單達成率 124%')
        self.assertEqual(self.todo(data)[0][2], '更換購物車頁面的結帳按鈕')
        self.assertEqual(data['ask'], [])
        self.assertIn('修改前：雙十一活動提前到 11/8 開跑。\n修改後：雙十一活動延後到 11/18 開跑，先辦會員預購。', self.asked[0][1][kp.EDITS])
        self.assertEqual(json.loads(self.asked[1][1][kp.POINTS])['numbers'], [])      # only the new item is checked again
        self.assertEqual(data['key'], kp.key(md))
        self.assertFalse(any(i.get('again') for name in kp.LISTS for i in data[name]))

    def test_two_figures_from_one_line_stay_two_and_nothing_comes_from_lines_nobody_touched(self):
        data = self.picked()
        self.edit(data, ('退貨申請改由客服統一處理', '退貨申請維持現狀，暫不調整'))
        ai = self.changed(numbers=[AI['numbers'][1], AI['numbers'][0]])          # both from line 10, the other way round
        ai['decisions'][2]['text'] = '退貨申請維持現狀'
        ai['decisions'].append({'text': '購物車頁面先換結帳按鈕', 'from': [12]})
        self.answers = [ai, FINE]
        self.asked.clear()
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.assertEqual(sorted(n['label'] for n in data['numbers']), ['9 月累積訂單', '達成率'])
        self.assertEqual([i['text'] for i in data['decisions']], ['官網改用會員系統登入', '雙十一活動提前到 11/8 開跑', '退貨申請維持現狀'])
        prompt, files = self.asked[1]                                    # the second look knows what the user changed
        self.assertIn(kp.JUST_EDITED['zh-TW'], prompt)
        self.assertIn('修改後：退貨申請維持現狀，暫不調整。', files[kp.EDITS])

    def test_an_item_the_ai_leaves_out_for_no_reason_stays(self):
        data = self.picked()
        self.edit(data, ('退貨申請改由客服統一處理', '退貨申請暫時照舊，下次再談'))
        self.answers = [self.changed(decisions=AI['decisions'][:1]), FINE]
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.assertEqual([i['text'] for i in data['decisions']], ['官網改用會員系統登入', '雙十一活動提前到 11/8 開跑'])

    def answered(self, data: dict, *answers):
        self.answers = list(answers)
        kp.take_in(data, kp.ask_again(data, self.ask))

    def test_a_bar_follows_its_own_line(self):
        md = MD.replace('官網 1,240 筆、App 860 筆、門市 380 筆。', '\n\n- 官網 120 筆\n- App 95 筆\n- 門市 120 筆')
        ai = self.at(md)
        ai['figure'].update({'from': [11, 12, 13]}, items=[{'label': n, 'value': v} for n, v in (('官網', 120), ('App', 95), ('門市', 120))])
        data = self.picked(ai, md=md)
        self.edit(data, ('官網 120 筆', '官網 150 筆'))
        self.assertEqual(([i['value'] for i in data['figure']['items']], data['ask']), ([150, 95, 120], []))

    def test_words_an_item_leaves_out_may_turn_it_round(self):
        ai = self.changed(headline={'text': '9 月訂單超過目標', 'from': [10]})
        ai['decisions'][2] = {'text': '訂單系統已經上線', 'from': [16]}
        data = self.picked(ai, md=MD.replace('退貨申請改由客服統一處理', '上週訂單系統已經上線'))
        self.edit(data, ('上週訂單系統', '下週訂單系統'), ('2,480 筆', '1,480 筆'), ('124%', '74%'))
        self.assertEqual([n['value'] for n in data['numbers']], ['1,480', '74'])
        self.assertTrue(data['headline']['again'] and data['decisions'][2]['again'])
        self.assertEqual(len(data['ask']), 2)
        data = self.picked()
        self.edit(data, ('9 月累積訂單', '9 月取消訂單'))
        self.assertEqual([(n['label'], bool(n.get('again'))) for n in data['numbers']], [('9 月取消訂單', False), ('達成率', True)])

    def test_until_the_ai_has_answered_the_block_says_only_what_is_sure(self):
        data = self.picked()
        self.edit(data, ('達成率 124%，目標', '達成率還在核對，目標'))
        self.assertEqual(kp.as_shown(data)['headline']['text'], '9 月訂單達成率 124%')      # for the minute it takes
        kp.settle(data)
        shown = kp.as_shown(data)
        self.assertEqual((shown['headline']['text'], shown['numbers'], shown['figure']), ('官網改用會員系統登入', [], None))
        self.assertEqual([i['text'] for i in shown['decisions']], ['雙十一活動提前到 11/8 開跑', '退貨申請改由客服統一處理'])
        self.assertEqual((data['headline']['text'], len(data['numbers']), len(data['ask'])), ('9 月訂單達成率 124%', 2, 1))      # it waits
        self.edit(data, ('訪客不能直接結帳', '訪客也可以結帳'), ('先換購物車頁面的結帳按鈕', '先換購物車和商品頁面的結帳按鈕'), (PHOTOS, PHOTOS + '| 7 | 訂會議室 | 陳小華 | 訂下次會議的會議室。 |\n'))
        shown = kp.as_shown(data)                    # still no answer: what is edited now is dealt with at once
        self.assertEqual((shown['headline']['text'], shown['decisions'][0]['text']), ('雙十一活動提前到 11/8 開跑', '官網改用會員系統登入，訪客也可以結帳'))
        self.assertIn(('10/14', '王小明', '更換結帳按鈕'), self.todo(shown))  # of the two times its row names, the one the AI picked
        self.assertIn(('', '陳小華', '訂會議室'), self.todo(shown))
        data = self.picked()
        self.edit(data, ('達成率 124%，目標', '達成率還在核對，目標'))
        kp.settle(data)
        ai = self.changed(headline={'text': '9 月累積訂單 2,480 筆', 'from': [10]}, numbers=AI['numbers'][:1])
        self.answered(data, ai, FINE)
        self.assertEqual((data['ask'], data['quiet'], kp.as_shown(data) is data), ([], False, True))
        self.assertEqual((data['headline']['text'], [n['label'] for n in data['numbers']]), ('9 月累積訂單 2,480 筆', ['9 月累積訂單']))
        self.assertEqual((len(data['decisions']), len(data['figure']['items'])), (3, 3))

    def test_a_new_agreement_stands_in_for_a_headline_that_waits(self):
        start = MD.index('1. ')
        agreed = MD[start:MD.index('\n## ', start)]
        data, last = self.picked(self.changed(decisions=[]), md=MD.replace(agreed, '')), agreed.splitlines()[-1]
        self.edit(data, ('2,480', '2,580'), (MD[start - 9:start], MD[start - 9:start] + last + '\n'))
        self.assertEqual(len(self.waiting(data)), 1)                     # the headline
        kp.take_in(data, None)
        shown = kp.as_shown(data)
        self.assertEqual((shown['headline']['text'], shown['decisions']), (AI['decisions'][2]['text'], []))

    def test_what_waited_for_the_ai_is_gone_before_it_answers(self):
        data = self.picked()
        md = self.edit(data, ('3. 退貨申請改由客服統一處理。', '3. 退貨申請改由客服統一處理。客戶還沒同意。'))
        kp.take_in(data, None)
        kp.follow(data, md.replace('3. 退貨申請改由客服統一處理。客戶還沒同意。\n', ''))       # deleted
        self.assertEqual((len(data['decisions']), data['ask'], data['quiet']), (2, [], False))
        kp.follow(data, md)
        kp.take_in(data, None)
        kp.follow(data, MD)                          # and undone: the items as they were
        self.assertEqual(([i['text'] for i in data['decisions']], data['ask'], data['quiet']), ([i['text'] for i in AI['decisions']], [], False))

    def test_a_headline_whose_line_stands_under_another_title_now(self):
        data = self.picked()
        self.edit(data, ('### （一）訂單成效', '### （一）訂單成效（待確認）'))       # no agreement, and all the same not sure any more
        self.assertEqual(self.waiting(data), ['9 月訂單達成率 124%'])

    def test_an_agreement_under_a_title_that_may_say_otherwise(self):
        """The title changes, then the words, or the other way round: until the AI has looked, nothing there counts as agreed."""
        edits = (('四、初步共識', '四、初步共識與其他意見'), ('提前到 11/8 開跑', '提前到 11/8 開跑，先從官網開始'))
        for steps in (edits, edits[::-1]):
            data = self.picked()
            for step in steps:
                self.edit(data, step)
            kp.take_in(data, None)
            self.assertEqual((kp.as_shown(data)['decisions'], len(data['decisions'])), ([], 3), steps)

    def test_a_figure_that_gives_way_to_words_takes_judgement(self):
        data = self.picked()
        self.edit(data, ('達成率 124%', '達成率還在核對'), ('9 月累積訂單 2,480 筆', '9 月累積訂單尚未公布'))
        self.assertEqual(data['headline']['text'], '9 月訂單達成率 124%')
        self.assertTrue(data['headline']['again'] and all(n['again'] for n in data['numbers']))
        self.edit(data, ('10/14 前寄報價單', '下週五前寄報價單'), ('10/21 前完成', '[__] 前完成'))      # of an action, a time is a time
        self.assertIn(('下週五', '陳小華', '寄報價單給客戶'), self.todo(data))
        self.assertIn(('', '陳小華', '完成雙十一活動頁面初稿'), self.todo(data))
        self.assertFalse(any(i.get('again') for i in data['todo']))
        data = self.picked()
        self.edit(data, ('9 月累積訂單 2,480 筆', '9 月累積訂單數千筆'))
        self.assertEqual((data['numbers'][0]['value'], data['numbers'][0]['again']), ('2,480', True))

    def test_a_date_with_its_day_of_the_week_follows(self):
        ai = self.changed()
        ai['todo'][3].update(when='10/8', what='說明是否加開夜間客服')
        data = self.picked(ai, md=MD.replace('| 評估是否加開夜間客服。', '| 10/8（四）前說明是否加開夜間客服。'))
        self.edit(data, ('10/8（四）前', '10/12（一）前'))
        self.assertEqual((self.todo(data)[0], data['ask']), (('10/12', '林大同', '說明是否加開夜間客服'), []))

    def test_a_schedule_moved_by_a_week(self):
        """What one edit puts in is what the next one replaces: 10/14 is 10/21 now, and 10/21 is 10/28."""
        ai = self.changed()
        ai['decisions'][2]['text'] = '會員票 300 元'
        ai['numbers'] = [{'value': '300', 'unit': '元', 'label': '會員票', 'from': [16]}]
        data = self.picked(ai, md=MD.replace('10/14 前寄報價單給客戶。', '10/14 前寄報價單給客戶，10/21 前確認訂單。')
                           .replace('退貨申請改由客服統一處理', '會員票 300 元，非會員票 500 元'))
        self.edit(data, ('10/14 前寄報價單給客戶，10/21 前確認', '10/21 前寄報價單給客戶，10/28 前確認'),
                  ('會員票 300 元，非會員票 500 元', '會員票 500 元，非會員票 800 元'),
                  ('官網 1,240 筆、App 860 筆、門市 380 筆', '官網 1,300 筆、App 1,240 筆、門市 860 筆'))
        self.assertIn(('10/21', '陳小華', '寄報價單給客戶'), self.todo(data))
        self.assertEqual((data['decisions'][2]['text'], data['numbers'][0]['value']), ('會員票 500 元', '500'))
        self.assertEqual([i['value'] for i in data['figure']['items']], [1300, 1240, 860])
        self.assertEqual(self.waiting(data), ['9 月訂單達成率 124%'])         # its line has other figures now
        ai['decisions'][2]['text'] = '北區由王小明負責'                      # two people change places: which one is meant?
        data = self.picked(ai, md=MD.replace('退貨申請改由客服統一處理', '北區由王小明負責，南區由林大同負責'))
        self.edit(data, ('北區由王小明負責，南區由林大同負責', '北區由林大同負責，南區由王小明負責'))
        self.assertEqual(self.waiting(data), ['北區由王小明負責'])
        self.assertIsNone(kp.put('甲客戶報價', [[(0, 3, '乙門市')], [(1, 5, '廠商估價')]]))              # about the same words

    def test_an_english_word_in_a_chinese_sentence(self):
        data = self.picked()
        self.edit(data, ('官網改用會員系統', 'App 改用會員系統'), ('退貨申請改由客服統一', '退貨申請改由 Amy 統一'))
        self.assertEqual([i['text'] for i in data['decisions'][::2]], ['App 改用會員系統登入', '退貨申請改由 Amy 統一處理'])
        self.assertEqual(data['ask'], [])

    def test_the_day_of_the_meeting_put_right(self):
        ai = self.changed()
        ai['todo'][3]['when'] = '10/8'
        md = MD.replace('| 評估是否加開夜間客服。', '| 明天前評估是否加開夜間客服。')
        data = self.picked(ai, md=md)
        self.assertEqual((data['date'], self.todo(data)[0]), ('10/7（三）', ('10/8', '林大同', '評估是否加開夜間客服')))
        data['decisions'].append({'text': '10/20 前回覆客戶', 'from': [], 'typed': True, 'id': 99})
        self.edit(data, ('2026/10/07（三）', '2026/10/08（四）'))
        self.assertEqual((data['met'], data['date'], self.waiting(data)), ('2026-10-08', '10/8（四）', ['評估是否加開夜間客服']))
        self.assertIn('2026/10/08', data['ask'][0]['now'])
        self.edit(data, ('下次會議 10/14（三）', '下次會議 10/15（四）'))        # another day than the meeting's
        self.assertEqual(data['met'], '2026-10-08')
        kp.settle(data)                              # nobody has said which day that is now; what is to be done is not in doubt
        self.assertEqual([i for i in self.todo(kp.as_shown(data)) if '夜間' in i[2]], [('明天', '林大同', '評估是否加開夜間客服')])
        kp.follow(data, md)                          # and back
        self.assertEqual((data['met'], data['date'], data['ask']), (MET, '10/7（三）', []))
        ai['todo'][3]['what'] = '10/8 評估是否加開夜間客服'                    # unless that names the day too
        data = self.picked(ai, md=md)
        self.edit(data, ('2026/10/07（三）', '2026/10/08（四）'))
        kp.settle(data)
        self.assertEqual([i for i in self.todo(kp.as_shown(data)) if '夜間' in i[2]], [('明天', '林大同', '夜間客服評估')])

    def test_a_day_without_its_month(self):
        ai = self.changed()
        ai['todo'][1]['when'] = '10/17 前'
        data = self.picked(ai, md=MD.replace('10/14 前寄報價單給客戶', '17 日說明會前寄報價單給客戶'))
        self.assertIn(('10/17 前', '陳小華', '寄報價單給客戶'), self.todo(data))
        self.edit(data, ('17 日說明會', '19 日說明會'))
        self.assertEqual(len(data['ask']), 1)                            # 10/17 is not right any more
        kp.settle(data)
        self.assertIn((None, '陳小華', '寄報價單'), self.todo(kp.as_shown(data)))      # that is when the talk is

    def test_a_day_its_lines_do_not_bear_out_any_more(self):
        """Until the AI has answered, the day it picked stands only as long as everything around that time reads the same."""
        row, talk = '10/14 前寄報價單給客戶。', '報價單 10/14 前要交給客戶。'
        for was, old, now, day in (
                (row, row, '10/14 前寄報價單和規格表給客戶。', '10/14'), ('下週三前寄報價單給客戶。', '給客戶', '和規格表給客戶', '10/14'),
                (row, row, '10/14 收到規格後寄報價單給客戶。', None), (row, row, '寄報價單給 10/14 來訪的客戶。', None),
                (row + '10/30 前收回簽名。', '10/14 前寄報價單給客戶。10/30 前收回簽名。', '10/14 前收到規格。10/30 前寄報價單給客戶。', None),
                (row, row, '寄報價單給客戶，日期再約。', ''),
                ('寄報價單給客戶。', talk, '報價單 10/16 前要交給客戶。', None), ('寄報價單給客戶。', talk, '交報價單的日期再討論。', '')):
            md = MD.replace(row, was).replace('（二）改版時程\n', f'（二）改版時程\n\n{talk}\n')
            at = [n for n, x in enumerate(kp.lines_of(md), 1) if x.title == '寄報價單' or old == talk == x.text]
            ai = self.at(md)
            ai['todo'][1].update({'row': at[-1], 'from': at})
            data = self.picked(ai, md=md)
            self.assertIn(('10/14', '陳小華', '寄報價單給客戶'), self.todo(data), was)
            self.edit(data, (old, now))
            kp.settle(data)
            self.assertEqual([i['when'] for i in kp.as_shown(data)['todo'] if '寄報價單' in i['what']], [day], (was, now))

    def test_a_time_the_ai_has_said_is_not_by_when(self):
        """10/31 前下單的客人: the AI has seen that time and given the action no day, or another one. However the row is put
        now, it has none by itself until the AI has looked again. A time the AI has not seen yet may be by when."""
        gift, talk = '10/31 前下單的客人加送贈品。', '贈品 10/21 前要寄出。'
        for was, now, picked, day in ((gift, '10/31 前訂購的客人加送贈品。', '', None), (gift, '11/15 前下單的客人加送贈品。', '', None),
                                      ('整理 10/31 前下單的客人。', '10/31 前下單的客人先整理。', '', None), (gift, '加送贈品給客人。', '', ''),
                                      (talk, '贈品 10/23 前要寄出。', '10/21', None), ('加送贈品給客人。', '10/21 前加送贈品給客人。', '', '10/21'),
                                      ('10/21 前加送贈品給客人。', '10/21 前把贈品送給客人。', '10/21', '10/21'),
                                      ('10/21 前加送贈品給客人。', '10/23 前把贈品送給客人。', '10/21', '10/23'), ('10/21 前加送贈品給客人。', '10 月底前把贈品送給客人。', '10/21', '10 月底'),
                                      ('10/21 前加送贈品給客人。', '加送贈品給客人，10/25 前寄出。', '10/21', '10/25'),
                                      ('下週三前加送贈品。', '下週三前把贈品送出。', '10/14', '下週三'), ('贈品 10/21 前送出。', '10/21 前送出贈品。', '10/21', '10/21'),
                                      ('下週三前報名的客人先寄提醒信。', '下週三前登記的客人先寄提醒信。', '', None)):
            md = MD.replace('更新 20 件商品的照片。', gift if was == talk else was).replace('（二）改版時程\n', f'（二）改版時程\n\n{talk}\n')
            at = [n for n, x in enumerate(kp.lines_of(md), 1) if x.title == '更新商品照片' or picked and was == talk == x.text]
            ai = self.at(md)
            ai['todo'][5] = {'row': at[-1], 'when': picked, 'who': ['王小明'], 'what': '更新商品照片', 'from': at}
            data = self.picked(ai, md=md)
            self.assertIn((picked, '王小明', '更新商品照片'), self.todo(data), was)
            self.edit(data, (was, now))
            kp.settle(data)
            self.assertIn((day, '王小明', '更新商品照片'), self.todo(kp.as_shown(data)), (was, now))
        data, row = self.picked(), '| 7 | 首頁橫幅 | 黃建國 | {} |\n'.format              # a row the AI has not seen yet
        for was, now, day in ((PHOTOS, PHOTOS + row('首頁橫幅 10/21 前上線。'), None), (row('首頁橫幅 10/21 前上線。'), row('10/21 前把首頁橫幅上線。'), '10/21')):
            self.edit(data, (was, now))
            kp.settle(data)
            self.assertIn((day, '黃建國', '首頁橫幅'), self.todo(kp.as_shown(data)), now)

    def test_a_day_that_moves_in_the_discussion(self):
        """The line still names the day when the work is put off, or gets one when it had none: the AI looks again, unless
        the action's own row has the day."""
        talk = '報價單 10/14 前要交給客戶。'
        for was, now, day, asks in ((talk, '報價單原訂 10/14 前要交給客戶，現在延到 10/21。', '10/14', 1), (talk, '報價單 10/14 前來不及交給客戶。', '10/14', 1),
                                    ('報價單要交給客戶。', talk, '', 1), (talk, '報價單 10/14 前要交給客戶，並附上型錄。', '10/14', 0)):
            for own in ('寄報價單給客戶。', '10/14 前寄報價單給客戶。'):
                md = MD.replace('10/14 前寄報價單給客戶。', own).replace('（二）改版時程\n', f'（二）改版時程\n\n{was}\n')
                at = [n for n, x in enumerate(kp.lines_of(md), 1) if x.title == '寄報價單' or x.text == was]
                ai = self.at(md)
                ai['todo'][1].update({'row': at[-1], 'from': at, 'when': '10/14' if '10/14' in own else day})
                data = self.picked(ai, md=md)
                self.edit(data, (was, now))
                asked = asks if own == '寄報價單給客戶。' else 0
                self.assertEqual((len(data['ask']), sum(bool(i.get('again')) for i in data['todo'])), (asked, asked), (was, now, own))
                kp.settle(data)
                shown = next(i for i in self.todo(kp.as_shown(data)) if '寄報價單' in i[2])
                self.assertEqual(shown, (None if asked else '10/14', '陳小華', '寄報價單給客戶'), (was, now, own))
        md = MD.replace('10/14 前寄報價單給客戶。', '寄報價單給客戶。').replace('（二）改版時程\n', f'（二）改版時程\n\n{talk}\n')
        ai, at = self.at(md), [n for n, x in enumerate(kp.lines_of(md), 1) if x.title == '寄報價單' or x.text == talk]
        ai['todo'][1].update({'row': at[-1], 'from': at, 'when': '10/14'})
        moved = (talk, '報價單延到 10/21 前交給客戶，不是 10/14。')
        for other, what in ((('寄報價單給客戶。', '跟客戶說明新的價格。'), '寄報價單'),
                            (('五、行動方案', '五、行動方案（暫緩）'), '寄報價單給客戶')):
            for steps in ((moved, other), (other, moved)):       # its words or its title are in doubt too, whichever comes first
                data = self.picked(ai, md=md)
                for step in steps:
                    self.edit(data, step)
                kp.settle(data)
                self.assertIn((None, '陳小華', what), self.todo(kp.as_shown(data)), steps)

    def test_an_action_goes_by_its_own_row(self):
        ai = self.changed()
        ai['todo'][4].update({'from': [23, 20]}, when='10/14 後')           # its time stands in the row above
        data = self.picked(ai, md=MD.replace('把退貨流程寫成', '報價單寄出後，把退貨流程寫成'))
        late = lambda: next(i for i in data['todo'] if '退貨' in i['what'])    # noqa: E731
        self.edit(data, ('| 寄報價單 | 陳小華 |', '| 寄報價單 | 周美玲 |'))
        self.assertEqual((late()['who'], data['ask']), (['王小明', '林大同'], []))
        self.edit(data, ('10/14 前寄報價單', '10/20 前寄報價單'))
        self.assertTrue(late()['again'])
        self.assertEqual(len(data['ask']), 1)

    def test_an_agreement_typed_with_a_pause_in_the_middle(self):
        data, last = self.picked(), '3. 退貨申請改由客服統一處理。'
        md = self.edit(data, (last, last + '\n4. 門市週末延長。'))
        self.answered(data, self.at(md))                                 # nothing to pick from half a sentence yet
        self.assertEqual((len(data['decisions']), data['ask']), (3, []))
        md = self.edit(data, ('門市週末延長。', '門市週末延長營業到 22:00。'))
        ai = self.at(md)
        ai['decisions'].append({'text': '門市週末營業到 22:00', 'from': [17]})
        self.answered(data, ai, FINE)
        self.assertEqual([i['text'] for i in data['decisions']][2:], ['退貨申請改由客服統一處理', '門市週末營業到 22:00'])

    def test_a_line_no_item_stands_on_that_says_something_else_now(self):
        """The AI left it out as it was; put another way it may belong in the block."""
        line, now = '退貨申請改由客服統一處理。', '退貨申請改由客服統一處理。客戶已經同意。'
        data, texts = self.picked(), [i['text'] for i in AI['decisions']]
        self.edit(data, (line, line + '客戶後來沒有同意，下次再談。'))
        self.answered(data, self.changed(decisions=AI['decisions'][:2]), FINE)
        self.assertEqual(([i['text'] for i in data['decisions']], data['ask']), (texts[:2], []))
        self.edit(data, (line + '客戶後來沒有同意，下次再談。', now))         # agreed after all
        self.assertEqual(data['ask'], [{'was': '', 'now': now}])
        self.answered(data, AI, FINE)
        self.assertEqual([i['text'] for i in data['decisions']], texts)

    def test_the_same_words_twice_in_the_minutes(self):
        again = PHOTOS.replace('| 6 |', '| 7 |')
        md = MD.replace('二、會議目的\n', '二、會議目的\n\n- 退貨申請改由客服統一處理。\n').replace(PHOTOS, PHOTOS + again)
        data = self.picked(self.at(md), md=md)
        self.assertEqual(len(data['todo']), 7)
        self.edit(data, ('\n- 退貨申請改由客服統一處理。\n', ''), (again, ''))
        self.assertEqual((len(data['decisions']), len(data['todo']), data['ask']), (3, 6, []))

    def test_lines_and_rows_that_only_moved(self):
        data = self.picked()
        before = copy.deepcopy(data)
        five, six = (row for row in MD.splitlines(True) if row.startswith(('| 5 |', '| 6 |')))
        self.edit(data, (five + six, six.replace('6', '5', 1) + five.replace('5', '6', 1)),
                  ('2. 雙十一活動提前到 11/8 開跑。\n3. 退貨申請改由客服統一處理。', '2. 退貨申請改由客服統一處理。\n3. 雙十一活動提前到 11/8 開跑。'))
        self.assertEqual({k: data[k] for k in kp.ITEMS}, {k: before[k] for k in kp.ITEMS})
        self.assertEqual(data['ask'], [])

    def test_a_heading_or_a_column_with_another_name_changes_nothing(self):
        for names in (('五、行動方案', '五、後續追蹤'), ('| 追蹤事項 | 負責 |', '| 工作內容 | 承辦人 |')):
            data = self.picked()
            before = self.todo(data)
            self.edit(data, names)
            self.assertEqual((self.todo(data), data['ask']), (before, []), names)

    def test_a_row_whose_blank_was_filled_in_has_its_date_without_the_ai_too(self):
        ai = self.changed()
        ai['todo'][1]['when'] = ''
        data = self.picked(ai, md=MD.replace('10/14 前寄報價單給客戶', '[__] 前寄報價單給客戶'))
        self.edit(data, ('[__] 前寄報價單', '10/16 前寄報價單'))
        kp.settle(data)
        self.assertIn(('10/16', '陳小華', '寄報價單'), self.todo(kp.as_shown(data)))

    def test_a_headline_that_does_not_hold_and_nothing_agreed_to_take_its_place(self):
        md = re.sub('(?s)## 四、.*?(?=## 五)', '', MD)
        ai = {**self.at(md), 'decisions': []}
        data = self.picked(ai, md=md)
        self.edit(data, ('達成率 124%，目標', '達成率還在核對，目標'))
        ai['headline'] = {'text': '9 月訂單 2,480 筆', 'from': [10]}
        self.answered(data, ai, {'fix': [], 'drop': [{'id': 'headline'}]})
        self.assertEqual((data['headline']['text'], data['ask']), ('更換購物車頁面的結帳按鈕', []))      # not what was refused
        for todo, text in ((data['todo'], '更換購物車頁面的結帳按鈕'), ([], '')):      # that line is gone as well
            data.update(headline={'id': 1, 'text': '', 'from': []}, todo=todo)
            kp.headed(data)
            self.assertEqual(data['headline']['text'], text)
        self.assertEqual(kp.tables(data), [])

    def test_an_ai_that_does_not_answer_is_asked_later_and_not_for_ever(self):
        data = self.picked()
        md = self.edit(data, ('雙十一活動提前到 11/8 開跑', '雙十一活動不提前'), ('| 更換結帳按鈕 | 王小明 | 10/14 前先換', '| 更換結帳按鈕 | 王小明 | 先不換'))
        for n in range(len(kp.LATER) + 1):
            self.assertEqual(len(data['ask']), 2)
            self.assertEqual(kp.behind(data, md), n == 0)                # after a failure not again right away
            data['ask_later'] = 0
            self.assertTrue(kp.behind(data, md))
            kp.take_in(data, kp.ask_again(data, self.ask))
            shown = kp.as_shown(data)                                    # from then on the line's own words, and the row's
            self.assertEqual([i['text'] for i in shown['decisions']], ['官網改用會員系統登入', '雙十一活動不提前', '退貨申請改由客服統一處理'])
            self.assertIn('更換結帳按鈕', [i['what'] for i in shown['todo']])
            self.assertAlmostEqual(data['ask_later'] - kp.time.time(), [*kp.LATER, 10 ** 9][n], delta=60)
        self.assertEqual((len(data['ask']), kp.behind(data, md)), (2, False))        # nobody asks any more
        md = self.edit(data, ('目標是 2,000 筆', '目標是 2,100 筆'))       # until the minutes change again
        self.assertTrue(kp.behind(data, md))

    def test_actions_under_a_title_that_may_say_they_are_over(self):
        """The AI is asked, and until it has answered they stay as they are: nobody loses what they are to do."""
        ai = self.changed()
        ai['todo'] = ai['todo'][2:]
        for new in ('五、行動方案（暫緩）', '五、行動方案（已完成 2 項，剩 4 項）', '五、上次會議行動方案'):
            data = self.picked()
            before = self.todo(data)
            self.edit(data, ('五、行動方案', new))
            self.assertEqual([i.get('again') for i in data['todo']], ['title'] * 6, new)
            self.assertEqual(data['ask'][0]['under'], ['五、行動方案', new])
            kp.take_in(data, kp.ask_again(data, self.ask))               # no answer
            self.assertEqual((self.todo(kp.as_shown(data)), len(data['ask'])), (before, 6), new)
            self.answered(data, ai, FINE)
            self.assertEqual((self.todo(data), data['ask']), (before[2:], []), new)
            self.edit(data, ('評估是否加開夜間客服。 |\n', '評估是否加開夜間客服，並估算人力。 |\n'), (PHOTOS, PHOTOS + '| 7 | 訂會議室 | 陳小華 | 訂下次會議的會議室。 |\n'))
            kp.take_in(data, None)                                       # neither those two nor the new one: nobody has judged
            self.assertEqual(len(kp.as_shown(data)['todo']), 4, new)
            more = self.at(data['minutes'])                              # the AI has all of them back, asked about two rows only
            more['todo'][3]['what'] = '評估夜間客服並估算人力'
            more['todo'].append({'row': 25, 'when': '', 'who': ['陳小華'], 'what': '訂下次會議的會議室', 'from': [25]})
            self.answered(data, more, FINE)
            self.assertEqual([i['what'] for i in data['todo']], ['完成雙十一活動頁面初稿', '評估夜間客服並估算人力', '把退貨流程寫成一頁說明',
                                                                 '更新 20 件商品的照片', '訂下次會議的會議室'], new)
            for now in ('五、本週行動方案', '五、上次會議追蹤與本次行動方案'):
                data = self.picked(ai, md=MD.replace('五、行動方案', new))
                self.edit(data, (new, now))                              # to be done after all, or that may be so: two rows no item has
                self.assertEqual([e['now'].split('｜')[0] for e in data['ask'] if not e['was']], ['更換結帳按鈕', '寄報價單'], (new, now))
                self.answered(data, AI, FINE)
                self.assertEqual(sorted(self.todo(data)), sorted(before), (new, now))


class Docs:
    """The meeting's Google Doc (docsim.py): what it has is read, changed and checked for its revision like Google's."""

    def __init__(self, md: str, tables: list = ()):
        flat = docsim.flatten(fake_doc(md))
        if tables:                                   # as the uploaded Word file leaves it: above the first heading
            at = next(i for i in range(len(flat)) if self.starts_heading(flat, i))
            block = []
            for n, t in enumerate(tables):
                block += [('N', 'NORMAL_TEXT', None)] if n else []
                block += self.table(t)
            flat[at:at] = block
        self.flat, self.n, self.sent, self.comments, self.suggested = flat, 1, [], [], False

    @staticmethod
    def starts_heading(flat: list, i: int) -> bool:
        end = next((k for k in range(i, len(flat)) if flat[k][0] in 'NTE'), i)
        return i > 0 and flat[i - 1][0] == 'N' and flat[end][0] == 'N' and flat[end][1].startswith('HEADING')

    @staticmethod
    def table(t) -> list:
        out = [('T',)]
        for row in t.rows:
            out.append(('R',))
            for c in row:
                out.append(('C', c.down, c.across, c.pad[1] / 20, c.pad[3] / 20) if c else ('C', 1, 1, 5, 5))
                for p in c.pars if c else [None]:
                    for ch in p.text if p else '':
                        out += [('c', ch)] + [('x',)] * (ds.u16(ch) == 2)
                    out.append(('N', 'NORMAL_TEXT', 'li' if p and p.bullet else None))
        return out + [('E',)]

    def get(self, doc_id: str = '') -> dict:
        doc = docsim.unflatten(self.flat, f'r{self.n}')
        if self.suggested:
            doc['body']['content'][1]['paragraph']['elements'][0]['textRun']['suggestedInsertionIds'] = ['s1']
        return doc

    def update(self, doc_id: str, requests: list, revision: str) -> dict:
        assert revision == f'r{self.n}', ('someone changed the Doc meanwhile', revision, self.n)
        docsim.apply(self.flat, requests)
        self.n += 1
        self.sent.append(requests)
        return {'writeControl': {'requiredRevisionId': f'r{self.n}'}}

    def typed(self, old: str, new: str, nth: int = 0):
        """A colleague replaces words, the `nth` place that has them."""
        text = ''.join(t[1] if t[0] == 'c' else '\0' for t in self.flat)
        at = -1
        for _ in range(nth + 1):
            at = text.index(old, at + 1)
        nxt = next(t for t in self.flat[at:] if t[0] == 'N')
        self.flat[at:at + len(old)] = [('N', nxt[1], nxt[2]) if ch == '\n' else ('c', ch) for ch in new]
        self.n += 1

    def put(self, at: int, tokens: list):
        self.flat[at:at] = tokens
        self.n += 1

    def leaves(self, name: str, r: int, k: int, lines: list):
        """A colleague leaves these lines in a cell of the block: words typed, lines added, moved, cut."""
        cell = view.seen(self.get())[name].cells[r][k]
        look = next(t for t in self.flat[cell[0][0]:] if t[0] == 'N')[1]
        new = []
        for n, text in enumerate(lines):
            new += [('N', look, 'li' if n > 1 else None)] if n else []
            new += [('c', ch) for ch in text]
        self.flat[cell[0][0]:cell[-1][1] - 1] = new
        self.n += 1

    def actions(self) -> dict:
        """What is to be done -> (when, who) in the block; a date stands for every row it covers."""
        out, when = {}, ''
        for row in view.seen(self.get())['todo'].said[1:]:
            when = row[0][0] if row[0] else when
            out.update({what.split('\u3000')[0]: (when, '、'.join(row[1][0].replace(view.NB, '').split())) for what in row[2]})
        return out

    @staticmethod
    def row(*texts) -> list:
        """A row somebody adds to a table of the block: as wide as the others, with their paddings."""
        return [('R',)] + [t for text in texts for t in [('C', 1, 1, 9.15, 2.4)] + [('c', ch) for ch in text] + [('N', 'NORMAL_TEXT', None)]]

    def tables(self) -> list:
        return [s.said for s in view.seen(self.get()).values()]

    def drop_table(self, n: int):
        s = list(view.seen(self.get()).values())[n]
        del self.flat[s.start:s.end]
        self.n += 1


class InTheDoc(Points):
    """The block in a Google Doc: found, left out of the minutes, changed in place, and people's own words kept."""

    def drawn(self, answer=None, md: str = MD) -> tuple:
        data = self.picked(answer, md=md)
        docs = Docs(md, kp.tables(data))
        self.assertTrue(kp.remember(data, docs.get()))
        self.assertFalse(kp.pending(data))
        return data, docs

    def redraw(self, data: dict, docs: Docs, gone_by: int = 0) -> tuple:
        """One round of minutes_app.points_into_doc: the tables read as they should, the minutes as they did."""
        minutes, wanted = ds.doc_to_md(docs.get()), kp.tables(data)
        requests, waiting = kp.requests(data, docs.get(), docs.comments)
        if requests:
            kp.sending(data, wanted, docs.get(), waiting)
            docs.update('', requests, docs.get()['revisionId'])
            kp.drew(data, docs.get())
        self.assertEqual(ds.doc_to_md(docs.get()), minutes)
        if not waiting:
            self.assertEqual(docs.tables(), [t.said for t in wanted])
            self.assertEqual([t.shape for t in view.seen(docs.get()).values()], [t.shape for t in wanted])
            self.assertFalse(kp.pending(data))
        return requests, waiting

    def test_the_block_is_no_part_of_the_minutes(self):
        data, docs = self.drawn()
        plain = Docs(MD).get()
        self.assertEqual(ds.doc_to_md(docs.get()), ds.doc_to_md(plain))
        self.assertFalse(ds.tables_changed(docs.get(), MD))
        docs.typed('寄報價單給客戶', '寄報價單給新客戶')                    # the first place is in the block
        md = ds.doc_to_md(plain)
        self.assertEqual(ds.merge_remote(md, docs.get()), (md, []))
        docs.drop_table(3)
        self.assertEqual(ds.merge_remote(md, docs.get()), (md, []))

    def test_an_edit_of_the_minutes_finds_its_place_below_the_block(self):
        data, docs = self.drawn()
        base = ds.doc_to_md(Docs(MD).get())
        new = base.replace('10/14 前寄報價單給客戶', '10/16 前寄報價單給客戶').replace('雙十一活動提前到 11/8 開跑', '雙十一活動照原訂時間')
        block = docs.tables()
        plan = ds.plan_push(docs.get(), base, new)
        self.assertEqual(plan.conflicts, [])
        docsim.apply(docs.flat, plan.requests)
        self.assertEqual(ds.doc_to_md(docs.get()), new)
        self.assertEqual(docs.tables(), block)                           # follows later, on its own

    def test_tables_of_the_minutes_are_never_taken_for_the_block(self):
        table = '\n\n| 項目 | 說明 |\n|---|---|\n| 地點 | 會議室 |\n'
        for md in (MD, MD.replace('## 一、', table + '\n## 一、', 1), '| 行動 | 誰 |\n|---|---|\n| 寄信 | 王小明 |\n'):
            self.assertEqual(view.ours(fake_doc(md)), {}, md[:60])
        data = self.picked()
        on_top = Docs(MD.replace('## 一、', '## 筆記\n\n先看這裡\n\n## 一、', 1), kp.tables(data))
        self.assertEqual(list(view.ours(on_top.get())), ['head', 'chart', 'points', 'todo'])

    def test_other_words_change_only_their_own_lines(self):
        data, docs = self.drawn()
        kp.follow(data, MD.replace('| 寄報價單 | 陳小華 |', '| 寄報價單 | 林大同 |').replace('App 860 筆', 'App 960 筆'))
        requests, _ = self.redraw(data, docs)
        self.assertFalse(any('insertTable' in r for r in requests))
        typed = [r['insertText']['text'] for r in requests if 'insertText' in r]
        self.assertIn('林大同', typed)
        self.assertEqual(len(typed), 2)                                  # the name; more of the bar and one digit

    def test_another_number_of_rows_draws_that_table_again(self):
        data, docs = self.drawn()
        one_less = MD.replace('| 3 | 活動頁面初稿 | 陳小華 | 10/21 前完成雙十一活動頁面初稿。 |\n', '')
        kp.follow(data, one_less)
        requests, _ = self.redraw(data, docs)
        self.assertEqual([r['insertTable']['rows'] for r in requests if 'insertTable' in r], [6])
        kp.follow(data, MD)                                              # and back
        self.redraw(data, docs)

    def test_every_part_comes_and_goes(self):
        flow = {'type': 'flow', 'title': '訂購流程', 'from': ['x'],
                'steps': [{'label': '會員登入', 'note': '訪客不能|直接結帳'}, {'label': '下單', 'note': ''}, {'label': '出貨', 'note': ''}]}
        full = self.drawn()[0]
        steps = [('no open question', {'open': []}), ('no chart', {'figure': None}), ('a flow', {'figure': flow}),
                 ('no figures', {'numbers': []}), ('nothing agreed', {'decisions': []}), ('no action', {'todo': []}),
                 ('all of it', {k: full[k] for k in kp.ITEMS}), ('only a headline', {k: None if k == 'figure' else [] for k in kp.ITEMS[1:]}),
                 ('all of it again', {k: full[k] for k in kp.ITEMS})]
        data, docs = self.drawn()
        for name, fields in steps:
            with self.subTest(name):
                data.update(copy.deepcopy(fields))
                self.redraw(kp.number(data), docs)
        self.assertEqual(len(docs.tables()), 4)

    def test_a_table_an_open_comment_is_on_waits(self):
        data, docs = self.drawn()
        docs.comments = ['完成雙十一活動頁面初稿']
        kp.follow(data, MD.replace('| 6 | 更新商品照片 | 王小明 | 更新 20 件商品的照片。 |\n', '').replace('App 860', 'App 960'))
        requests, waiting = self.redraw(data, docs)
        self.assertEqual(waiting, ['todo'])                              # drawing it again would lose the comment's place
        self.assertTrue(requests)                                        # the chart does not wait
        self.assertTrue(kp.pending(data))
        self.assertIn('更新 20 件商品的照片', str(docs.tables()))
        docs.comments = []
        self.redraw(data, docs)
        self.assertNotIn('更新 20 件商品的照片', str(docs.tables()))
        docs.comments = ['寄報價單給客戶']                                  # words changed in place keep the comment
        kp.follow(data, data['minutes'].replace('| 寄報價單 | 陳小華 |', '| 寄報價單 | 林大同 |'))
        self.assertEqual(self.redraw(data, docs)[1], [])

    def hears(self, data: dict, docs: Docs):
        self.assertTrue(kp.touched(data, docs.get()))
        self.assertTrue(kp.behind(data, data['minutes'], docs.get()))
        kp.heard(data, docs.get())
        self.assertFalse(kp.touched(data, docs.get()))

    def test_what_a_colleague_typed_in_the_block_stays(self):
        data, docs = self.drawn()
        docs.typed('9 月訂單達成率 124%', '9 月訂單達成率 124%，超過目標')
        docs.typed('寄報價單給客戶', '寄報價單給客戶和經銷商')
        docs.typed('退貨申請改由客服統一處理', '退貨申請改由客服統一處理\n新增一項：退貨期限改成 14 天')
        self.hears(data, docs)
        self.assertFalse(kp.pending(data))                               # nothing to send back
        now = docs.tables()
        kp.follow(data, MD.replace('| 更換結帳按鈕 | 王小明 |', '| 更換結帳按鈕 | 林大同 |')
                  .replace('| 3 | 活動頁面初稿 | 陳小華 | 10/21 前完成雙十一活動頁面初稿。 |\n', ''))
        self.redraw(data, docs)                                          # another table row: drawn again with their words
        said = str(docs.tables())
        for words in ('124%，超過目標', '寄報價單給客戶和經銷商', '新增一項：退貨期限改成 14 天'):
            self.assertIn(words, said)
        self.assertEqual(docs.tables()[0], now[0])
        self.assertNotIn('完成雙十一活動頁面初稿', said)

    def test_a_person_a_colleague_put_on_one_action_stays_with_it(self):
        data, docs = self.drawn()
        docs.typed('陳小華', '周美玲', 1)                                  # the second one: 完成雙十一活動頁面初稿
        self.hears(data, docs)
        self.assertEqual(sum('周美玲' in str(row) for row in docs.tables()[3]), 1)
        kp.follow(data, MD.replace('10/14 前寄報價單給客戶', '10/12 前寄報價單給客戶'))
        self.redraw(data, docs)
        rows = {row[2][0]: row[1][0].strip('\xa0') for row in docs.tables()[3][1:]}
        self.assertEqual((rows['完成雙十一活動頁面初稿'], rows['寄報價單給客戶']), ('周美玲', '陳小華'))

    def test_a_name_typed_for_an_action_goes_where_its_row_goes(self):
        row = lambda who, when, what='報價單': f'| 1 | 寄{who}客戶{what} | 陳小華 | {when} 前寄出{what}。 |\n'      # noqa: E731
        rows = lambda *some: MD[:MD.index('| 1 |')] + ''.join(some) + MD[MD.index('\n## 六'):]               # noqa: E731

        def after(n: int, old: str, new: str, *what) -> dict:
            """What is to be sent by when and by whom, once `old` is `new`; 周美玲 was typed for the nth."""
            todo = [{'row': 19 + i, 'when': when, 'who': ['陳小華'], 'what': words, 'from': [19 + i]} for i, (when, words) in enumerate(what)]
            data, docs = self.drawn(self.changed(todo=todo), md=old)
            docs.leaves('todo', n, 1, [' 周美玲 '])
            self.hears(data, docs)
            self.assertTrue(kp.follow(data, new))
            kp.settle(data)
            self.redraw(data, docs)
            return {k: v for k, v in docs.actions().items() if '寄' in k}
        one, two = row('甲', '10/28'), row('乙', '11/4')
        a, b, c = '寄甲客戶報價單', '寄乙客戶報價單', '寄丙客戶報價單'
        for new, now in (
                # both a week later, and one like them put in above
                (rows(row('丙', '10/21'), row('甲', '11/4'), row('乙', '11/11'), PHOTOS),
                 {c: ('10/21', '陳小華'), a: ('11/4', '周美玲'), b: ('11/11', '陳小華')}),
                # later than the other one, and below it, also in other words
                (rows(two, row('甲', '11/18'), PHOTOS), {b: ('11/4', '陳小華'), a: ('11/18', '周美玲')}),
                (rows(two, row('甲', '11/18').replace('前寄出', '前用掛號重新寄出'), PHOTOS), {b: ('11/4', '陳小華'), a: ('11/18', '周美玲')}),
                # quite another description, and a row put in that reads like it did before
                (rows(row('丙', '10/28'), two, row('甲', '10/28').replace('10/28 前寄出報價單', '由業務部確認新版價格之後，連同型錄一併以掛號寄出'), PHOTOS),
                 {c: ('10/28', '陳小華'), a: ('日期未定', '周美玲'), b: ('11/4', '陳小華')}),
                # both later, and each in the other's place
                (rows(row('乙', '11/11'), row('甲', '11/18'), PHOTOS), {b: ('11/11', '陳小華'), a: ('11/18', '周美玲')}),
                # deleted, and the other one later
                (rows(row('乙', '11/11'), PHOTOS), {b: ('11/11', '陳小華')}),
                # deleted, and one for somebody else further down
                (rows(two, PHOTOS, row('丙', '11/18')), {b: ('11/4', '陳小華'), c: ('11/18', '陳小華')}),
                # something else to be sent
                (rows(row('甲', '10/28', '合約'), two, PHOTOS), {'寄甲客戶合約': ('10/28', '周美玲'), b: ('11/4', '陳小華')})):
            self.assertEqual(after(1, rows(one, two, PHOTOS), new), now)
        self.assertEqual(after(1, rows(row('甲', '10/28', '第 1 版合約'), two, PHOTOS), rows(two, row('甲', '11/18', '第 2 版合約'), PHOTOS)),
                         {b: ('11/4', '陳小華'), '寄甲客戶第 2 版合約': ('11/18', '周美玲')})

        def report(when: str, to: str = '客戶') -> str:      # rows with one title
            return f'| 1 | 寄月報 | 陳小華 | {when} 前寄給{to}。 |\n'
        last = {'寄月報': ('11/27', '周美玲')}             # the first one is done, and the next three days earlier
        self.assertEqual(after(2, rows(report('10/30'), report('11/30'), PHOTOS), rows(report('11/27'), PHOTOS)), last)
        self.assertEqual(after(2, rows(report('10/27'), PHOTOS, report('11/30')), rows(PHOTOS, report('11/27'))), last)
        self.assertEqual(after(1, rows(report('10/28', '甲客戶'), report('11/4', '乙客戶'), PHOTOS),
                               rows(report('10/21', '丙客戶'), report('11/4', '甲客戶'), report('11/11', '乙客戶'), PHOTOS),
                               ('10/28', '寄給甲客戶'), ('11/4', '寄給乙客戶')),
                         {'寄月報': ('10/21', '陳小華'), '寄給甲客戶': ('11/4', '周美玲'), '寄給乙客戶': ('11/11', '陳小華')})

    def test_a_name_typed_for_an_action_stays_when_its_row_is_written_anew(self):
        """Its title is the same: whatever its row says now, the person a colleague put there does it."""
        anew = '由業務部確認新版價格之後，連同型錄一併以掛號寄出，並在群組回報。'
        for old, new, when, what in (('10/14 前寄報價單給客戶。', anew, '', '連同型錄以掛號寄出'), ('[__]', anew, '', '連同型錄以掛號寄出'),
                                     ('[__]', '10/16 前寄報價單給客戶。', '10/16', '寄報價單給客戶'), ('10/14 前寄報價單給客戶。', '10/14 前', '10/14', '寄報價單')):
            md = MD.replace('10/14 前寄報價單給客戶。', old)
            for silent in (False, True):
                data, docs = self.drawn(md=md)
                row = next(n for n, r in enumerate(docs.tables()[3]) if any('寄報價單' in x for x in r[2]))
                docs.leaves('todo', row, 1, [' 周美玲 '])
                self.hears(data, docs)
                self.assertTrue(kp.follow(data, md.replace(old, new)))
                self.redraw(data, docs)
                if silent:
                    kp.take_in(data, None)
                    self.redraw(data, docs)
                    self.assertEqual({k: v[1] for k, v in docs.actions().items() if '寄報價單' in k}, {'寄報價單': '周美玲'}, new)
                ai = self.changed()
                ai['todo'][1].update(when=when, what=what)
                self.answers = [ai, FINE]
                kp.take_in(data, kp.ask_again(data, self.ask))
                self.redraw(data, docs)
                self.assertEqual([v[1] for k, v in docs.actions().items() if k == what], ['周美玲'], (new, silent))
                self.assertEqual(data['ask'], [])

    def test_another_action_written_over_a_row(self):
        """In one save, for the same person and the same day. What a colleague did to the old one is not meant for it."""
        for was, line, now, who in ((PHOTOS, '更新 20 件商品的照片', '| 6 | 會員問卷 | 王小明 | 寄問卷給 200 位會員。 |\n', '王小明'),
                                    ('| 2 | 寄報價單 | 陳小華 | 10/14 前寄報價單給客戶。 |\n', '寄報價單給客戶',
                                     '| 2 | 訂會議室 | 陳小華 | 10/14 前訂好會議室。 |\n', '陳小華')):
            for column, left in ((1, ' 周美玲 '), (2, '')):
                data, docs = self.drawn()
                docs.leaves('todo', next(n for n, r in enumerate(docs.tables()[3]) if line in r[2]), column, [left])
                self.hears(data, docs)
                self.redraw(data, docs)
                self.assertTrue(kp.follow(data, MD.replace(was, now)))
                kp.settle(data)
                self.redraw(data, docs)
                self.assertEqual(docs.actions()[now.split(' | ')[1]][1], who, (now, left))

    def test_an_action_whose_time_may_be_something_elses(self):
        """No date stands beside it, and it is not counted away behind another: a colleague sees it and can put one in."""
        # in the words of their rows: 王小明's two name times that may be something else's, and 林大同's three name none
        md = MD.replace('更新 20 件商品的照片', '更新 9 月新上架商品的照片').replace('| 王小明、林大同 |', '| 林大同 |') \
            .replace('\n## 六', '| 7 | 客服排班 | 林大同 | 排出客服的班表。 |\n\n## 六')
        data, docs = self.drawn(self.changed(todo=[]), md=md)
        rows = [(r[0] and r[0][0], [x.split('\u3000')[0] for x in r[2]]) for r in docs.tables()[3][1:]]
        self.assertEqual(rows, [('10/14', ['寄報價單']), ('10/21', ['活動頁面初稿']), ('', ['更換結帳按鈕', '更新商品照片']), ('日期未定', ['夜間客服評估'])])
        before = docs.actions()
        docs.leaves('todo', 3, 0, ['10/14'])
        self.hears(data, docs)
        self.redraw(data, docs)
        self.assertEqual(docs.actions(), {**before, **dict.fromkeys(('更換結帳按鈕', '更新商品照片'), ('10/14', '王小明'))})

    def test_words_typed_over_what_stands_there_while_the_ai_is_silent(self):
        data, docs = self.drawn()
        now = '退貨申請改由客服統一處理，門市也可以代收'
        self.assertTrue(kp.follow(data, MD.replace('退貨申請改由客服統一處理', now)))
        kp.take_in(data, None)
        self.redraw(data, docs)
        docs.typed(now, '退貨由客服處理，門市可以代收，7 天內寄回')             # in the block, which is on top
        self.hears(data, docs)
        ai = self.changed()
        ai['decisions'][2]['text'] = '退貨改由客服處理，門市可代收'
        self.answers = [ai, FINE]
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[2][0][0][-1], '退貨由客服處理，門市可以代收，7 天內寄回')
        kp.follow(data, data['minutes'].replace(now, '退貨申請維持由門市處理'))     # and then the minutes say something else
        kp.take_in(data, None)
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[2][0][0][-1], '退貨申請維持由門市處理')

    def test_a_colleague_types_on_in_words_of_their_own(self):
        """They typed over the row's title while the AI was silent; the action has words of the AI's by now."""
        data, docs = self.drawn()
        self.assertTrue(kp.follow(data, MD.replace('更新 20 件商品的照片。', '更新 25 件商品的照片，並重拍封面。')))
        kp.take_in(data, None)
        self.redraw(data, docs)
        docs.typed('更新商品照片', '更新商品照片（急件）')
        self.hears(data, docs)
        ai = self.changed()
        ai['todo'][5]['what'] = '更新 25 件商品照片並重拍封面'
        self.answers = [ai, FINE]
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.redraw(data, docs)
        docs.typed('（急件）', '（急件，先拍封面）')
        self.hears(data, docs)
        self.redraw(data, docs)
        self.assertIn('更新商品照片（急件，先拍封面）', str(docs.tables()[3]))

    def test_a_colleague_adds_to_a_line_and_adds_to_it_again(self):
        data, docs = self.drawn()
        docs.typed('寄報價單給客戶', '寄報價單給客戶（急件）')
        self.hears(data, docs)
        self.redraw(data, docs)
        docs.typed('（急件）', '（急件）（先寄電子檔）')
        self.hears(data, docs)
        self.redraw(data, docs)
        self.assertIn('寄報價單給客戶（急件）（先寄電子檔）', str(docs.tables()[3]))

    def test_words_added_to_a_line_the_minutes_changed_after_a_colleague_had(self):
        data, docs = self.drawn()
        docs.typed('退貨申請改由客服統一處理', '退貨一律找客服')
        self.hears(data, docs)
        now = '退貨申請改由客服統一處理，門市也可以代收'
        self.assertTrue(kp.follow(data, MD.replace('退貨申請改由客服統一處理', now)))
        kp.take_in(data, None)                       # the AI is silent: the line of the minutes stands there
        self.redraw(data, docs)
        docs.typed(now, now + '（週五起）')
        self.hears(data, docs)
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[2][0][0][-1], now + '（週五起）')

    def test_an_action_taken_out_stays_out_when_the_day_of_the_meeting_is_put_right(self):
        md = MD.replace('10/14 前寄報價單給客戶', '下週三前寄報價單給客戶')
        for left in ('', '報價單改成電話說明'):
            data, docs = self.drawn(md=md)
            docs.typed('寄報價單給客戶', left)
            self.hears(data, docs)
            self.redraw(data, docs)
            self.assertTrue(kp.follow(data, md.replace('2026/10/07（三）', '2026/10/14（三）')))
            kp.take_in(data, None)                   # the AI does not answer: 下週三 may be 10/21 now
            self.redraw(data, docs)
            self.assertEqual((docs.actions()[left], '寄報價單' in docs.actions()), (('下週三', '陳小華'), False))

    def test_words_typed_where_an_action_was_taken_out(self):
        """They empty its place first, and the app looks at the Doc before the new words are there."""
        own = '更新 20 件商品的照片'
        for words in ('盤點倉庫的包材', own):                             # something else, and the same again
            data, docs = self.drawn()
            row = next(n for n, r in enumerate(docs.tables()[3]) if r[2] == [own])
            for left in ('', words):
                docs.leaves('todo', row, 2, [left])
                self.hears(data, docs)
                self.redraw(data, docs)
                self.assertEqual(docs.tables()[3][row][1:], [[f'{view.NB}王小明{view.NB}'], [left]])
            self.assertEqual([bool(i.get('gone')) for i in data['todo'] if i['what'] == own], [words != own])
            docs.leaves('todo', row - 1, 2, [docs.tables()[3][row - 1][2][0], own])      # and in the row above
            docs.leaves('todo', row, 2, [words if words != own else ''])
            self.hears(data, docs)
            self.redraw(data, docs)
            self.assertEqual(docs.actions()[own], ('日期未定', '王小明、林大同'))

    def test_words_typed_before_the_ai_fell_silent(self):
        data, docs = self.drawn()
        docs.typed('退貨申請改由客服統一處理', '退貨一律找客服')
        self.hears(data, docs)
        now = MD.replace('退貨申請改由客服統一處理。', '退貨申請改由客服統一處理，門市也可以代收。')
        self.assertTrue(kp.follow(data, now))
        kp.take_in(data, None)
        self.redraw(data, docs)
        self.assertTrue(kp.follow(data, now.replace('確認線上商店改版的進度', '確認線上商店改版的進度和預算')))
        self.redraw(data, docs)
        self.answers = [AI, FINE]                    # its answer: the item says it already
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[2][0][0][-1], '退貨一律找客服')

    def test_what_is_done_to_an_agreement_that_stands_in_for_the_headline(self):
        one, two, three = [i['text'] for i in AI['decisions']]
        for typed, under, agreed in (([one, '業績獎金下週公布'], ['業績獎金下週公布'], [one, two, three]), (['官網改成會員登入'], [], ['官網改成會員登入', two, three]),
                                     (['官網改成會員登入', '業績獎金下週公布'], ['業績獎金下週公布'], ['官網改成會員登入', two, three]), ([''], [], [two, three])):
            for next_one in (False, True):
                data, docs = self.drawn()
                self.assertTrue(kp.follow(data, MD.replace('達成率 124%，目標', '達成率還在核對，目標')))
                kp.take_in(data, None)
                self.redraw(data, docs)
                head = lambda: docs.tables()[0][1][0]                                              # noqa: E731
                self.assertEqual(head(), [one])
                docs.leaves('head', 1, 0, typed)
                self.hears(data, docs)
                self.redraw(data, docs)
                self.assertEqual(head(), typed)
                self.assertTrue(kp.follow(data, data['minutes'].replace('並決定下個月的活動檔期', '並決定年底的活動檔期')))
                self.redraw(data, docs)              # nothing in the block says that: what they left stays as it is
                self.assertEqual(head(), typed)
                if next_one:                         # that agreement is edited too: the next one stands in for both
                    self.assertTrue(kp.follow(data, data['minutes'].replace('訪客不能直接結帳', '訪客也可以結帳')))
                    self.redraw(data, docs)
                    self.assertEqual(head(), [two, *under], typed)
                self.answers = [self.changed(headline={'text': '9 月累積訂單 2,480 筆', 'from': [10]}, numbers=[]), FINE]
                kp.take_in(data, kp.ask_again(data, self.ask))
                self.redraw(data, docs)
                self.assertEqual(head(), ['9 月累積訂單 2,480 筆', *under], typed)
                if not next_one:                     # else the minutes changed that very agreement: they win
                    self.assertEqual(next(t for t in docs.tables() if t[0][0][0] == '初步共識')[0][0][1:], agreed, typed)
                self.assertFalse(kp.behind(data, data['minutes'], docs.get()))

    def test_a_line_typed_under_an_action_that_stands_in_for_the_headline(self):
        md = re.sub('(?s)## 四、.*?(?=## 五)', '', MD)                     # a meeting without agreements
        data, docs = self.drawn({**self.at(md), 'decisions': []}, md=md)
        self.assertTrue(kp.follow(data, md.replace('達成率 124%，目標', '達成率還在核對，目標')))
        kp.take_in(data, None)
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[0][1][0], ['更換購物車頁面的結帳按鈕'])
        docs.leaves('head', 1, 0, ['更換購物車頁面的結帳按鈕', '業績獎金下週公布'])
        self.hears(data, docs)
        self.answers = [{**self.at(md), 'decisions': [], 'headline': {'text': '9 月累積訂單 2,480 筆', 'from': [10]}, 'numbers': []}, FINE]
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[0][1][0], ['9 月累積訂單 2,480 筆', '業績獎金下週公布'])

    def test_an_action_deleted_in_the_block_while_the_ai_is_silent_stays_away(self):
        for before, by in (('', ''), ('10/14 前', '10/14')):             # alone in its row, and beside another action
            md = MD.replace('更新 20 件商品的照片。', f'{before}更新 20 件商品的照片。')
            for thinking in (False, True):                               # before the AI is asked again, or while it thinks
                ai = self.changed()
                photos = ai['todo'].pop()
                photos['when'] = by
                ai['todo'].insert(1, photos)
                data, docs = self.drawn(ai, md=md)
                self.assertTrue(kp.follow(data, md.replace('更新 20 件商品的照片。', '更新 25 件商品的照片，並重拍封面。')))
                kp.take_in(data, None)
                self.redraw(data, docs)
                photos['what'] = '更新 25 件商品照片並重拍封面'
                self.answers = [ai, FINE]
                change = kp.ask_again(data, self.ask) if thinking else None
                row, said = next((n, r[2]) for n, r in enumerate(docs.tables()[3]) if any('更新商品照片' in x for x in r[2]))
                self.assertEqual(len(said), 2 if by else 1)
                docs.leaves('todo', row, 2, [x for x in said if '更新商品照片' not in x])
                self.hears(data, docs)
                kp.take_in(data, change or kp.ask_again(data, self.ask))
                self.redraw(data, docs)
                self.assertNotIn('商品照片', str(docs.tables()[3]), (by, thinking))
                self.assertTrue(kp.follow(data, data['minutes'].replace('把退貨流程寫成一頁說明', '把退貨流程寫成兩頁說明，附上流程圖')))
                self.answers = [ai, FINE]
                kp.take_in(data, kp.ask_again(data, self.ask))
                self.redraw(data, docs)                                  # nor does it come back with the next edit
                self.assertNotIn('商品照片', str(docs.tables()[3]), (by, thinking))

    def test_a_line_that_only_reads_like_an_item_stays(self):
        north, south = '北區門市的退貨由客服處理', '南區門市的退貨由客服處理'
        ai = self.changed()
        ai['decisions'][2]['text'] = north
        data, docs = self.drawn(ai, md=MD.replace('退貨申請改由客服統一處理', north))
        docs.typed(north, f'{north}\n{south}')
        self.hears(data, docs)
        agreed = lambda: [(i['text'], bool(i.get('typed'))) for i in data['decisions']][2:]      # noqa: E731
        kp.follow(data, data['minutes'].replace(north + '。', '北區門市的退貨先由客服處理，12 月再檢討。'))
        ai['decisions'][2]['text'] = '北區門市的退貨先由客服處理'
        self.answers = [ai, FINE]
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.redraw(data, docs)
        self.assertEqual(agreed(), [('北區門市的退貨先由客服處理', False), (south, True)])
        kp.follow(data, data['minutes'].replace('再檢討。\n', f'再檢討。\n4. {south}。\n'))       # now the minutes say it too
        ai = self.at(data['minutes'])
        ai['decisions'][2:] = [{'text': '北區門市的退貨先由客服處理', 'from': [16]}, {'text': south, 'from': [17]}]
        self.answers = [ai, FINE]
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.assertEqual(agreed(), [('北區門市的退貨先由客服處理', False), (south, False)])

    def test_a_figure_typed_beside_a_bar_moves_the_bar(self):
        data, docs = self.drawn()
        docs.typed('380 筆', '1,860 筆')
        self.hears(data, docs)
        self.assertTrue(kp.pending(data))
        self.redraw(data, docs)
        bars = [row[2][0].count('\xa0') for row in docs.tables()[1][1:]]
        self.assertEqual(bars[2], max(bars))
        self.assertEqual(docs.tables()[1][3][2][0].strip(), '1,860 筆')
        docs.typed('1,860 筆', '約 1,900')                                 # words, not a figure: printed as typed
        self.hears(data, docs)
        self.assertTrue(kp.pending(data))                                # the bar is as long as its own figure again
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[1][3][2][0].strip(), '約 1,900')
        docs.typed('門市', '門市\n（含快閃店）')
        self.hears(data, docs)
        kp.follow(data, MD.replace('門市 380 筆', '分店 380 筆'))          # it is that bar still
        self.redraw(data, docs)
        self.assertEqual((docs.tables()[1][3][1], docs.tables()[1][3][2][0].strip()), (['分店', '（含快閃店）'], '約 1,900'))

    def test_a_table_whose_rows_a_colleague_changed_is_theirs(self):
        data, docs = self.drawn()
        todo = view.seen(docs.get())['todo']
        row = [('R',)] + [t for text in ('10/30', '周美玲', '訂場地') for t in [('C', 1, 1, 10.3, 3.05)] + [('c', ch) for ch in text]
                          + [('N', 'NORMAL_TEXT', None)]]
        docs.flat[todo.end - 1:todo.end - 1] = row
        docs.n += 1
        self.hears(data, docs)
        kp.follow(data, MD.replace('| 寄報價單 | 陳小華 |', '| 寄報價單 | 林大同 |').replace('App 860', 'App 960'))
        theirs = docs.tables()[3]
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[3], theirs)                       # never touched again
        self.assertIn('960 筆', str(docs.tables()[1]))                    # the others go on following
        again = Docs(data['minutes'], kp.tables(data))                   # and a new upload has it as they left it
        self.assertTrue(kp.remember(data, again.get()))
        self.assertIn('訂場地', str(again.tables()[3]))

    def test_a_table_a_colleague_deleted_stays_away_and_so_does_the_block(self):
        data, docs = self.drawn()
        docs.drop_table(1)
        self.hears(data, docs)
        kp.follow(data, MD.replace('App 860', 'App 960').replace('| 寄報價單 | 陳小華 |', '| 寄報價單 | 林大同 |'))
        self.redraw(data, docs)
        self.assertEqual(len(docs.tables()), 3)
        self.assertIn('林大同', str(docs.tables()[2][2]))
        while docs.tables():
            docs.drop_table(0)
        kp.heard(data, docs.get())
        self.assertTrue(data['gone'])
        kp.follow(data, MD)
        self.assertEqual((kp.pending(data), kp.touched(data, docs.get())), (False, False))

    ELSEWHERE = ('確認線上商店改版的進度', '確認線上商店改版的進度與預算')       # an edit nothing in the block goes by

    def test_lines_a_colleague_moved_stay_where_they_put_them(self):
        data, docs = self.drawn()
        docs.leaves('points', 0, 0, ['初步共識', '退貨申請改由客服統一處理', '官網改用會員系統登入'])
        docs.leaves('points', 0, 1, ['待決事項', f'是否加開夜間客服  {view.NB}林大同{view.NB}', '雙十一活動提前到 11/8 開跑'])
        self.hears(data, docs)
        now = docs.tables()
        kp.follow(data, MD.replace(*self.ELSEWHERE))
        self.redraw(data, docs)
        self.assertEqual(docs.tables(), now)
        kp.follow(data, data['minutes'].replace('提前到 11/8 開跑', '提前到 11/6 開跑'))      # it is the same item still
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[2][0][1][-1], '雙十一活動提前到 11/6 開跑')

    def test_a_line_added_under_an_item_stays_when_that_one_changes_or_goes(self):
        data, docs = self.drawn()
        docs.typed('退貨申請改由客服統一處理', '退貨申請改由客服統一處理\n退貨期限改成 14 天，請轉告門市')
        docs.leaves('points', 0, 1, [*docs.tables()[2][0][1], '退貨運費由誰負擔'])
        self.hears(data, docs)
        kp.follow(data, MD.replace('退貨申請改由客服統一處理', '退貨申請改由門市統一處理'))
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[2][0][0][-2:], ['退貨申請改由門市統一處理', '退貨期限改成 14 天，請轉告門市'])
        data['open'] = [i for i in data['open'] if i.get('typed')]       # the question is settled, theirs is not
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[2][0][1], ['待決事項', '退貨運費由誰負擔'])

    def test_a_colleague_and_the_minutes_change_one_line(self):
        for typed, both in (('雙十一購物節提前到 11/8 開跑', '雙十一購物節提前到 11/6 開跑'),
                            ('雙十一活動提前到 11/8 開始預購', '雙十一活動提前到 11/6 開始預購'),
                            ('雙十一活動提前到 11/7 開跑', '雙十一活動提前到 11/7 開跑')):      # the very same place: what was typed
            data, docs = self.drawn()
            kp.follow(data, MD.replace('提前到 11/8 開跑', '提前到 11/6 開跑'))              # and not in the Doc yet
            docs.typed('雙十一活動提前到 11/8 開跑', typed)
            self.hears(data, docs)
            self.redraw(data, docs)
            self.assertEqual(docs.tables()[2][0][0][2], both)

    def test_a_question_and_who_decides_it_are_two_things(self):
        name = lambda who: f'  {view.NB}{who}{view.NB}'                   # noqa: E731
        for typed, what in (('是否加開夜間與週末客服' + name('林大同'), ['text']), ('是否加開夜間客服' + name('周美玲'), ['who']),
                            ('是否加開夜間與週末客服' + name('周美玲'), ['text', 'who']), ('是否加開夜間客服', ['who'])):
            data, docs = self.drawn()
            docs.leaves('points', 0, 1, ['待決事項', typed])
            self.hears(data, docs)
            self.assertEqual(sorted(data['open'][0]['hand']), what, typed)
            self.redraw(data, docs)
            self.assertEqual(docs.tables()[2][0][1], ['待決事項', typed])

    def test_a_line_put_in_a_row_takes_its_date_and_its_people_as_they_read(self):
        data, docs = self.drawn()
        docs.typed('陳小華', '周美玲')
        self.hears(data, docs)
        docs.typed('寄報價單給客戶', '寄報價單給客戶\n電話確認客戶收到')
        self.hears(data, docs)
        kp.follow(data, MD.replace('| 寄報價單 | 陳小華 | 10/14 前', '| 寄報價單 | 陳小華 | 10/12 前'))
        self.redraw(data, docs)
        self.assertEqual((docs.actions()['寄報價單給客戶'], docs.actions()['電話確認客戶收到']), (('10/12', '周美玲'), ('10/14', '周美玲')))

    def test_a_line_typed_on_top_of_an_action_stays_there(self):
        for what, when, who in (('完成雙十一活動頁面初稿', '10/21', '陳小華'), ('更新 20 件商品的照片', '日期未定', '王小明')):
            data, docs = self.drawn()
            docs.typed(what, f'先跟設計師確認版型\n{what}')
            self.hears(data, docs)
            now = docs.tables()[3]
            kp.follow(data, MD.replace(*self.ELSEWHERE))
            self.redraw(data, docs)
            self.assertEqual(docs.tables()[3], now)
            order = [i['what'] for i in data['todo']]
            self.assertEqual(order.index('先跟設計師確認版型') + 1, order.index(what))
            self.assertEqual(docs.actions()['先跟設計師確認版型'], (when, who))

    def test_a_question_put_under_the_agreements_with_who_decides_it(self):
        data, docs = self.drawn(json.loads(json.dumps(AI, ensure_ascii=False).replace('"who": "林大同"', '"who": "周總經理"')),
                                MD.replace('由林大同決定', '由周總經理決定'))
        name = f'  {view.NB}周總經理{view.NB}'
        docs.leaves('points', 0, 0, [*docs.tables()[2][0][0], '是否加開夜間客服' + name])
        docs.leaves('points', 0, 1, ['待決事項'])
        self.hears(data, docs)
        agreed = docs.tables()[2][0][0]
        kp.follow(data, data['minutes'].replace(*self.ELSEWHERE))
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[2], [[agreed]])                    # with no question left, its column goes

    def test_a_line_typed_under_the_headline_stays_when_it_changes(self):
        data, docs = self.drawn()
        docs.typed('9 月訂單達成率 124%', '9 月訂單達成率 124%\n業績獎金下週公布')
        self.hears(data, docs)
        kp.follow(data, MD.replace('達成率 124%', '達成率 126%'))
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[0][1][0], ['9 月訂單達成率 126%', '業績獎金下週公布'])

    def test_an_undo_in_the_minutes_does_not_undo_what_was_typed_in_the_block(self):
        data, docs = self.drawn()
        kp.follow(data, MD.replace('11/8 開跑', '11/6 開跑'))
        self.redraw(data, docs)
        docs.typed('官網改用會員系統登入', '官網改用會員系統登入（含 App）')
        docs.typed('退貨申請改由客服統一處理', '退貨申請改由門市統一處理')
        self.hears(data, docs)
        docs.typed('退貨申請改由門市統一處理', '退貨申請改由客服統一處理')              # and typed back again
        self.hears(data, docs)
        self.assertEqual([bool(i.get('hand')) for i in data['decisions']], [True, False, False])
        kp.follow(data, MD)
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[2][0][0][1:], ['官網改用會員系統登入（含 App）', '雙十一活動提前到 11/8 開跑', '退貨申請改由客服統一處理'])

    def test_what_is_typed_for_one_action_goes_no_further(self):
        data, docs = self.drawn()
        docs.typed('陳小華', '周美玲')                                      # 寄報價單給客戶
        docs.typed('日期未定', '10/30')                                    # the three without a date
        self.hears(data, docs)
        md = MD.replace('10/21 前完成', '10/14 前完成').replace(PHOTOS, PHOTOS + '| 7 | 盤點庫存 | 王小明 | 盤點門市庫存。 |\n')
        kp.follow(data, md)
        ai = self.at(md)
        ai['todo'].append({'row': 25, 'when': '', 'who': ['王小明'], 'what': '盤點門市庫存', 'from': [25]})
        self.answers = [ai, FINE]
        kp.take_in(data, kp.ask_again(data, self.ask))
        self.redraw(data, docs)
        self.assertEqual(docs.actions(), {
            '更換購物車頁面的結帳按鈕': ('10/14', '王小明'), '寄報價單給客戶': ('10/14', '周美玲'), '完成雙十一活動頁面初稿': ('10/14', '陳小華'),
            '評估是否加開夜間客服': ('10/30', '林大同'), '把退貨流程寫成一頁說明': ('10/30', '王小明、林大同'),
            '更新 20 件商品的照片': ('10/30', '王小明'), '盤點門市庫存': ('日期未定', '王小明')})

    def two_without_a_date(self) -> tuple:
        """王小明 has two: the block shows the first and a count."""
        ai = self.changed()
        ai['todo'].append({'row': 25, 'when': '', 'who': ['王小明'], 'what': '盤點門市庫存', 'from': [25]})
        data, docs = self.drawn(ai, MD.replace(PHOTOS, PHOTOS + '| 7 | 盤點庫存 | 王小明 | 盤點門市庫存。 |\n'))
        self.assertIn('＋1 件', str(docs.tables()[3]))
        return data, docs

    def test_a_person_put_on_one_of_the_actions_behind_a_count(self):
        data, docs = self.two_without_a_date()
        docs.leaves('todo', 4, 1, ['周美玲'])
        self.hears(data, docs)
        self.redraw(data, docs)                                          # the one behind the count shows again
        self.assertEqual((docs.actions()['更新 20 件商品的照片'], docs.actions()['盤點門市庫存']), (('日期未定', '周美玲'), ('日期未定', '王小明')))

    def test_words_typed_over_an_action_are_never_counted_away(self):
        """Another one of that person comes first now: it stands beside theirs, and beside nothing where they took one out."""
        first = ('| 1 | 更換', '| 1 | 統計贈品 | 王小明 | 統計贈品的數量。 |\n| 2 | 更換')
        data, docs = self.two_without_a_date()
        docs.typed('更新 20 件商品的照片', '商品照片改由攝影師拍')
        emptied, there = self.drawn()
        there.leaves('todo', next(n for n, r in enumerate(there.tables()[3]) if r[2] == ['更新 20 件商品的照片']), 2, [''])
        dated, third = self.drawn()                  # the same where it moves in beside one that is due that day
        third.typed('寄報價單給客戶', '')
        self.hears(dated, third)
        self.redraw(dated, third)
        kp.follow(dated, MD.replace('10/14 前寄報價單給客戶', '10/21 前寄報價單給客戶'))
        self.redraw(dated, third)
        self.assertEqual([r[2] for r in third.tables()[3] if '陳小華' in str(r)], [['完成雙十一活動頁面初稿']])
        for data, docs, now in ((data, docs, ['統計贈品\u3000＋1 件', '商品照片改由攝影師拍']), (emptied, there, ['統計贈品'])):
            self.hears(data, docs)
            self.redraw(data, docs)
            self.assertTrue(kp.follow(data, md := data['minutes'].replace(*first)))
            ai = self.at(md)
            ai['todo'] += [{'row': n, 'when': '', 'who': ['王小明'], 'what': x.title, 'from': [n]} for n, x in enumerate(kp.lines_of(md), 1)
                           if x.title in ('統計贈品', '盤點庫存')]
            ai['todo'].sort(key=lambda i: i['row'])
            self.answers = [ai, FINE]
            kp.take_in(data, kp.ask_again(data, self.ask))
            self.redraw(data, docs)
            self.assertEqual([r[2] for r in docs.tables()[3] if '統計贈品' in str(r)], [now])

    def test_the_count_behind_a_line_a_colleague_changes(self):
        """更新 20 件商品的照片　＋1 件: they take its words out and type a line under it, or type quite other words over them.
        The count stays, as the one behind it shows nowhere else."""
        own, line, count = '更新 20 件商品的照片', '跟攝影師約時間', '\u3000＋1 件'
        for steps in ([[count, line]], [[count], [count, line]], [[own + count, line], [count, line]], [[line + count]], [[line, count]]):
            data, docs = self.two_without_a_date()
            row = next(n for n, r in enumerate(docs.tables()[3]) if r[2] == [own + count])
            for left in steps:
                docs.leaves('todo', row, 2, left)
                self.hears(data, docs)
                self.redraw(data, docs)
            self.assertEqual(docs.tables()[3][row][1:], [[f'{view.NB}王小明{view.NB}'], [line + count]], steps)
            self.assertNotIn('盤點門市庫存', str(docs.tables()[3]))

    def test_a_day_or_a_person_typed_where_an_action_was_taken_out(self):
        """The row is of that action too, though its words stand there no more: it leaves no row of its own behind."""
        for column, words in ((0, '10/23'), (1, '周美玲')):
            data, docs = self.drawn()
            docs.typed('寄報價單給客戶', '')
            self.hears(data, docs)
            self.redraw(data, docs)
            kp.follow(data, MD.replace('10/14 前寄報價單給客戶', '10/21 前寄報價單給客戶'))       # beside another one of that day and person
            self.redraw(data, docs)
            row = next(n for n, r in enumerate(docs.tables()[3]) if r[2] == ['完成雙十一活動頁面初稿'])
            docs.leaves('todo', row, column, [words])
            self.hears(data, docs)
            self.redraw(data, docs)
            self.assertEqual(len(docs.tables()[3]), 6)
            self.assertEqual(docs.actions()['完成雙十一活動頁面初稿'], ('10/23', '陳小華') if column == 0 else ('10/21', '周美玲'))
            self.assertNotIn('', docs.actions())

    def test_dates_typed_for_actions_one_after_another(self):
        data, docs = self.two_without_a_date()
        for row in (4, 7):                                               # the first of them, then the one that shows after it
            docs.leaves('todo', row, 0, ['10/30'])
            self.hears(data, docs)
            self.redraw(data, docs)
        self.assertEqual((docs.actions()['更新 20 件商品的照片'], docs.actions()['盤點門市庫存']), (('10/30', '王小明'), ('10/30', '王小明')))
        self.assertNotIn('＋1 件', str(docs.tables()[3]))

    def test_one_of_two_things_that_read_the_same(self):
        steps = [{'label': n, 'note': '1 個工作天'} for n in ('客服審核', '主管簽核', '出貨')]
        md = MD.replace('（二）改版時程\n', '（二）改版時程\n\n客服審核、主管簽核、出貨各 1 個工作天，出錯 0 筆，客訴 0 筆。\n')
        ai = {**self.at(md), 'figure': {'type': 'flow', 'title': '訂單處理流程', 'steps': steps, 'from': [12]},
              'numbers': [{'value': '0', 'unit': '筆', 'label': n, 'from': [12]} for n in ('出錯', '客訴')]}
        data, docs = self.drawn(ai, md)
        docs.typed('1 個工作天', '3 個工作天', 1)
        docs.typed('0 筆', '2 筆', 1)
        self.hears(data, docs)
        kp.follow(data, md.replace(*self.ELSEWHERE))
        self.redraw(data, docs)
        self.assertEqual([c[1] for c in docs.tables()[2][1] if len(c) > 1], ['1 個工作天', '3 個工作天', '1 個工作天'])
        self.assertEqual([c[0] for c in docs.tables()[1][0]], ['0 筆', '2 筆'])

    def test_which_table_an_open_comment_is_on(self):
        md, ai = MD.replace('10/14 前寄報價單給客戶', '10/14 前寄 Q&A 給客戶'), self.changed()
        ai['todo'][1]['what'] = '寄 Q&A 給客戶'
        for quote, waiting in (('完成雙十一活動頁面初稿', ['todo']), ('寄 Q&amp;A 給客戶', ['todo']),       # Drive gives it as HTML
                               ('陳小華', []), ('10/14 前先換購物車頁面的結帳按鈕，其他頁面 11 月再換。', []), ('確認線上商店', [])):
            data, docs = self.drawn(ai, md)
            kp.follow(data, md.replace(PHOTOS, ''))
            self.assertEqual(kp.requests(data, docs.get(), [quote])[1], waiting, quote)

    def test_a_comment_on_one_line_keeps_its_place_when_another_goes(self):
        data, docs = self.drawn()
        docs.comments = ['雙十一活動提前到 11/8 開跑']
        kp.follow(data, MD.replace('3. 退貨申請改由客服統一處理。\n', ''))
        requests, waiting = self.redraw(data, docs)
        self.assertEqual((waiting, [next(iter(r)) for r in requests if 'deleteContentRange' in r or 'insertText' in r]),
                         ([], ['deleteContentRange']))                   # that line's words and nothing else

    def test_a_person_chip_and_a_line_break_in_the_block(self):
        data, docs = self.drawn()
        who = view.seen(docs.get())['todo'].cells[2][1][0]
        docs.flat[who[0]:who[1] - 1] = [('o', {'person': {'personProperties': {'name': '周美玲', 'email': 'may@example.com'}}})]
        docs.typed('寄報價單給客戶', '寄報價單給客戶\x0b（含型錄）')
        self.hears(data, docs)
        kp.follow(data, MD.replace(PHOTOS, ''))
        self.redraw(data, docs)
        self.assertEqual(docs.actions()['寄報價單給客戶 （含型錄）'], ('10/14', '周美玲'))
        self.assertNotIn('\ufffc', view.to_html(kp.tables(data)))

    def test_a_note_between_two_tables_belongs_to_the_minutes(self):
        data, docs = self.drawn()
        for name in ('chart', 'points', 'todo'):
            docs.put(view.seen(docs.get())[name].above[0], [('c', ch) for ch in '主管說這週要看到進度'])
        self.assertEqual(ds.doc_to_md(docs.get()).count('主管說這週要看到進度'), 3)
        kp.heard(data, docs.get())
        kp.follow(data, MD.replace(PHOTOS, ''))                           # the table under the last is drawn again
        data['figure'] = None                                            # and the one between the first two goes
        self.redraw(data, docs)                                          # with the minutes as they were

    def test_a_picture_between_two_tables_stays_when_the_table_goes(self):
        for name in ('chart', 'points', 'todo'):
            data, docs = self.drawn()
            docs.put(view.seen(docs.get())[name].above[0], [('o', {'inlineObjectElement': {'inlineObjectId': 'kix.1', 'textStyle': {}}})])
            kp.heard(data, docs.get())
            gone = {'chart': {'figure': None, 'numbers': []}, 'points': {'decisions': [], 'open': []}, 'todo': {'todo': []}}[name]
            data.update(gone)
            requests, waiting = kp.requests(data, docs.get(), [])
            docs.update('', requests, docs.get()['revisionId'])
            self.assertEqual(([t[0] for t in docs.flat].count('o'), name in view.seen(docs.get()), waiting), (1, False, []), name)

    def test_a_chart_a_colleague_keeps_when_the_minutes_have_none(self):
        data, docs = self.drawn()
        docs.put(view.seen(docs.get())['chart'].end - 1, docs.row('', '外送平台', '300 筆'))
        self.hears(data, docs)
        data['figure'] = None
        kept = docs.tables()[1]
        self.redraw(data, docs)
        self.assertEqual(docs.tables()[1], kept)
        self.assertEqual([t.name for t in kp.tables(data)], ['head', 'chart', 'points', 'todo'])     # the figures are in it
        self.assertIn('外送平台', str(kp.tables(data)[1].said))              # and in a new copy of the document

    def test_a_table_is_the_blocks_with_half_of_its_cells(self):
        row = lambda *pads: {'tableCells': [{'tableCellStyle': {'paddingLeft': {'magnitude': 5 + left / 20},                  # noqa: E731
                                                               'paddingRight': {'magnitude': 5 + right / 20}}} for left, right in pads]}
        ours = view.MARKS['points']
        for rows, name in (([row(ours, (0, 0))], ['points']), ([row(ours, ours), row((0, 0), (0, 0)), row((0, 0), ours)], ['points']),
                           ([row(ours, (0, 0), (0, 0))], []), ([row()], [])):
            self.assertEqual(list(view.ours({'body': {'content': [{'table': {'tableRows': rows}}]}})), name)

    def test_a_copy_of_a_table_of_the_block_is_the_minutes(self):
        data, docs = self.drawn()
        points = view.seen(docs.get())['points']
        docs.put(len(docs.flat) - 1, [('N', 'NORMAL_TEXT', None)] + copy.deepcopy(docs.flat[points.start:points.end]))
        self.assertEqual(docs.tables(), [t.said for t in kp.tables(data)])
        self.assertIn('| 初步共識 官網改用會員系統登入 ', ds.doc_to_md(docs.get()).split('下次會議')[-1])

    def test_a_name_keeps_its_colour_when_the_people_around_it_change(self):
        data, docs = self.drawn()
        kp.write(self.md_path, data)
        colours = lambda d: {r.text.strip('\xa0'): r.back for t in kp.tables(d) for row in t.rows for c in row if c    # noqa: E731
                             for p in c.pars for r in p.runs if r.back and r.text.strip('\xa0')}
        before = colours(data)
        kp.follow(data, MD.replace('| 更換結帳按鈕 | 王小明 |', '| 更換結帳按鈕 | 周美玲 |'))
        after = colours(data)
        self.assertEqual({n: after[n] for n in before}, before)
        self.assertNotIn(after['周美玲'], before.values())


class InTheApp(Points):
    """minutes_app.py keeps the block in line with the minutes, in the background, without getting in anyone's way."""

    def setUp(self):
        super().setUp()
        self.data = self.picked()
        self.docs = Docs(MD, kp.tables(self.data))
        kp.remember(self.data, self.docs.get())
        kp.write(self.md_path, self.data)
        self.job_dir = self.root / '20261007-140000'
        self.job_dir.mkdir()
        for name, data in (('job.json', {'started': '2026-10-07T14:00:00+08:00'}), ('status.json', {'step': 'done'}),
                           ('同步.json', {'revision': 'r1', 'synced_at': '2026-10-07T16:00:00+08:00'}),
                           ('result.json', {'status': 'ok', 'title': '線上商店改版 週會', 'minutes_md': str(self.md_path),
                                            'doc_url': 'https://docs.google.com/document/d/' + 'D' * 30 + '/edit'})):
            (self.job_dir / name).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        for name in ('同步基準.md', '學習基準.md'):
            (self.job_dir / name).write_text(MD, encoding='utf-8')
        self.asked.clear()
        self.offline, self.outs, self.started, self.naps = '', [], [], []
        ds.AUTH['Authorization'] = 'Bearer test'
        self.while_resting, self.while_asking = [], []           # what happens during the next pauses and AI runs
        now = '2099-01-01T00:00:00.000Z'

        def online(*a):
            if self.offline:
                raise SystemExit(self.offline)

        def rest(seconds):
            self.naps.append(seconds)
            if self.while_resting:
                self.while_resting.pop(0)()

        def ask(prompt, files):
            turn = minutes_app.try_turn(self.job())
            self.assertIsNotNone(turn, 'the window waits while the AI is asked')
            turn.close()
            if self.while_asking:
                self.while_asking.pop(0)()
            return self.ask(prompt, files)

        def start(args, **kw):
            self.started.append(args[2:])
            return types.SimpleNamespace(poll=lambda: 0)
        docs = self.docs
        plain = lambda doc_id: {**docs.get(), 'body': Docs.get(docs)['body']} if not docs.suggested else self.accepted()   # noqa: E731
        self.patches = [
            mock.patch.multiple(ds, authorize=online, get_doc=plain, get_doc_inline=docs.get, batch_update=docs.update,
                                comments=lambda doc_id: [{'quotedFileContent': {'value': q}} for q in docs.comments],
                                modified_time=lambda *a: now, paint_blanks=lambda *a: '',
                                revisions_since=lambda *a: [{'lastModifyingUser': {'displayName': '周美玲'}, 'modifiedTime': now}]),
            mock.patch.object(kp, 'asker', lambda *a, **kw: ask),
            mock.patch.object(minutes_app, 'out', self.outs.append),
            mock.patch.object(minutes_app.subprocess, 'Popen', start),
            mock.patch('time.sleep', rest)]
        for x in self.patches:
            x.start()

    def tearDown(self):
        for x in self.patches:
            x.stop()
        ds.AUTH.clear()
        super().tearDown()

    def accepted(self) -> dict:
        """The Doc without its suggestions, as Google gives it for reading."""
        self.docs.suggested = False
        try:
            return self.docs.get()
        finally:
            self.docs.suggested = True

    def job(self):
        return minutes_app.Job(self.job_dir)

    def edit(self, *pairs) -> dict:
        md = self.job().md
        for old, new in pairs:
            self.assertIn(old, md)
            md = md.replace(old, new)
        return minutes_app.push_edit(self.job(), md)

    def follow(self):
        minutes_app.cmd_follow_points(self.job())

    def in_line(self, md: str | None = None):
        """The Doc has the minutes and the block as they are here, and none of it is taken for a colleague's edit."""
        data, job = kp.read(self.md_path), self.job()
        self.assertEqual(self.docs.tables(), [t.said for t in kp.tables(data)])
        self.assertFalse(kp.behind(data, job.md, self.docs.get()))
        self.assertEqual(ds.merge_remote(job.md, self.docs.get()), (job.md, []))
        self.assertEqual(job.state['revision'], self.docs.get()['revisionId'])
        self.assertEqual(minutes_app.pull(job)['edits'], 0)

    OWNER = ('| 寄報價單 | 陳小華 |', '| 寄報價單 | 林大同 |')
    EARLIER = ('10/14 前寄報價單', '10/12 前寄報價單')
    LATER = ('雙十一活動提前到 11/8 開跑', '雙十一活動延後到 11/18 開跑，先辦會員預購')      # only the AI can carry this over

    def again(self):
        """The window looks at the Doc once more, after the time something had to wait."""
        data = kp.read(self.md_path)
        kp.write(self.md_path, {**data, 'later': 0, 'ask_later': 0})
        minutes_app.cmd_refresh(self.job())
        self.follow()

    def whole(self, new: str) -> dict:
        """Rows of a table changed in the window: the whole document is uploaded again."""
        def upload(args, **kw):
            kp.uploading(self.md_path)
            fresh = Docs(self.md_path.read_text(encoding='utf-8'), kp.for_a_copy(self.md_path))
            self.docs.flat, self.docs.n = fresh.flat, self.docs.n + 1
            return types.SimpleNamespace(returncode=0, stdout='', stderr='')
        with mock.patch.object(minutes_app.subprocess, 'run', upload), mock.patch.object(minutes_app, 'refresh_record'):
            return minutes_app.push_edit(self.job(), new)

    def notes(self) -> str:
        """What was written down with the meeting; nothing of it goes into the app's own log."""
        path = self.job_dir / 'log.txt'
        common = Path(os.environ['VINUTES_LOG_DIR'])
        for log in common.glob('*') if common.is_dir() else ():
            self.assertNotIn('key points', log.read_text(encoding='utf-8'))
        return path.read_text(encoding='utf-8') if path.is_file() else ''

    def test_an_edit_in_the_window_reaches_the_block(self):
        self.edit(self.OWNER)
        self.assertEqual(self.started, [['follow_points', str(self.job_dir.resolve())]])
        self.follow()
        self.assertIn('林大同', str(self.docs.tables()[3][2]))
        self.assertEqual(self.asked, [])
        self.in_line()
        self.started.clear()
        self.edit(('確認線上商店改版的進度', '確認線上商店改版的進度與預算'))      # nothing in the block says this
        self.follow()
        self.in_line()

    def test_an_edit_in_the_doc_reaches_the_block(self):
        self.docs.typed('陳小華', '周美玲', 3)                             # in the table of the minutes: 寄報價單's owner
        minutes_app.cmd_refresh(self.job())
        self.assertIn('| 寄報價單 | 周美玲 |', self.job().md)
        self.assertEqual(len(self.started), 1)
        self.follow()
        self.assertIn('周美玲', str(self.docs.tables()[3][2]))
        self.in_line()
        self.assertIn('周美玲', self.outs[-1]['log'][0]['who'])

    def test_nothing_starts_when_the_block_is_right(self):
        minutes_app.cmd_refresh(self.job())
        minutes_app.points_after_edit(self.job(), self.docs.get())
        self.assertEqual(self.started, [])
        self.assertIn('寄報價單給客戶', self.outs[-1]['points'])            # what the window passes over when it looks for words
        kp.path_of(self.md_path).unlink()                                # minutes from before this version
        self.edit(self.OWNER)
        self.assertEqual((self.started, minutes_app.points_said(self.job())), ([], []))
        self.follow()

    def test_someone_still_typing_is_left_to_finish(self):
        self.edit(self.OWNER)
        self.while_resting = [lambda n=n: self.edit(('10/%d 前寄報價單' % (14 - n), '10/%d 前寄報價單' % (13 - n)))
                              for n in range(3)]
        self.follow()
        self.assertEqual(len(self.docs.sent), 5)                         # four edits of the minutes, then the block once
        self.assertIn('10/11', str(self.docs.tables()[3][1]))
        self.in_line()
        self.assertEqual(set(self.naps), {minutes_app.POINTS_REST})

    def test_the_ai_is_asked_once_and_its_answer_goes_into_the_doc(self):
        self.edit(('雙十一活動提前到 11/8 開跑', '雙十一活動延後到 11/18 開跑，先辦會員預購'))
        ai = self.changed()
        ai['decisions'][1]['text'] = '雙十一活動延後到 11/18 開跑'
        self.answers = [ai, FINE]
        self.follow()
        self.assertEqual(len(self.asked), 2)
        self.assertIn('雙十一活動延後到 11/18 開跑', self.docs.tables()[2][0][0])
        self.in_line()

    def test_an_edit_made_while_the_ai_is_thinking_is_not_lost(self):
        self.edit(('雙十一活動提前到 11/8 開跑', '雙十一活動延後到 11/18 開跑，先辦會員預購'))
        ai = self.changed()
        ai['decisions'][1]['text'] = '雙十一活動延後到 11/18 開跑'
        self.while_asking = [lambda: self.edit(('延後到 11/18 開跑', '延後到 11/20 開跑'))]
        self.answers = [ai, FINE]
        self.follow()
        self.assertIn('雙十一活動延後到 11/20 開跑', self.docs.tables()[2][0][0])
        self.assertEqual(sum('11/18' in str(r) for r in self.docs.sent), 1)      # the block never said 11/18
        self.in_line()

    def test_offline_the_block_waits_and_goes_out_later(self):
        self.offline = 'OFFLINE: no network'
        md = MD.replace(*self.OWNER)
        self.md_path.write_text(md, encoding='utf-8')
        (self.job_dir / '同步基準.md').write_text(md, encoding='utf-8')     # as if the minutes themselves got through
        self.follow()
        data = kp.read(self.md_path)
        self.assertIn('林大同', data['todo'][1]['who'])                    # here at once
        self.assertGreater(data['later'], 0)
        self.assertFalse(kp.behind(data, md))                            # and not tried again every few seconds
        self.offline = ''
        self.docs.typed('陳小華', '林大同', 3)
        job = self.job()
        minutes_app.synced(job, md, self.docs.get()['revisionId'])
        job.save_state()
        data['later'] = 0
        kp.write(self.md_path, data)
        self.assertTrue(kp.behind(data, md))
        self.follow()
        self.in_line()

    def test_an_edit_the_minutes_do_not_have_yet_comes_first(self):
        self.edit(self.OWNER)
        self.docs.typed('先換新版的結帳按鈕', '先換新版的購買按鈕')            # and no window is open to bring it in
        sent = len(self.docs.sent)
        self.follow()
        self.assertEqual(len(self.docs.sent), sent)
        self.assertLess(len(self.naps), 30)                              # it does not wait for ever
        self.assertIn('林大同', kp.read(self.md_path)['todo'][1]['who'])     # the preview and a Word file have it already
        minutes_app.cmd_refresh(self.job())
        self.follow()
        self.in_line()

    def test_someone_typing_at_the_very_moment_of_sending(self):
        self.edit(self.OWNER)
        update, first = self.docs.update, []

        def busy(doc_id, requests, revision):
            if not first:
                first.append(1)
                self.docs.typed('先換新版的結帳按鈕', '先換新版的購買按鈕')
                raise SystemExit('HTTP 400 from Google: {"message": "The required revision ID does not match the latest revision"}')
            return update(doc_id, requests, revision)
        self.while_resting = [lambda: None, lambda: minutes_app.cmd_refresh(self.job())]    # the open window's
        with mock.patch.object(ds, 'batch_update', busy):
            self.follow()
        self.assertIn('先換新版的購買按鈕', self.job().md)
        self.in_line()

    def test_a_doc_that_could_not_be_read_when_it_was_made(self):
        data = self.picked()
        self.assertNotIn('drawn', data)
        self.offline = 'OFFLINE: no network'
        with mock.patch.object(ds, 'get_doc', side_effect=SystemExit(self.offline)):
            auto_minutes.remember_revision(self.job_dir, self.md_path, 'D' * 30)
        self.assertIn('revision not recorded', (self.job_dir / 'log.txt').read_text(encoding='utf-8'))
        self.offline = ''
        self.edit(self.OWNER)
        self.follow()
        self.in_line()

    def test_a_waiting_suggestion_or_comment_is_never_disturbed(self):
        self.docs.suggested = True
        self.edit(self.OWNER)
        sent = len(self.docs.sent)
        self.follow()
        self.assertEqual(len(self.docs.sent), sent)
        self.assertTrue(kp.pending(kp.read(self.md_path)))
        self.docs.suggested, self.docs.comments = False, ['更新 20 件商品的照片']
        self.edit(('10/21 前完成', '10/20 前完成'))
        data = kp.read(self.md_path)
        data['later'] = 0
        kp.write(self.md_path, data)
        self.follow()                                                    # words alone: the comment keeps its place
        self.in_line()

    def test_words_typed_in_the_block_are_kept_when_it_follows(self):
        self.docs.typed('寄報價單給客戶', '寄報價單給客戶和經銷商')
        minutes_app.cmd_refresh(self.job())
        self.assertEqual(len(self.started), 1)
        self.assertEqual(self.job().md, MD)                              # it is no edit of the minutes
        self.follow()
        self.edit(self.OWNER)
        self.follow()
        row = next(r for r in self.docs.tables()[3] if '經銷商' in str(r))
        self.assertIn('林大同', str(row))
        self.in_line()

    def test_a_table_that_goes_while_the_others_are_sent_stays_away(self):
        self.edit(self.OWNER)
        update = self.docs.update

        def meanwhile(doc_id, requests, revision):
            done = update(doc_id, requests, revision)
            self.docs.drop_table(1)
            return done
        with mock.patch.object(ds, 'batch_update', meanwhile):
            self.follow()
        minutes_app.cmd_refresh(self.job())
        self.follow()
        self.assertEqual(kp.read(self.md_path)['theirs'], {'chart': None})
        self.edit(('| 寄報價單 | 林大同 |', '| 寄報價單 | 王小明 |'), ('App 860', 'App 960'))
        self.follow()
        self.assertEqual(len(self.docs.tables()), 3)
        row = next(r for r in self.docs.tables()[2] if '寄報價單給客戶' in str(r))
        self.assertIn('王小明', str(row))                                  # the others go on
        self.in_line()

    def test_an_answer_that_never_came_back(self):
        """Google took the change and the network lost the answer: the app's own words are not a colleague's."""
        update = self.docs.update

        def lost(*a):
            self.assertIn('sending', kp.read(self.md_path))              # on disk first: the app may be gone a moment later
            update(*a)
            raise SystemExit('OFFLINE: timed out')
        self.edit(self.OWNER)
        with mock.patch.object(ds, 'batch_update', lost):
            self.follow()
        self.again()
        self.in_line()
        self.assertFalse(any(i.get('hand') for _, i in kp.every_item(kp.read(self.md_path))))
        self.edit(self.OWNER[::-1])
        with mock.patch.object(ds, 'batch_update', lost):
            self.follow()
        self.edit(('| 寄報價單 | 陳小華 |', '| 寄報價單 | 周美玲 |'))        # and once more before the next look
        self.again()
        self.in_line()
        self.assertEqual(self.docs.actions()['寄報價單給客戶'], ('10/14', '周美玲'))
        self.edit(('| 寄報價單 | 周美玲 |', '| 寄報價單 | 王小明 |'))        # a row less in the block: that table is drawn again
        with mock.patch.object(ds, 'batch_update', lost):
            self.follow()
        self.again()
        self.in_line()
        self.assertEqual(kp.read(self.md_path)['theirs'], {})            # nobody but the app changed its rows

    def test_what_google_refuses_is_sent_again_later(self):
        self.edit(self.OWNER)
        with mock.patch.object(ds, 'batch_update', side_effect=SystemExit('HTTP 429 from Google: too many requests')):
            self.follow()
        data = kp.read(self.md_path)
        self.assertNotIn('sending', data)
        self.assertFalse(kp.behind(data, self.job().md, self.docs.get()))        # not again every few seconds
        self.assertIn('not in the Doc yet (HTTP 429', self.notes())
        self.again()
        self.in_line()

    def test_words_typed_before_the_app_has_read_the_doc_back(self):
        self.edit(self.OWNER)
        update = self.docs.update

        def meanwhile(*a):
            done = update(*a)
            self.docs.typed('寄報價單給客戶', '寄報價單給客戶和經銷商')
            return done
        with mock.patch.object(ds, 'batch_update', meanwhile):
            self.follow()
        self.again()
        self.assertEqual(self.docs.actions()['寄報價單給客戶和經銷商'], ('10/14', '林大同'))
        self.in_line()

    def test_an_answer_that_does_not_fit_is_not_asked_for_every_few_seconds(self):
        self.edit(self.LATER)
        self.answers = [AI, FINE]
        with mock.patch.object(kp, 'take_in', side_effect=KeyError('from')):
            self.follow()
        self.assertIn("key points: KeyError: 'from'", self.notes())
        self.started.clear()
        minutes_app.cmd_refresh(self.job())
        self.assertEqual(self.started, [])
        ai = self.changed()
        ai['decisions'][1]['text'] = '雙十一活動延後到 11/18 開跑'
        self.answers = [ai, FINE]
        self.again()                                                     # an hour later
        self.in_line()

    def test_an_answer_that_never_fits_is_given_up(self):
        real, ai, day = kp.take_in, self.changed(), 86401
        ai['decisions'][1]['text'] = '雙十一活動延後到 11/18 開跑'
        self.edit(self.LATER)

        def odd(data, change):
            if change is not None:
                raise KeyError('from')
            real(data, change)
        start = kp.time.time()
        for days in range(len(kp.LATER) + 4):
            self.answers = [ai, FINE]
            with mock.patch.object(kp, 'take_in', odd), mock.patch('time.time', lambda: start + days * day):      # noqa: B023
                minutes_app.cmd_refresh(self.job())
                self.follow()
        self.assertEqual(len(self.asked), 2 * (len(kp.LATER) + 1))       # each time picked and checked
        self.assertIn(kp.whole(self.LATER[1], 60), self.docs.tables()[2][0][0])           # the line's own words
        self.in_line()

    def test_something_no_rule_foresaw_is_looked_at_once(self):
        """However it goes wrong: written down with the meeting, and tried again at the next edit or in an hour."""
        for name in ('follow', 'heard', 'pending', 'touched'):
            with mock.patch.object(kp, name, side_effect=ValueError('陳小華 has said too much')):
                self.edit(self.OWNER)
                self.follow()
                self.started.clear()
                for _ in range(3):
                    minutes_app.cmd_refresh(self.job())
                self.assertEqual((self.started, self.outs[-1]['warning']), ([], ''), name)
            self.assertIn('key points: ValueError', self.notes())
            self.started.clear()
            self.edit(self.EARLIER)                                       # the next edit: as if nothing had been
            self.assertEqual(len(self.started), 1, name)
            self.follow()
            self.in_line()
            self.edit(self.OWNER[::-1], self.EARLIER[::-1])
            self.follow()
        with mock.patch.object(kp, 'follow', side_effect=ValueError('x')):
            self.edit(self.OWNER)
            self.follow()
        self.started.clear()
        data = kp.read(self.md_path)
        kp.write(self.md_path, {**data, 'odd': [data['odd'][0], 0]})     # an hour later, without an edit
        minutes_app.cmd_refresh(self.job())
        self.assertEqual(len(self.started), 1)
        self.follow()
        self.in_line()

    def test_a_block_a_colleague_deleted_stays_away(self):
        while self.docs.tables():
            self.docs.drop_table(0)
        self.again()
        self.edit(self.OWNER)
        self.follow()
        self.assertTrue(self.whole(self.job().md.replace(PHOTOS, PHOTOS + '| 7 | 訂會議室 | 陳小華 | 訂會議室。 |\n'))['whole'])
        self.again()
        self.assertEqual((self.docs.tables(), self.asked), ([], []))
        self.assertNotIn('as uploaded', self.notes())                    # nothing is missing: nobody wants it there
        self.assertNotIn('class="points"', minutes_app.preview(self.job().md, [], [], self.md_path))

    def test_a_meeting_deleted_while_its_block_is_looked_at(self):
        self.edit(self.OWNER)
        read = self.docs.get

        def deleted(*a):
            for path in minutes_app.beside_minutes(self.job()):
                path.unlink()
            return read()
        with mock.patch.object(ds, 'get_doc_inline', deleted):
            self.follow()
        self.assertEqual([p.name for p in self.root.iterdir() if p.is_file()], [])     # and nothing is written there again

    def test_what_the_user_types_while_the_app_is_sending_is_the_users(self):
        job = self.job()
        minutes_app.own_write(job, 'r2')
        mine = {'lastModifyingUser': {'displayName': '王小明', 'me': True}, 'modifiedTime': minutes_app.to_utc(job.state['synced_at'])}
        self.assertEqual((minutes_app.authors_since(job, revs=[mine]), minutes_app.authors_since(job, revs=[])), (['你'], []))

    def test_what_goes_out_says_what_the_minutes_say(self):
        self.edit(self.LATER)                                            # and the AI does not answer
        minutes_app.points_settled(self.job(), self.docs.get())
        self.assertIn('雙十一活動延後到 11/18 開跑，先辦會員預購', self.docs.tables()[2][0][0])
        data = kp.read(self.md_path)
        self.assertEqual(self.docs.tables(), [t.said for t in kp.tables(data)])
        self.assertEqual((data['quiet'], len(data['ask'])), (True, 1))   # the AI still looks at it when it can
        self.edit(self.LATER[::-1])
        with mock.patch.object(kp, 'follow', side_effect=ValueError('x')):
            minutes_app.points_settled(self.job(), self.docs.get())      # something is wrong with the block: they go out
        self.assertIn('key points: ValueError: x', self.notes())

    def test_an_agreement_taken_back_does_not_go_out(self):
        self.edit(('統一處理。', '統一處理。客戶後來沒有同意，下次再談。'))       # and the AI does not answer
        minutes_app.points_settled(self.job(), self.docs.get())
        self.assertEqual(self.docs.tables()[2][0][0][1:], ['官網改用會員系統登入', '雙十一活動提前到 11/8 開跑'])
        copied = str([t.said for t in kp.tables(kp.read(self.md_path))])
        self.assertNotIn('退貨申請', copied)                             # nor in the file that is sent
        self.answers = [self.changed(decisions=AI['decisions'][:2]), FINE]
        self.again()
        self.assertEqual(self.docs.tables()[2][0][0][1:], ['官網改用會員系統登入', '雙十一活動提前到 11/8 開跑'])
        self.in_line()

    def test_one_process_at_a_time_and_a_file_waits_for_it(self):
        self.edit(self.OWNER)
        mine = minutes_app.one_at_a_time(self.job())
        self.assertTrue(minutes_app.points_after_edit(self.job()) is True)
        self.follow()                                                    # a second one goes home at once
        self.assertTrue(kp.behind(kp.read(self.md_path), self.job().md))
        self.while_resting = [lambda: None, mine.close]
        minutes_app.points_settled(self.job())
        self.assertEqual(len(self.naps), 2)
        self.follow()
        self.naps.clear()
        minutes_app.points_settled(self.job(), self.docs.get())
        self.assertEqual(self.naps, [])                                  # nothing to wait for

    def test_names_picked_in_the_side_panel_reach_the_block_together(self):
        """Two voices named and a person taken off, one right after the other: the Doc gets the minutes once, the block
        follows once, and nobody asks the AI about a name."""
        voices = lambda text: text.replace('陳小華', '講者 A').replace('林大同', '講者 B')      # noqa: E731
        md = voices(MD)
        data = self.picked(json.loads(voices(json.dumps(AI, ensure_ascii=False))), md=md)
        self.docs.flat, self.docs.n = Docs(md, kp.tables(data)).flat, self.docs.n + 1
        kp.remember(data, self.docs.get())
        kp.write(self.md_path, data)
        job = self.job()
        minutes_app.synced(job, md, self.docs.get()['revisionId'])
        job.save_state()
        (self.job_dir / '逐字稿.txt').write_text('', encoding='utf-8')
        (self.job_dir / '講者.json').write_text(json.dumps({'lines': [], 'groups': {
            g: {'name': '', 'seconds': 60, 'sample': [1, 3]} for g in 'AB'}}), encoding='utf-8')
        self.asked.clear()
        sends, clicks = self.docs.n, [{'kind': 'speaker', 'group': 'A', 'name': '周美玲'}, {'kind': 'leave', 'name': '王小明'},
                                      {'kind': 'speaker', 'group': 'B', 'name': '黃建國'}]
        minutes_app.cmd_side(self.job(), json.dumps(clicks, ensure_ascii=False))
        self.assertEqual((self.outs[-1]['failed'], self.docs.n, len(self.started)), ([], sends + 1, 1))
        self.follow()
        self.assertEqual([i['who'] for i in kp.read(self.md_path)['todo']],
                         [['王小明'], ['周美玲'], ['周美玲'], ['黃建國'], ['王小明', '黃建國'], ['王小明']])
        self.assertEqual((self.docs.n, self.asked), (sends + 2, []))
        self.in_line()

    def test_the_whole_doc_uploaded_again_keeps_what_people_changed_in_the_block(self):
        self.docs.typed('寄報價單給客戶', '寄報價單給客戶和經銷商')
        job = self.job()
        minutes_app.synced(job, MD, self.docs.get()['revisionId'])
        job.save_state()
        new = MD.replace(PHOTOS, PHOTOS + '| 7 | 訂會議室 | 陳小華 | 訂 10/14 的會議室。 |\n')

        self.assertTrue(self.whole(new)['whole'])
        self.assertIn('寄報價單給客戶和經銷商', str(self.docs.tables()[3]))
        data = kp.read(self.md_path)
        self.assertFalse(kp.touched(data, self.docs.get()))
        self.assertFalse(kp.pending(data))
        self.assertEqual(data['ask'], [{'was': '', 'now': '訂會議室｜陳小華｜訂 10/14 的會議室。'}])   # the new row is next

    def test_something_wrong_with_the_block_does_not_stop_the_upload(self):
        with mock.patch.object(kp, 'remember', side_effect=KeyError('周總經理')):
            done = self.whole(MD.replace(PHOTOS, ''))
        self.assertEqual((done['whole'], done['warning'], self.job().state['revision']), (True, '', self.docs.get()['revisionId']))
        self.assertIn('key points: KeyError', self.notes())

    def test_minutes_changed_and_uploaded_outside_the_app(self):
        """Claude Code changes an owner in the file and runs md_to_gdoc.py: the Doc has the block with the new owner."""
        md = MD.replace(*self.OWNER)
        self.md_path.write_text(md, encoding='utf-8')
        data = kp.read(self.md_path)
        self.assertTrue(kp.follow(data, md))
        fresh = Docs(md, kp.tables(data))
        self.docs.flat, self.docs.n = fresh.flat, self.docs.n + 1
        minutes_app.cmd_refresh(self.job())
        self.follow()
        self.in_line()
        self.edit(self.OWNER[::-1])                                       # and back again, in the window
        self.follow()
        self.in_line()
        self.assertEqual(kp.read(self.md_path)['todo'], self.data['todo'])
        self.assertEqual(self.docs.tables()[3], kp.tables(self.data)[3].said)

    def test_an_owner_changed_in_both_places_follows_the_minutes_again(self):
        old, new = (row.split('|')[2].strip() for row in self.OWNER)
        self.docs.typed(old, new, 0)                                      # in the block
        self.docs.typed(old, new, 2)                                      # and in the table of the minutes
        minutes_app.cmd_refresh(self.job())
        self.assertIn(self.OWNER[1], self.job().md)
        self.follow()
        self.in_line()
        self.assertNotIn('"hand": {"', json.dumps(kp.read(self.md_path)))
        self.edit(self.OWNER[::-1])                                       # back again, in the window
        self.follow()
        self.in_line()
        self.assertEqual(self.docs.tables()[3], kp.tables(self.data)[3].said)

    def test_finding_words_looks_at_the_minutes_first(self):
        minutes_app.cmd_locate(self.job(), '初步共識')
        block = view.seen(self.docs.get())['todo'].end / self.docs.get()['body']['content'][-1]['endIndex']
        self.assertGreater(self.outs[-1]['at'], block)
        minutes_app.cmd_locate(self.job(), '日期未定')                      # only the block says this
        self.assertLess(self.outs[-1]['at'], block)


class OnThePage(Points):
    """The window's own preview and the Word file have the block too, and neither writes it into the minutes."""

    def test_the_preview_shows_it_and_reads_back_without_it(self):
        self.picked()
        page = minutes_app.preview(MD, [], [], self.md_path)
        self.assertLess(page.index('class="points"'), page.index('一、會議基本資料'))
        self.assertGreater(page.index('class="points"'), page.index('會議紀錄</h1>'))
        for words in ('會議重點', '9 月訂單達成率 124%', '各通路訂單數', '完成雙十一活動頁面初稿', '日期未定'):
            self.assertIn(words, page)
        plain = minutes_app.preview(MD, [], [])
        self.assertEqual(minutes_html.back(page), minutes_html.back(plain))
        self.assertEqual(ds.parse(minutes_html.back(page))[1], ds.parse(MD)[1])
        self.assertNotIn('<img', page)
        self.assertNotIn('class="points"', plain)

    def test_words_of_the_minutes_cannot_become_markup(self):
        md = MD.replace('官網改用會員系統登入', '官網改用 <b>會員</b> & 登入')
        ai = self.changed()
        ai['decisions'][0]['text'] = '官網改用 <script>alert()</script> & 登入'
        self.picked(ai, md=md)
        page = minutes_app.preview(md, [], [], self.md_path)
        self.assertNotIn('<script>', page)
        self.assertIn('&lt;script&gt;', page)

    def test_the_word_file_has_it_as_tables(self):
        import md_to_docx
        from docx import Document
        self.picked()
        out = self.root / 'minutes.docx'
        md_to_docx.build(self.md_path, out)
        made = Document(str(out))
        self.assertEqual(len(made.tables), 5)                            # four of the block, one of the minutes
        self.assertEqual(made.tables[0].cell(1, 0).text, '9 月訂單達成率 124%')
        self.assertEqual(made.tables[3].cell(1, 2).text, '更換購物車頁面的結帳按鈕')
        self.assertEqual(len(made.inline_shapes), 0)
        body = [el.tag.rsplit('}', 1)[1] for el in made.element.body]
        self.assertEqual(body[:2], ['p', 'p'])                           # the two title lines stay on top
        self.assertIn('tbl', body[2:4])
        self.assertIn('w:name="action_items"', made.element.xml)
        kp.path_of(self.md_path).unlink()
        md_to_docx.build(self.md_path, out)
        self.assertEqual(len(Document(str(out)).tables), 1)

    def word(self, final: bool = False) -> list:
        """The words of every table of the Word file."""
        import md_to_docx
        from docx import Document
        made = Document(str(md_to_docx.build(self.md_path, self.root / 'out.docx', final)))
        self.body = [el.tag.rsplit('}', 1)[1] for el in made.element.body]
        return ['\n'.join(c.text for r in t.rows for c in r.cells) for t in made.tables]

    def test_a_word_file_for_people_waits_for_nobody(self):
        self.picked()
        self.md_path.write_text(MD.replace(*InTheApp.LATER), encoding='utf-8')
        self.assertIn(InTheApp.LATER[0], self.word()[2])                  # going up to the Doc: the AI has yet to look
        self.assertIn(InTheApp.LATER[1], self.word(final=True)[2])

    def test_a_table_above_the_first_heading_is_not_the_blocks(self):
        md = MD.replace('## 一、', '| 日期 | 地點 |\n|---|---|\n| 10/7 | 會議室 A |\n\n## 一、', 1)
        data = self.picked(self.at(md), md=md)
        self.assertEqual(self.word()[0], '日期\n地點\n10/7\n會議室 A')
        self.assertEqual(self.body[:5], ['p', 'p', 'tbl', 'p', 'tbl'])    # Word makes one of two tables that touch
        docs = Docs(md, kp.tables(data))
        self.assertTrue(kp.remember(data, docs.get()))
        self.assertEqual(ds.merge_remote(md, docs.get()), (md, []))

    def test_what_word_cannot_hold_is_left_out(self):
        data = self.picked()
        data['decisions'][0]['text'] = '官網改用\x0b會員\x07系統登入'
        kp.write(self.md_path, data)
        self.assertIn('官網改用會員系統登入', self.word()[2])

    def test_something_wrong_with_the_block_leaves_the_minutes_whole(self):
        data = self.picked()
        data['figure'].pop('items')
        kp.path_of(self.md_path).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        with mock.patch('sys.stderr'):
            self.assertEqual(len(self.word()), 1)
            page = minutes_app.preview(MD, [], [], self.md_path)
        self.assertEqual(page, minutes_app.preview(MD, [], []))

    def test_a_doc_pulled_back_by_hand_comes_without_it(self):
        from gdoc_to_md import without_key_points
        titles, body = '# 線上商店改版 週會\n\n# 會議紀錄\n\n', '## 一、會議基本資料\n\n| 項目 | 說明 |\n| :---- | :---- |\n| 初步共識 | 三項 |\n'
        block = ('| 會議重點 | 10/7（三） |\n| :---- | ----: |\n| **9 月訂單達成率 124%** |  |\n\n \n\n'      # as Google exports it
                 '| 初步共識 官網改用會員系統登入 | 待決事項 是否加開夜間客服 |\n| :---- | :---- |\n\n \n\n'
                 '| 行動方案 |  | 6 件 |\n| :---- | :---- | ----- |\n| **10/14** | **\xa0王小明\xa0** | 更換結帳按鈕 |\n\n')
        self.assertEqual(without_key_points(titles + block + body), titles + body)
        self.assertEqual(without_key_points(titles + '同事寫在最前面的一句話\n\n' + body), titles + '同事寫在最前面的一句話\n\n' + body)
        plain = titles + '| 日期 | 地點 |\n| :---- | :---- |\n| 10/7 | 會議室 |\n\n' + body
        self.assertEqual(without_key_points(plain), plain)               # a table somebody else put there
        plain = titles + '| 行動方案 | 負責 |\n| :---- | :---- |\n| 訂攝影棚 | 周美玲 |\n\n' + body
        self.assertEqual(without_key_points(plain), plain)               # and one that is called like one of the block's

    def test_minutes_edited_outside_the_app_have_their_names_right_in_a_word_file(self):
        self.picked()
        self.md_path.write_text(MD.replace('| 寄報價單 | 陳小華 |', '| 寄報價單 | 林大同 |'), encoding='utf-8')
        before = kp.path_of(self.md_path).read_text(encoding='utf-8')
        from docx import Document
        import md_to_docx
        doc = Document(str(md_to_docx.build(self.md_path, self.root / 'out.docx')))
        rows = [[c.text.strip() for c in r.cells] for t in doc.tables[:4] for r in t.rows]
        self.assertTrue(any('林大同' in r[1] and '寄報價單給客戶' in r[2] for r in rows if len(r) == 3), rows)
        self.assertEqual(kp.path_of(self.md_path).read_text(encoding='utf-8'), before)       # the app's own file is not touched

    def test_english_minutes_get_english_titles(self):
        md = ('# Online shop weekly\n\n# Meeting minutes\n\n## 1. Basics\n\n- **Time**: 2026/10/07 14:00\n\n## 2. Discussion\n\n'
              'September had 2,480 orders, 124% of the goal.\n\n## 3. Agreements\n\n1. The sale starts on 11/8.\n\n'
              '## 4. Action Items\n\n| No. | Item | Owner | Notes |\n|---|---|---|---|\n| 1 | Send the quote | Alex | By 10/14. |\n')
        self.md_path.write_text(md, encoding='utf-8')
        lines = [x.text for x in kp.lines_of(md)]
        at = {name: next(n for n, x in enumerate(lines, 1) if words in x) for name, words in
              (('orders', '2,480'), ('sale', '11/8'), ('quote', 'Send the quote'))}
        self.answers = [{'headline': {'text': 'September reached 124% of the goal', 'from': [at['orders']]},
                         'numbers': [{'value': '2,480', 'unit': 'orders', 'label': 'September', 'from': [at['orders']]}],
                         'figure': None, 'decisions': [{'text': 'The sale starts on 11/8', 'from': [at['sale']]}], 'open': [],
                         'todo': [{'row': at['quote'], 'when': '10/14', 'who': ['Alex'], 'what': 'Send the quote', 'from': [at['quote']]}]}, FINE]
        self.assertTrue(kp.make(self.md_path, 'en', MET, self.ask))
        page = minutes_app.preview(md, [], [], self.md_path)
        self.assertIn('Key Points', page)
        self.assertNotRegex(re.sub(r'<style.*?</style>', '', page, flags=re.S), '[\u4e00-\u9fff]')
        docs = Docs(md, kp.tables(kp.read(self.md_path)))
        self.assertEqual(len(docs.tables()), 4)
        self.assertEqual(ds.doc_to_md(docs.get()), ds.doc_to_md(Docs(md).get()))


if __name__ == '__main__':
    unittest.main()
