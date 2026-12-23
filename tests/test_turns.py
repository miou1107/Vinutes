"""Who is talking when (scripts/turns.py): the lines cut where the voice changes, and the speakers named from it."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
os.environ.setdefault('MINUTES_HOME', tempfile.mkdtemp(prefix='turns-test-'))
os.environ.setdefault('VINUTES_LOG_DIR', os.path.join(os.environ['MINUTES_HOME'], 'logs'))

import numpy as np  # noqa: E402

import google_setup  # noqa: E402
import speakers  # noqa: E402
import transcribe  # noqa: E402
import turns  # noqa: E402


def heard(seconds: float, *talk):
    """The model's hearing of a recording: talk = (voice, start, end), ..."""
    active = np.zeros((round(seconds * 100), turns.VOICES), dtype=bool)
    for voice, a, b in talk:
        active[round(a * 100):round(b * 100), voice] = True
    return active


def timed(text: str, start: float, step: float):
    """A line whose recogniser gave each character a time."""
    at = [i for i, c in enumerate(text) if c not in turns.STOPS]
    return [start, start + len(at) * step, text, [[p, start + i * step, start + (i + 1) * step] for i, p in enumerate(at)]]


class Cut(unittest.TestCase):
    def test_a_question_and_its_answer_in_one_line_become_two(self):
        line = timed('這個下週可以給嗎可以我禮拜三給你', 10, 0.25)              # 8 characters, then 8
        out = turns.cut([line], heard(20, (2, 10, 12), (5, 12, 14)))
        self.assertEqual(out, [[10, 12.0, '這個下週可以給嗎'], [12.0, 14.0, '可以我禮拜三給你']])

    def test_the_cut_goes_to_the_comma_next_to_it(self):
        line = timed('這個下週可以給嗎，可以我禮拜三給你', 10, 0.25)
        out = turns.cut([line], heard(20, (2, 10, 12.25), (5, 12.25, 14)))       # heard one character late
        self.assertEqual([seg[2] for seg in out], ['這個下週可以給嗎，', '可以我禮拜三給你'])

    def test_a_short_yes_inside_a_sentence_leaves_it_whole(self):
        line = timed('我們先把網站的內容整理好再請對方看', 0, 0.25)
        self.assertEqual(turns.cut([line], heard(5, (0, 0, 2), (1, 2, 2.5), (0, 2.5, 4.25))), [line[:3]])
        self.assertEqual(turns.cut([line], heard(5, (0, 0, 4.25), (1, 1, 3))), [line[:3]])     # talked over, not taken over

    def test_a_line_without_word_times_is_cut_by_an_even_pace(self):
        line = [0, 10, 'Can you send it on Monday yes I will send it on Monday']
        out = turns.cut([line], heard(12, (0, 0, 4.6), (1, 4.6, 10)))
        self.assertEqual([seg[2] for seg in out], ['Can you send it on Monday', 'yes I will send it on Monday'])
        self.assertEqual([out[0][0], out[1][1]], [0, 10])
        self.assertEqual(turns.cut([[0, 3, '好我知道了']], heard(4, (0, 0, 1.5), (1, 1.5, 3))), [[0, 3, '好我知道了']])   # too short to guess

    def test_no_word_is_lost_whatever_was_heard(self):
        rng = np.random.default_rng(3)
        text = 'OK，我們「下週三」再看 Q3 的數字，3.5% 是不是太高？應該還好 Amy 說的對。'
        for _ in range(200):
            active = np.repeat(rng.random((40, turns.VOICES)) > 0.8, 50, axis=0)
            line = [0, 18, text] if rng.random() < 0.5 else timed(text, 0, 0.4)
            out = turns.cut([line], active)
            self.assertEqual(''.join(seg[2] for seg in out).replace(' ', ''), text.replace(' ', ''))
            self.assertEqual((out[0][0], out[-1][1]), (line[0], line[1]))
            self.assertTrue(all(a <= b for a, b, _ in out) and all(p[1] <= q[0] + 1e-6 for p, q in zip(out, out[1:])))

    def test_nobody_heard_leaves_the_lines_alone(self):
        lines = [timed('這個下週可以給嗎可以我禮拜三給你', 10, 0.25), [30, 30, '嗯']]
        self.assertEqual(turns.cut(lines, heard(5)), [seg[:3] for seg in lines])


class Activity(unittest.TestCase):
    """How the recording is given to the model, with a stand-in for the model."""

    def test_every_10_ms_is_judged_once_and_the_memory_goes_along(self):
        seconds, sizes = 70.0, []
        x = np.arange(round(seconds * turns.RATE), dtype=np.float32)

        def run(window, valid, memory):
            sizes.append((len(window), valid, len(memory)))
            blocks = len(memory) + -(-valid // turns.SUB)
            logits = np.full((blocks * turns.SUB, turns.VOICES), -5, dtype=np.float32)
            logits[len(memory) * turns.SUB:, len(sizes) - 1] = 5            # window 1: voice 0, window 2: voice 1, ...
            return logits, np.ones((blocks, turns.HIDDEN), np.float32), np.zeros(turns.HIDDEN, np.float32)
        active = turns.activity(x, run)
        self.assertEqual(active.shape, (7000, turns.VOICES))
        self.assertTrue((active.sum(1) == 1).all())
        self.assertEqual([int(active[:, k].sum()) for k in range(3)], [2720, 2720, 1560])
        self.assertEqual([m for *_, m in sizes], [0, 304, 304])

    def test_the_memory_keeps_every_voices_clearest_moments(self):
        p = np.full((600, turns.VOICES), 0.01, dtype=np.float32)
        p[:560, 0] = 0.9                                                    # one voice talks nearly all the time
        p[560:600, 1] = 0.9
        kept = turns.clearest(p)
        self.assertEqual(len(kept), turns.CACHE)
        self.assertGreaterEqual(sum(560 <= i < 600 for i in kept), turns.CACHE // turns.VOICES - 1)   # the quiet one keeps a share
        self.assertGreaterEqual(int((kept == 600).sum()), 1)                # and the empty slots are the silence print

    def test_a_recording_shorter_than_a_frame_has_nobody(self):
        self.assertEqual(turns.activity(np.zeros(50, np.float32), None).shape, (0, turns.VOICES))


class Fetch(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix='turns-'))
        self.saved = turns.MODEL, turns.PART
        turns.MODEL, turns.PART = self.home / 'models' / turns.MODEL.name, self.home / 'models' / turns.PART.name
        self.pack = self.home / 'pack.tar.bz2'
        with tarfile.open(self.pack, 'w:bz2') as t:
            for name, data in (('model/README.md', b'hi'), ('model/' + turns.MODEL.name, b'0' * 1_100_000)):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))

    def tearDown(self):
        turns.MODEL, turns.PART = self.saved
        shutil.rmtree(self.home, ignore_errors=True)

    def test_only_the_model_is_unpacked_and_nothing_else_is_left(self):
        turns.fetch(self.pack.as_uri(), hashlib.sha256(self.pack.read_bytes()).hexdigest())
        self.assertTrue(turns.here())
        self.assertEqual([f.name for f in turns.MODEL.parent.iterdir()], [turns.MODEL.name])
        turns.fetch('file:///nowhere')                                      # already here: no download

    def test_another_file_than_expected_is_not_used(self):
        with self.assertRaises(ValueError):
            turns.fetch(self.pack.as_uri(), '0' * 64)
        self.assertEqual(list(turns.MODEL.parent.iterdir()), [])


class Named(unittest.TestCase):
    """The speakers of a meeting from the model's hearing of it and the voice prints."""

    def setUp(self):
        self.rng = np.random.default_rng(11)
        common = self.unit(self.rng.normal(size=192))
        self.people = {n: self.unit(common + 1.1 * self.unit(self.rng.normal(size=192))) for n in ('vin', 'amy', 'kai')}
        shutil.rmtree(speakers.VOICES, ignore_errors=True)

    tearDown = lambda self: shutil.rmtree(speakers.VOICES, ignore_errors=True)    # noqa: E731

    def unit(self, v):
        return v / np.linalg.norm(v)

    def print_of(self, *who, noise=0.5):
        return self.unit(sum(self.people[w] for w in who) + noise * self.unit(self.rng.normal(size=192)))

    def meeting(self, *lines):
        """lines: (voice the model heard, who it is, seconds) one after the other -> what label_heard() takes"""
        V, spans, talk, at = [], [], [], 0.0
        for voice, who, seconds in lines:
            V.append(self.print_of(who))
            spans.append((at, at + seconds))
            talk.append((voice, at, at + seconds))
            at += seconds + 1
        return np.array(V, dtype=np.float32), np.ones(len(V), dtype=bool), spans, heard(at, *talk)

    def label(self, lines, people=None):
        V, ok, spans, active = self.meeting(*lines)
        return speakers.label_heard(V, ok, spans, people or {}, active)

    def test_each_voice_the_model_heard_is_a_speaker_with_its_kept_name(self):
        kept = {'Amy': np.array([self.print_of('amy') for _ in range(9)])}
        result, alone = self.label([(3, 'vin', 6), (1, 'amy', 5)] * 6 + [(0, 'kai', 5)] * 5, kept)
        self.assertEqual(result['lines'], ['A', 'B'] * 6 + ['C'] * 5)
        self.assertEqual([g['name'] for g in result['groups'].values()], ['', 'Amy', ''])
        self.assertTrue(all(alone))

    def test_a_person_heard_as_two_voices_is_one_speaker(self):
        result, _ = self.label([(0, 'vin', 6), (1, 'amy', 5), (4, 'vin', 6)] * 5)
        self.assertEqual(result['lines'], ['A', 'B', 'A'] * 5)

    def test_two_people_with_names_are_not_joined_and_one_under_two_spellings_is(self):
        self.people['twin'] = self.unit(self.people['amy'] + 0.55 * self.unit(self.rng.normal(size=192)))
        far = 1 - float(self.people['amy'] @ self.people['twin'])
        self.assertTrue(speakers.ONE_HEARD > far)                            # nearer than two unnamed voices may be
        rows = lambda who: np.array([self.print_of(who, noise=0.05) for _ in range(9)])    # noqa: E731
        saved = speakers.ALIKE_MORE, speakers.ONE_VOICE
        speakers.ALIKE_MORE, speakers.ONE_VOICE = 0.03, far / 3
        try:
            result, _ = self.label([(0, 'amy', 6), (1, 'twin', 5)] * 6, {'Amy': rows('amy'), 'Tina': rows('twin')})
            self.assertEqual([g['name'] for g in result['groups'].values()], ['Amy', 'Tina'])
            result, _ = self.label([(0, 'amy', 6), (1, 'twin', 5)] * 6, {'王小美(Amy)': rows('amy'), '王小美': rows('twin')})
            self.assertEqual(len(result['groups']), 1)
        finally:
            speakers.ALIKE_MORE, speakers.ONE_VOICE = saved

    def test_two_voices_like_one_person_but_not_each_other_do_not_share_the_name(self):
        aside = self.unit(self.rng.normal(size=192))
        amy = self.people['amy']
        self.people['near'] = self.unit(amy + 0.3 * aside)
        self.people['other'] = self.unit(amy - 0.75 * aside)
        self.assertGreater(1 - float(self.people['near'] @ self.people['other']), speakers.ONE_HEARD)
        self.assertGreater(float(amy @ self.people['other']), speakers.ALIKE)
        kept = {'Amy': np.array([self.print_of('amy', noise=0.05) for _ in range(9)])}
        result, _ = self.label([(0, 'other', 6), (1, 'near', 5)] * 6, kept)
        self.assertEqual([g['name'] for g in result['groups'].values()], ['', 'Amy'])

    def test_with_a_guest_list_only_a_guest_is_named(self):
        self.people['double'] = self.unit(self.people['amy'] + 0.35 * self.unit(self.rng.normal(size=192)))
        kept = {'處長 Amy': np.array([self.print_of('amy') for _ in range(9)]),
                'Kai': np.array([self.print_of('double', noise=0.1) for _ in range(9)])}      # her lines, kept as Kai's
        V, ok, spans, active = self.meeting(*[(0, 'amy', 6), (1, 'vin', 5)] * 6)
        name = lambda *listed: speakers.label_heard(V, ok, spans, kept, active, listed)[0]['groups']['A']['name']    # noqa: E731
        self.assertEqual(name(), '')                                         # as like the one as the other
        self.assertEqual(name('王小美(Amy)', 'Vin'), '處長 Amy')
        del kept['處長 Amy']
        self.assertEqual(name(), 'Kai')
        self.assertEqual(name('王小美(Amy)', 'Vin'), '')

    def test_the_guest_list_is_the_calendar_events_unless_it_names_a_department(self):
        job = Path(tempfile.mkdtemp(prefix='job-'))
        google_setup.sender_name, saved = (lambda: '林大維 Vin'), google_setup.sender_name
        try:
            self.assertEqual(speakers.invited(job), [])
            write = lambda **e: (job / '行事曆.json').write_text(json.dumps(e, ensure_ascii=False), encoding='utf-8')    # noqa: E731
            amy, me = {'name': 'Amy', 'email': 'amy@example.com'}, {'name': '', 'email': 'vin@example.com', 'self': True}
            write(guests=[amy, me], host='Vin', participants=['Vin', '無'], departments=['無'])
            self.assertEqual(speakers.invited(job), ['Amy', 'Vin', '林大維 Vin'])
            write(guests=[amy, me], host='', participants=[], departments=[])       # the user is there, listed or not
            self.assertTrue(speakers.on_list('Vin', speakers.invited(job)))
            write(guests=[amy, {'name': '', 'email': 'kai@example.com'}], host='Vin', participants=[], departments=[])
            self.assertEqual(speakers.invited(job), [])
            write(guests=[], host='Vin', participants=['Amy'], departments=['企劃課'])
            self.assertEqual(speakers.invited(job), [])
            write(guests=[], host='Vin', participants=[], departments=[])
            self.assertEqual(speakers.invited(job), [])
            (job / '行事曆.json').write_text('[]')
            self.assertEqual(speakers.invited(job), [])
        finally:
            google_setup.sender_name = saved
            shutil.rmtree(job, ignore_errors=True)

    def test_a_voice_as_close_to_two_people_gets_no_name(self):
        kept = {'Amy': np.array([self.print_of('amy', 'kai') for _ in range(9)]),
                'Kai': np.array([self.print_of('amy', 'kai') for _ in range(9)])}
        result, _ = self.label([(0, 'amy', 6)] * 6, kept)
        self.assertEqual(result['groups']['A']['name'], '')

    def test_kept_prints_that_hold_a_colleague_too_still_find_their_person(self):
        rows = [self.print_of('amy') for _ in range(12)] + [self.print_of('vin') for _ in range(8)]
        self.assertGreater(float(speakers.typical(np.array(rows)) @ self.people['amy']),
                           float(self.unit(np.mean(rows, axis=0)) @ self.people['amy']))

    def test_a_moment_of_a_voice_joins_the_most_alike_speaker_and_teaches_nothing(self):
        result, alone = self.label([(0, 'vin', 6), (1, 'amy', 5)] * 6 + [(5, 'kai', 4), (6, 'kai', 0.8)])
        self.assertEqual(result['lines'][-1], result['lines'][-2])           # under a second: the line before it
        self.assertEqual(alone[-2:], [False, False])
        self.assertEqual(len(result['groups']), 2)

    def test_a_line_two_people_talk_in_is_not_a_sample_of_either(self):
        V, ok, spans, active = self.meeting(*[(0, 'vin', 6), (1, 'amy', 5)] * 6)
        active[0:300, 1] = True                                              # amy talks over half of the first line
        result, alone = speakers.label_heard(V, ok, spans, {}, active)
        self.assertEqual((result['lines'][0], alone[0], all(alone[1:])), ('A', False, True))
        self.assertNotEqual(result['groups']['A']['sample'][0], spans[0][0])

    def test_nobody_heard_goes_line_by_line_as_without_the_model(self):
        V, ok, spans, active = self.meeting(*[(0, 'vin', 6), (1, 'amy', 5)] * 6)
        result, alone = speakers.label_heard(V, ok, spans, {}, active[:0])
        self.assertEqual(result, speakers.label(V, ok, spans, {}))
        self.assertTrue(all(alone))                                          # so naming one still teaches the voice
        self.assertEqual(speakers.label_heard(V[:0], ok[:0], [], {}, active)[0], {'groups': {}, 'lines': [], 'fixed': {}})

    def test_naming_a_voice_keeps_only_the_lines_nobody_else_talks_in(self):
        job = Path(tempfile.mkdtemp(prefix='job-'))
        try:
            V, ok, spans, active = self.meeting(*[(0, 'vin', 6), (1, 'amy', 5)] * 6)
            active[0:300, 1] = True
            (job / 'job.json').write_text('{}')
            (job / '錄音.m4a').write_bytes(b'')
            (job / '逐字稿.txt').write_text(''.join(f'[{int(a) // 60:02d}:{int(a) % 60:02d}] 話\n' for a, _ in spans), encoding='utf-8')
            (job / '逐字稿.json').write_text(json.dumps({'lines': spans}), encoding='utf-8')
            np.savez(turns.beside(job / '逐字稿.txt'), active=active)
            saved, speakers.prints = speakers.prints, lambda *a, **k: (V, ok)
            try:
                result = speakers.run(job)
            finally:
                speakers.prints = saved
            self.assertEqual(result['lines'], ['A', 'B'] * 6)
            speakers.set_name(job, 'A', 'Vin')
            rows, tags = speakers._rows(speakers._index()['Vin'])
            self.assertEqual(sorted(tags), sorted(f'{job.name}:{i}' for i in range(2, 12, 2)))
        finally:
            shutil.rmtree(job, ignore_errors=True)


class Beside(unittest.TestCase):
    """transcribe.py runs turns.py beside the recogniser, and does without it when it is missing or fails."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix='beside-'))
        self.out = self.home / '逐字稿.txt'
        self.saved = turns.here

    def tearDown(self):
        turns.here = self.saved
        shutil.rmtree(self.home, ignore_errors=True)

    def test_without_the_model_an_older_hearing_is_not_used(self):
        turns.here = lambda: False
        np.savez(turns.beside(self.out), active=heard(5, (0, 0, 5)))
        job = transcribe.hear_voices(self.home / 'a.m4a', self.out)
        self.assertIsNone(job)
        self.assertIsNone(transcribe.heard_voices(job, self.out, 5))
        self.assertFalse(turns.beside(self.out).exists())

    def test_a_failure_leaves_the_lines_uncut(self):
        turns.here = lambda: True                                            # but turns.py, on its own, finds no model
        job = transcribe.hear_voices(self.home / 'missing.m4a', self.out)
        lines = [timed('這個下週可以給嗎可以我禮拜三給你', 0, 0.25)]
        self.assertEqual(transcribe.by_voice(lines, job, self.out, 5), (lines, 0))
        self.assertNotEqual(job.returncode, 0)

    def test_the_transcriber_never_loads_the_package_itself(self):
        turns.here = lambda: True
        turns.available, saved = (lambda: self.fail('loaded in the transcriber')), turns.available
        try:
            transcribe.hear_voices(self.home / 'missing.m4a', self.out).communicate()
        finally:
            turns.available = saved

    def test_a_stuck_hearing_is_stopped(self):
        job = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], stdout=subprocess.PIPE, text=True)
        with self.assertRaisesRegex(RuntimeError, 'timed out'):
            transcribe.heard_voices(job, self.out, 5, wait=0.2)
        self.assertIsNotNone(job.returncode)

    def test_half_of_a_stuck_line_does_not_get_through(self):
        np.savez(turns.beside(self.out), active=heard(20, (0, 0, 9), (1, 9, 20)))
        job = subprocess.Popen([sys.executable, '-c', ''], stdout=subprocess.PIPE, text=True)
        lines = [timed('教' * 30, 0, 0.66), timed('好的' * 14, 0, 0.7)]
        self.assertEqual(transcribe.by_voice(lines, job, self.out, 20), ([], 0))

    def test_a_broken_file_counts_as_none(self):
        turns.beside(self.out).write_bytes(b'PK not a zip')
        self.assertIsNone(turns.load(turns.beside(self.out)))
        np.savez(turns.beside(self.out), active=np.zeros((5, 3), dtype=bool))
        self.assertIsNone(turns.load(turns.beside(self.out)))


if __name__ == '__main__':
    unittest.main()
