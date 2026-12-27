"""Who said each line of a transcript, told apart by voice, on this Mac.

Usage:
  speakers.py <job folder>                         after transcribe.py: 講者.json and 聲紋.npz in the job
  speakers.py <job folder> --name <group> <name> [line]
                                                   the user named a voice (every line of the group, or one line)

With turns.py's model, that hearing of the recording tells the voices apart and has the lines cut where the voice
changes (label_heard): a voice takes a kept person's name when all it said is like them and clearly less like anyone
else (and is on the calendar event's list, when it has one), and naming it later keeps prints only of the lines it holds alone ("alone"). Without the model, and for meetings
transcribed before it, the lines are told apart one by one, as follows (label).

Each transcript line gets a voice print (3D-Speaker CAM++, through sherpa-onnx) from the stretch of audio
transcribe.py noted for it in 逐字稿.json. Lines that sound like someone the user named before take that name;
the rest are grouped by how alike they sound into 講者 A, 講者 B, ... (no head count needed). A group that is
that person's own voice again joins them; a new voice needs 20 seconds of lines of 3 seconds or more, since the
prints of 嗯 and 對 are noise; and a known voice heard in under 20 seconds of lines is not counted as there. Voices
that end up sounding the same are one person and are joined (one_voice). Naming a group keeps a few of its prints in
$MINUTES_HOME/voices/, so the next meeting knows that voice. Nothing leaves the Mac.

Files:
  <job>/講者.json   {"groups": {"A": {"name", "known", "seconds", "sample": [start, end]}},
                     "lines": ["A", "B", ...] (one per transcript line), "fixed": {"12": "Alex"}}
  <job>/聲紋.npz    the line prints (V: n x 192, ok: which lines have one, alone: which hold one voice)
  $MINUTES_HOME/voices/index.json + <file>.npy   the prints kept for each named person
The print model (about 28 MB) is downloaded once by recorder/install.sh into $MINUTES_HOME/models/.
"""
from __future__ import annotations

import bisect
import difflib
import hashlib
import itertools
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from google_setup import CONFIG  # noqa: E402
from i18n import t  # noqa: E402
from strings import EN, ZH  # noqa: E402

MODEL = CONFIG / 'models' / 'campplus.onnx'
VOICES = CONFIG / 'voices'
LINE = re.compile(r'\[(?:(\d+):)?(\d+):(\d{2})\]\s*(.*)')
GROUP_APART = 0.4          # cosine distance: two groups closer than this are one voice (tuned on a 3-person meeting)
KNOWN = 0.5                # a line this close to a named person's prints is that person
MARGIN = 0.05              # ... and clearly closer to that person than to anyone else named
MIN_GROUP = 20.0           # seconds of talk before a voice becomes 講者 X; smaller ones join the nearest voice
LONG_LINE = 3.0            # ... counted, for a new voice, from lines at least this long: the prints of 嗯 / 對 / 好 are
                           # noise, and a group made of them is no one (seven meetings of 2026-10: every such group
                           # was removed). A known voice needs MIN_GROUP of lines of 1.5 s or more (the grouping's pool)
SAME_VOICE = 0.25          # cosine distance: a group of unnamed lines this close to a named person's voice at this
                           # meeting is that person again (their short lines missed KNOWN; measured 0.01 to 0.16 on
                           # seven meetings, while two different people were never under 0.33)
SAME_MARGIN = 0.1          # ... and this much closer to them than to any other named person
ONE_VOICE = 0.15           # cosine distance: two voices of one meeting this close are one person, whatever names they
                           # got (54 meetings to 2026-12-23: one person split in two was 0.02 to 0.15 apart, the
                           # closest two people the user had named 0.24)
NAME_SHARE = 0.25          # ... and a name found on less than this share of the joined voice does not name it
KEEP = 300                 # prints kept per person, newest first
# With turns.py's hearing of the recording (label_heard) a voice is judged by all it said, not line by line. On 20
# meetings to 2026-12-23 a voice was 0.6 to 0.9 alike with its own person's kept prints:
ALIKE = 0.6                # this alike (cosine) with a person's kept voice, the voice is theirs
ALIKE_MORE = 0.1           # ... and this much more than with any other person
ONE_HEARD = 0.25           # cosine distance: two voices this close are one person the model heard as two
ALONE = 0.8                # a line is one person's when its voice had this share of all the talk in it
RATE = 16000               # samples a second, the recording's own (live_transcribe.py reads it the same way)


def lines_of(job: Path) -> list[tuple[float, float]]:
    """Each transcript line's (start, end) in seconds: from 逐字稿.json, or the next line's start."""
    starts = []
    for line in (job / '逐字稿.txt').read_text(encoding='utf-8').splitlines():
        m = LINE.match(line)
        if m:
            starts.append(int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3)))
    try:
        spans = json.loads((job / '逐字稿.json').read_text(encoding='utf-8'))['lines']
        if len(spans) == len(starts):
            return [(float(a), float(b)) for a, b in spans]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return [(s, starts[i + 1] if i + 1 < len(starts) else s + 5) for i, s in enumerate(starts)]


def extractor(rate: int = RATE, threads: int = 8):
    """The voice model, as (embed: samples -> print, the print's length). During a recording live_transcribe.py
    asks for fewer threads, so the call on the same Mac keeps its share."""
    import sherpa_onnx
    ex = sherpa_onnx.SpeakerEmbeddingExtractor(
        sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(MODEL), num_threads=threads))

    def embed(samples):
        s = ex.create_stream()
        s.accept_waveform(rate, samples)
        s.input_finished()
        return ex.compute(s)
    return embed, ex.dim


def window(a: float, b: float, rate: int = RATE) -> tuple[int, int] | None:
    """The samples a line's print is made from, or None when the line is too short for one."""
    if b - a < 0.6:
        return None
    if b - a > 20:                                   # a long line: its middle 20 seconds are enough
        a, b = (a + b) / 2 - 10, (a + b) / 2 + 10
    return int(a * rate), int(b * rate)


def one_print(embed, samples, dim: int):
    import numpy as np
    v = np.array(embed(samples), dtype=np.float32)
    n = np.linalg.norm(v)
    return (v / n, True) if n > 0 else (np.zeros(dim, dtype=np.float32), False)


def key(a: float, b: float) -> tuple[float, float]:
    """A line's span as transcribe.py writes it into the transcript's JSON (assemble), so a print made during
    the recording finds its line."""
    return round(float(a), 2), round(float(b), 2)


def prints(audio: Path, spans: list, known: dict | None = None, model=None) -> tuple:
    """Every line's print. known: prints made during the recording (piece_prints), by key(span); those lines are
    not made again, and the audio is not read when none is left. model: (embed, dim) in place of the voice model."""
    import numpy as np
    known = known or {}
    have = [known.get(key(a, b)) for a, b in spans]
    if model is None and spans and all(have) and len({len(g[0]) for g in have}) == 1:
        model = (None, len(have[0][0]))              # every line was printed during the recording: no model needed
    embed, dim = model or extractor()
    V = np.zeros((len(spans), dim), dtype=np.float32)
    ok = np.zeros(len(spans), dtype=bool)
    todo = []
    for i, got in enumerate(have):
        if got is not None and len(got[0]) == dim:   # a print of another model's length is made again
            V[i], ok[i] = got
        else:
            todo.append(i)
    if not todo:
        return V, ok
    import soundfile as sf
    wav = Path(tempfile.mkdtemp()) / 'a.wav'
    subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'LEI16@16000', '-c', '1', str(audio), str(wav)],
                   check=True, capture_output=True)
    x, rate = sf.read(str(wav), dtype='float32')
    wav.unlink(missing_ok=True)
    for i in todo:
        w = window(*spans[i], rate)
        if w:
            V[i], ok[i] = one_print(embed, x[w[0]:w[1]], dim)
    return V, ok


def piece_prints(samples, start: float, spans: list, model) -> tuple:
    """The prints of one piece's lines, made during the recording (live_transcribe.py), so that after Stop only
    the last piece's lines are left to do. samples: the piece's audio from second `start` of the recording, as
    16 kHz floats read straight from the recording's CAF file, which is what prints() reads after Stop too (the
    audio becomes AAC only once the voices are told apart). A line whose stretch runs past the piece is left out:
    prints() makes it from the whole recording. -> (S: the lines' key spans, V, ok), for the piece's .npz"""
    import numpy as np
    embed, dim = model
    base = round(start * RATE)                       # the piece's first sample in the recording, as Runner.read cuts it
    S, V, ok = [], [], []
    for a, b in spans:
        a, b = key(a, b)
        w = window(a, b)
        if w is None:
            v, good = np.zeros(dim, dtype=np.float32), False
        elif w[0] < base or w[1] > base + len(samples):
            continue
        else:
            v, good = one_print(embed, samples[w[0] - base:w[1] - base], dim)
        S.append((a, b))
        V.append(v)
        ok.append(good)
    return (np.array(S, dtype=np.float64).reshape(-1, 2), np.array(V, dtype=np.float32).reshape(-1, dim),
            np.array(ok, dtype=bool))


def made_live(job: Path) -> dict:
    """The prints live_transcribe.py made during the recording (0001.npz, ... beside its pieces), by key(span)."""
    import numpy as np
    from live_transcribe import PIECES
    out = {}
    for path in sorted((job / PIECES).glob('[0-9]*.npz')):
        try:
            with np.load(path) as d:
                for (a, b), v, good in zip(d['S'], d['V'], d['ok']):
                    out[key(a, b)] = (v, bool(good))
        except Exception:                           # noqa: BLE001  a broken file (zip, EOF, ...): those lines are made again
            continue
    return out


# --- people the user named ---------------------------------------------------------------------

def _index() -> dict:
    try:
        return json.loads((VOICES / 'index.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _rows(file: str):
    """A person's kept prints and, for each, the meeting line it came from ("<job>:<line>")."""
    import numpy as np
    try:
        return np.load(VOICES / file), json.loads((VOICES / (file[:-4] + '.json')).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None, []


def remember(name: str, rows, tags: list[str], replace_job: str = ''):
    """Keep these prints for `name`, newest first. replace_job: what that meeting taught about `name` before
    is replaced by these (naming the same voice again)."""
    import numpy as np
    VOICES.mkdir(parents=True, exist_ok=True)
    index = _index()
    file = index.get(name) or hashlib.sha1(name.encode()).hexdigest()[:12] + '.npy'
    old, old_tags = _rows(file)
    if old is None:
        old, old_tags = np.zeros((0, rows.shape[1]), dtype=np.float32), []
    drop = set(tags)
    keep = [i for i, t in enumerate(old_tags)
            if t not in drop and not (replace_job and t.startswith(replace_job + ':'))]
    np.save(VOICES / file, np.concatenate([rows, old[keep]])[:KEEP].astype(np.float32))
    (VOICES / (file[:-4] + '.json')).write_text(json.dumps((list(tags) + [old_tags[i] for i in keep])[:KEEP]),
                                                 encoding='utf-8')
    index[name] = file
    (VOICES / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding='utf-8')


def forget(name: str, tags: list[str] = (), job: str = ''):
    """Take back prints of `name`: these lines ("<job>:<line>"), or everything one meeting taught."""
    import numpy as np
    file = _index().get(name)
    if not file:
        return
    rows, old_tags = _rows(file)
    if rows is None:
        return
    drop = set(tags)
    keep = [i for i, t in enumerate(old_tags) if t not in drop and not (job and t.startswith(job + ':'))]
    np.save(VOICES / file, rows[keep] if len(keep) else np.zeros((0, rows.shape[1]), dtype=np.float32))
    (VOICES / (file[:-4] + '.json')).write_text(json.dumps([old_tags[i] for i in keep]), encoding='utf-8')


def known_names() -> list[str]:
    """The people whose voices are kept, for the names the window suggests."""
    return list(_index())


def library() -> dict:
    """Every named person's kept prints."""
    out = {}
    for name, file in _index().items():
        rows, _ = _rows(file)
        if rows is not None and len(rows):
            out[name] = rows
    return out


def closeness(v, rows) -> float:
    """How much a print sounds like a person: the mean of its five best matches among their prints."""
    import numpy as np
    s = np.sort(rows @ v)[::-1]
    return float(s[:5].mean()) if len(s) else -1.0


# --- one meeting -------------------------------------------------------------------------------

def group(V, idx: list, dur) -> list[list[int]]:
    """Average-linkage grouping of the lines in idx, weighted by line length, until the closest two groups
    are GROUP_APART apart."""
    import numpy as np
    groups = [[i] for i in idx]
    sums = [V[i] * dur[i] for i in idx]
    while len(groups) > 1:
        C = np.array([s / np.linalg.norm(s) for s in sums])
        S = C @ C.T
        np.fill_diagonal(S, -9)
        a, b = np.unravel_index(int(np.argmax(S)), S.shape)
        if 1 - S[a, b] > GROUP_APART:
            break
        groups[a] += groups[b]
        sums[a] = sums[a] + sums[b]
        del groups[b], sums[b]
    return groups


def one_voice(V, ok, dur, who: list[str], people: dict) -> tuple[list[str], dict]:
    """The voices of a meeting that are one person, joined: (each line's voice, {voice: name, '' for none}).

    A person kept under two spellings of their name, or whose kept prints hold a colleague's lines too, comes out
    of the matching in parts: some lines under one name, some under the other, and the lines in between, close to
    both, under none. The parts sound the same, so they are joined closest first; two names that sound further apart
    than that are two people, and a voice halfway between them does not make them one. The joined voice keeps a
    name only when that name had a fair share of it and the whole voice is nearer to it than to anyone else: a
    wrong name on a few minutes must not name an hour."""
    import numpy as np
    from briefs import same_name
    lines = {}                                        # the prints of the short lines are noise: left out, as in group()
    for i, k in enumerate(who):
        if ok[i] and dur[i] >= 1.5:
            lines.setdefault(k, []).append(i)
    parts = [[k] for k in lines]
    sums = [sum(V[i] * dur[i] for i in lines[k]) for k in lines]
    alone = {k: s / np.linalg.norm(s) for k, s in zip(lines, sums)}

    def two_people(a: list, b: list) -> bool:
        return any(j.startswith('P:') and k.startswith('P:') and not same_name(j[2:], k[2:])
                   and 1 - alone[j] @ alone[k] > ONE_VOICE for j in a for k in b)

    while len(parts) > 1:
        C = np.array([s / np.linalg.norm(s) for s in sums])
        S = C @ C.T
        for a in range(len(parts)):
            S[a, a] = -9
            for b in range(a):
                if two_people(parts[a], parts[b]):
                    S[a, b] = S[b, a] = -9
        a, b = sorted(np.unravel_index(int(np.argmax(S)), S.shape))
        if 1 - S[a, b] > ONE_VOICE:
            break
        parts[a] += parts[b]
        sums[a] = sums[a] + sums[b]
        del parts[b], sums[b]
    talk = {}
    for i, k in enumerate(who):
        talk[k] = talk.get(k, 0.0) + dur[i]
    names = {k: k[2:] if k.startswith('P:') else '' for k in talk}
    into = {k: k for k in talk}
    for part in parts:
        if len(part) == 1:
            continue
        found = {}                                    # name -> seconds, two spellings of one person counted together
        for k in sorted((k for k in part if names[k]), key=lambda k: -talk[k]):
            n = next((n for n in found if same_name(n, names[k])), names[k])
            found[n] = found.get(n, 0.0) + talk[k]
        total, name = sum(talk[k] for k in part), ''
        if any(s >= NAME_SHARE * total for s in found.values()):
            mine = [i for k in part for i in lines[k]]
            near = {n: float(np.mean([closeness(V[i], rows) for i in mine])) for n, rows in people.items()}
            best = max(near, key=near.get)
            name = next((n for n, s in found.items() if s >= NAME_SHARE * total and same_name(n, best)), '')
        for k in part:
            into[k] = part[0]
        names[part[0]] = name
    return [into[k] for k in who], {k: names[k] for k in dict.fromkeys(into.values())}


def label(V, ok, spans, people: dict) -> dict:
    """Every line's voice: a named person when it clearly sounds like one, else a group of alike lines."""
    import numpy as np
    dur = np.array([b - a for a, b in spans])
    names = list(people)
    who = [''] * len(spans)
    for i in range(len(spans)):
        if not ok[i] or not names:
            continue
        scores = sorted(((closeness(V[i], people[n]), n) for n in names), reverse=True)
        if scores[0][0] >= KNOWN and (len(scores) == 1 or scores[0][0] - scores[1][0] >= MARGIN):
            who[i] = 'P:' + scores[0][1]
    def talk(idx, at_least: float) -> float:
        return sum(dur[i] for i in idx if dur[i] >= at_least)

    voices = {}                                       # key -> centroid
    for n in names:
        mine = [i for i in range(len(spans)) if who[i] == 'P:' + n]
        if not mine:
            continue
        if talk(mine, 1.5) < MIN_GROUP:               # a few short lines that sound like someone: not them, this time
            for i in mine:
                who[i] = ''
            continue
        c = sum(V[i] * dur[i] for i in mine)
        voices['P:' + n] = c / np.linalg.norm(c)
    named = list(voices)
    unknown = [i for i in range(len(spans)) if ok[i] and not who[i] and dur[i] >= 1.5]
    groups, left = group(V, unknown, dur), []
    for g in groups:
        c = sum(V[i] * dur[i] for i in g)
        c = c / np.linalg.norm(c)
        near = sorted((1 - float(voices[k] @ c), k) for k in named)
        if near and near[0][0] <= SAME_VOICE and (len(near) == 1 or near[1][0] - near[0][0] >= SAME_MARGIN):
            for i in g:                               # the named person's own voice, cut off by their short lines
                who[i] = near[0][1]
        elif talk(g, LONG_LINE) >= MIN_GROUP:
            key = f'G{len(voices)}'
            voices[key] = c
            for i in g:
                who[i] = key
        else:
            left.append((g, c))
    if not voices:                                    # nobody said three seconds in a row: the long groups still count
        for g, c in left:
            if talk(g, 0) >= MIN_GROUP:
                key = f'G{len(voices)}'
                voices[key] = c
                for i in g:
                    who[i] = key
    if not voices:
        return {'groups': {}, 'lines': [''] * len(spans), 'fixed': {}}
    keys = list(voices)
    C = np.array([voices[k] for k in keys])
    for i in range(len(spans)):                       # short lines and small groups: the nearest voice
        if not who[i] or who[i] not in voices:
            if ok[i]:
                who[i] = keys[int(np.argmax(C @ V[i]))]
    for i in range(len(spans)):                       # lines too short for a print: the line before them
        if not who[i]:
            j = next((k for k in range(i - 1, -1, -1) if who[k]), None)
            if j is None:
                j = next((k for k in range(i + 1, len(spans)) if who[k]), None)
            who[i] = who[j] if j is not None else keys[0]
    who, names = one_voice(V, ok, dur, who, people)
    return lettered(who, {k: names[k] for k in keys if k in names}, spans)


def lettered(who: list, names: dict, spans, clear=None) -> dict:
    """The voices as 講者.json keeps them, A the one who talked most. clear: the lines that hold one person."""
    long = [b - a for a, b in spans]
    mine = {k: [i for i, w in enumerate(who) if w == k] for k in names}
    order = sorted((k for k in names if mine[k]), key=lambda k: -sum(long[i] for i in mine[k]))
    letter = {k: chr(ord('A') + n) for n, k in enumerate(order)}
    groups = {}
    for k in order:
        fit = [i for i in mine[k] if clear and clear[i]] or mine[k]
        best = max(fit, key=lambda i: (long[i] if long[i] <= 20 else 0, -i))    # a clear stretch to listen to
        groups[letter[k]] = {'name': names[k], 'known': bool(names[k]), 'seconds': round(sum(long[i] for i in mine[k])),
                             'sample': [spans[best][0], spans[best][1]]}
    return {'groups': groups, 'lines': [letter[k] for k in who], 'fixed': {}}


# --- one meeting, with turns.py's hearing of it ------------------------------------------------

def typical(rows):
    """One print for a person: the middle of the more alike half of their kept prints. Lines that held two people
    got into the kept prints before the lines were cut by voice; those are the odd ones out."""
    import numpy as np
    unit = lambda v: v / max(float(np.linalg.norm(v)), 1e-9)    # noqa: E731
    near = rows @ unit(rows.mean(0))
    return unit(rows[near >= np.median(near)].mean(0))


def lines_heard(active, spans) -> tuple[list[int], list[float]]:
    """Each line's voice as turns.py heard it (-1: none), and that voice's share of all the talk in the line."""
    from turns import FRAME
    who, share = [], []
    for a, b in spans:
        first = round(a / FRAME)
        talk = active[first:max(round(b / FRAME), first + 1)].sum(0)
        who.append(int(talk.argmax()) if talk.any() else -1)
        share.append(float(talk.max() / talk.sum()) if talk.any() else 0.0)
    return who, share


def invited(job: Path) -> list[str]:
    """Everyone the calendar event lists, and the user, or [] when that is not everyone: nobody else is listed, a guest has
    only an address, or it names a department (whose people it leaves out)."""
    from google_setup import sender_name
    from workspace import NO_VALUE
    me = sender_name()
    try:
        event = json.loads((job / '行事曆.json').read_text(encoding='utf-8'))
        guests = [g.get('name') for g in event.get('guests') or [] if not g.get('self')]
        names = [*guests, event.get('host'), *(event.get('participants') or [])]
        names = list(dict.fromkeys(n.strip() for n in names if isinstance(n, str) and n.strip() and not NO_VALUE.fullmatch(n.strip())))
        whole = all(guests) and all(NO_VALUE.fullmatch(d.strip()) for d in event.get('departments') or [])
    except (OSError, ValueError, AttributeError, TypeError):
        return []
    return [*names, me] if me and whole and any(not on_list(n, [me]) for n in names) else []


def on_list(name: str, names: list[str]) -> bool:
    """Whether a kept person is on the event's list, also when kept with a title: 處長 Amy is 王小美(Amy)."""
    from briefs import same_name
    words = lambda n: set(re.findall(r'[a-z]{3,}', n.lower()))    # noqa: E731
    return any(same_name(name, n) or words(name) & words(n) for n in names)


def label_heard(V, ok, spans, people: dict, active, listed: list[str] = ()) -> tuple[dict, list[bool]]:
    """Every line's voice, from turns.py's hearing of the recording: (as label() returns it, which lines hold that
    voice alone). The model tells the voices apart; the prints say who each one is, and join a person the model
    heard as two. With the event's list, a voice most like someone not on it gets no name: it can be a colleague
    whose lines were kept under that name."""
    import numpy as np
    from briefs import same_name
    dur = [b - a for a, b in spans]
    who, share = lines_heard(active, spans)
    alone = [bool(ok[i]) and dur[i] >= 1.5 and share[i] >= ALONE for i in range(len(spans))]
    talk, total = {}, {}                             # per voice: its seconds, and its prints added up
    for i, k in enumerate(who):
        if k >= 0:
            talk[k] = talk.get(k, 0.0) + dur[i]
            if alone[i]:
                total[k] = total.get(k, 0) + V[i] * dur[i]

    def middle(ks):
        c = sum(total[k] for k in ks)
        return c / max(float(np.linalg.norm(c)), 1e-9)

    known = {n: typical(rows) for n, rows in people.items()}
    names = {}
    for k in total:
        near = sorted(((float(middle([k]) @ c), n) for n, c in known.items()), reverse=True)
        if talk[k] < MIN_GROUP or not near:
            continue
        if listed and not on_list(near[0][1], listed):
            continue
        other = max((x for x, n in near if not same_name(n, near[0][1]) and (not listed or on_list(n, listed))), default=-1.0)
        if near[0][0] >= ALIKE and near[0][0] - other >= ALIKE_MORE:
            names[k] = near[0][1]
    called = lambda p: next((names[k] for k in p if k in names), '')    # noqa: E731
    like = lambda k: float(middle([k]) @ known[names[k]])    # noqa: E731
    for k in sorted(names, key=like):                # two voices like one person but not like each other: the closer one's
        if any(q != k and same_name(names[q], names[k]) and like(q) >= like(k)
               and 1 - float(middle([q]) @ middle([k])) > ONE_HEARD for q in names):
            names.pop(k)
    parts = []                                       # voices that are one person, who talked most first
    for k in sorted(total, key=lambda k: -talk[k]):
        same = next((p for p in parts if k in names and called(p) and same_name(called(p), names[k])), None)
        if same:
            same.append(k)
        else:
            parts.append([k])
    while len(parts) > 1:
        near = []
        for i, a in enumerate(parts):
            for j, b in enumerate(parts[:i]):
                d = 1 - float(middle(a) @ middle(b))
                if d <= (ONE_VOICE if called(a) and called(b) else ONE_HEARD):
                    near.append((d, i, j))
        if not near:
            break
        _, i, j = min(near)
        parts[j] += parts.pop(i)
    seconds = lambda p: sum(talk[k] for k in p)    # noqa: E731
    whole = [p for p in parts if seconds(p) >= MIN_GROUP] or sorted(parts, key=seconds)[-1:]
    if not whole:                                    # nobody said a second and a half alone: left to label()
        return label(V, ok, spans, people), [bool(good) for good in ok]
    into = {k: p[0] for p in whole for k in p}
    keys = [into.get(k) for k in who]
    alone = [good and key is not None for good, key in zip(alone, keys)]    # the lines placed below are guesses
    C = np.array([middle(p) for p in whole])
    for i in range(len(spans)):                      # a voice heard for a moment, or none heard: the most alike one
        if keys[i] is None and ok[i] and dur[i] >= 1.5:
            keys[i] = whole[int(np.argmax(C @ V[i]))][0]
    for i in range(len(spans)):                      # too short to tell: the line before
        if keys[i] is None:
            keys[i] = next(k for k in [*keys[:i][::-1], *keys[i:], whole[0][0]] if k is not None)
    return lettered(keys, {p[0]: called(p) for p in whole}, spans, alone), alone


def run(job: Path) -> dict:
    import numpy as np
    import turns
    meta = json.loads((job / 'job.json').read_text(encoding='utf-8'))
    audio = job / (meta.get('audio') or '錄音.m4a')
    spans = lines_of(job)
    if not spans or not audio.exists():
        raise SystemExit(t('speakers_no_input'))
    known = made_live(job)
    V, ok = prints(audio, spans, known)
    active = turns.load(turns.beside(job / '逐字稿.txt'))
    if active is None:                               # no model for it, or it failed: told apart line by line
        result = label(V, ok, spans, library())
        np.savez(job / '聲紋.npz', V=V, ok=ok)
    else:
        result, alone = label_heard(V, ok, spans, library(), active, invited(job))
        np.savez(job / '聲紋.npz', V=V, ok=ok, alone=np.array(alone, dtype=bool))
    (job / '講者.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return {**result, 'made_live': sum(1 for a, b in spans if key(a, b) in known)}


def load(job: Path) -> dict:
    try:
        data = json.loads((job / '講者.json').read_text(encoding='utf-8'))
        return data if isinstance(data, dict) and data.get('groups') else {}
    except (OSError, ValueError):
        return {}


UNNAMED = (ZH['speaker'], EN['speaker'])    # a voice without a name: 講者 A in Chinese, Speaker A in English


def name_of(data: dict, i: int, word: str = ZH['speaker']) -> str:
    """The name, or 講者 X (`word` X), of transcript line i."""
    fixed = (data.get('fixed') or {}).get(str(i))
    if fixed:
        return fixed
    lines = data.get('lines') or []
    g = lines[i] if i < len(lines) else ''
    info = (data.get('groups') or {}).get(g) or {}
    if info.get('off'):                              # a voice taken off: the line has no speaker
        return ''
    return info.get('name') or (f'{word} {g}' if g else '')


def set_name(job: Path, group_key: str, name: str, line: int | None = None) -> dict:
    """The user named a voice: every line of a group, or one line. Keeps the prints for the next meeting."""
    import numpy as np
    data = load(job)
    name = name.strip()[:30]
    if not data or not name:
        raise SystemExit(t('speakers_none'))
    try:
        saved = np.load(job / '聲紋.npz')
        V, ok = saved['V'], saved['ok']
        if 'alone' in saved.files:                   # a line someone else talks in too does not teach a voice
            ok = ok & saved['alone']
    except (OSError, ValueError, KeyError):
        V = ok = None
    spans = lines_of(job)

    def usable(i):
        return V is not None and i < len(ok) and bool(ok[i]) and spans[i][1] - spans[i][0] >= 1.5

    fixed = data.setdefault('fixed', {})
    if line is None:
        g = (data.get('groups') or {}).get(group_key)
        if g is None:
            raise SystemExit(t('speaker_missing'))
        before = g.get('name') or ''
        if before and before != name:
            forget(before, job=job.name)
        g['name'], g['known'] = name, True
        mine = [i for i, k in enumerate(data['lines']) if k == group_key and str(i) not in fixed and usable(i)][:60]
        if mine:
            remember(name, np.array([V[i] for i in mine]), [f'{job.name}:{i}' for i in mine], replace_job=job.name)
    else:
        if not 0 <= line < len(data.get('lines') or []):
            raise SystemExit(t('line_missing'))
        before = name_of(data, line)
        if before and before != name and not before.startswith(tuple(w + ' ' for w in UNNAMED)):
            forget(before, [f'{job.name}:{line}'])
        fixed[str(line)] = name
        if usable(line):
            remember(name, np.array([V[line]]), [f'{job.name}:{line}'])
    (job / '講者.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    return data


# 「講者 B 負責文章，可能是 Nina」: what the minutes AI guessed about a voice (shown under 人員 in the window)
SPEAKER_GUESS = re.compile(r'^\s*(?:講者|Speaker)\s*((?-i:[A-Z]))(?![A-Za-z])\s*(.*?)\s*(?:推測是|推測為|應該是|可能是|is probably|'
                           r'is likely|probably|may be)\s*[「“"]?([^「」“”"，。,;；]+?)[」”"]?[。.]?\s*$', re.I)
NOT_A_NAME = re.compile(r'或|與|和|同一|講者|主持|與會|\b(?:and|or|same|host|speaker)\b', re.I)
NOT_A_ROLE = re.compile(r'從|根據|聽|看|依|\b(?:from|based|judging)\b', re.I)


def guessed(check) -> dict:
    """{voice letter: name} from the minutes AI's 待確認 lines; one name per voice, the first guess."""
    found = {}
    for raw in check or []:
        text = raw.get('text', '') if isinstance(raw, dict) else str(raw)
        m = SPEAKER_GUESS.match(text)
        name = m.group(3).strip() if m else ''
        if m and 0 < len(name) <= 30 and not NOT_A_NAME.search(name):
            found.setdefault(m.group(1), name)
    return found


def letter(group_key: str) -> re.Pattern:
    """講者 B / Speaker B in the minutes, not 講者 BC."""
    return re.compile(rf'(?:講者\s*{group_key}|Speaker\s+{group_key})(?![A-Za-z0-9])')


# Where each voice's name was written into the minutes, as the few characters around it (人員.json "spots"), so a
# later name for that voice changes only those places: not the same name said about someone else, not 陳怡君 when
# the voice was 怡君. Edits elsewhere in the minutes don't move them. A voice without spots, or with an empty list
# (v0.4.44 wrote those), has places nobody knows of; null: the user picked its name, and it stands nowhere.
SPOT = 10


def _people_file(job: Path) -> dict:
    try:
        data = json.loads((job / '人員.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = {}
    return data if isinstance(data, dict) else {}


def _spot(md: str, at: int, size: int) -> list:
    """What stands around a name: more of it when the same stands around that name elsewhere."""
    for n in range(SPOT, 5 * SPOT + 1, SPOT):
        pair = [md[max(0, at - n):at], md[at + size:at + size + n]]
        if md.count(pair[0] + md[at:at + size] + pair[1]) == 1:
            break
    return pair


def _found(md: str, name: str, spots) -> list[int]:
    """Where `name` stands at one of its spots now."""
    at = set()
    for pair in spots or []:
        if not (isinstance(pair, list) and len(pair) == 2 and name):
            continue
        whole, start = pair[0] + name + pair[1], 0
        while (i := md.find(whole, start)) >= 0:
            at.add(i + len(pair[0]))
            start = i + 1
    return sorted(at)


def _whole_name(md: str, name: str, others=()) -> list[int]:
    """Every place `name` is written as a name of its own: a Latin name as a whole word (Vin, not Vinston), a
    Chinese one not inside a longer name the meeting knows (怡君, not the one in 陳怡君)."""
    if re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", name):
        return [m.start() for m in re.finditer(rf'(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])', md)]
    longer = [o for o in others if o != name and name in o]
    at = []
    for m in re.finditer(re.escape(name), md):
        inside = any(md[m.start() - k:m.start() - k + len(o)] == o
                     for o in longer for k in range(len(o) - len(name) + 1) if o[k:k + len(name)] == name and m.start() >= k)
        if not inside:
            at.append(m.start())
    return at


ATTENDEES = re.compile(r'^[ \t]*(?:[*+-][ \t]+)?(?:\*\*)?(?:與會人員|出席人員|Attendees)[ \t]*(?:\*\*)?[ \t]*[：:]'
                       r'[ \t]*(?:\*\*)?[ \t]*(?P<names>[^\n]*)$', re.M | re.I)   # one line, and **與會人員：** kept


def _in_text(md: str, name: str, others=()) -> list[int]:
    """_whole_name(), but not on the line that says who was there: the meeting's list writes that one."""
    there = ATTENDEES.search(md)
    return [i for i in _whole_name(md, name, others) if not there or not there.start() <= i < there.end()]


def own_places(md: str, group_key: str, name: str, names: dict, spots: dict, others=()) -> list[int]:
    """Where a voice's own name stands in the minutes: at its spots. When those are not known (the AI wrote the name
    itself: a voice Vinutes knew, a guess; or older minutes) wherever the name stands as a name of its own, unless
    another voice goes by it too. Once the user picked the name they are known, if only to be none: picked by mistake,
    the lines about that person stay theirs."""
    at = _found(md, name, spots.get(group_key))
    if not at and spots.get(group_key, []) == [] and name not in [n for g, n in names.items() if g != group_key]:
        at = _in_text(md, name, others)
    return at


def name_voice(job: Path, md: str, group_key: str, before: str, after: str, others=(), guess: bool = False,
               off: dict | None = None) -> str:
    """The minutes with a voice called `after` where it was 講者 X or `before`; remembered in 人員.json. Only the
    voice's own places change: its letter and own_places(). `guess`: the AI's name for it, not the user's. `off`: the
    voices taken off with the names they had, whose places move along too."""
    data = _people_file(job)
    names = {g: n for g, n in (data.get('speakers') or {}).items() if isinstance(n, str)}
    spots = data.get('spots') if isinstance(data.get('spots'), dict) else {}
    named = {**(off or {}), **names}
    others_at = {g: _found(md, n, spots.get(g)) for g, n in named.items() if g != group_key}
    edits = [(m.start(), m.end()) for m in letter(group_key).finditer(md)]
    if before and before != after:
        edits += [(i, i + len(before)) for i in own_places(md, group_key, before, names, spots, others)]
    edits = sorted(set(edits))
    kept = [e for k, e in enumerate(edits) if k == 0 or e[0] >= edits[k - 1][1]]   # no two over each other
    parts, last, mine, shift = [], 0, [], []
    for start, end in kept:
        parts += [md[last:start], after]
        mine.append(start + sum(len(after) - (e - s) for s, e in kept if e <= start))
        shift.append((end, len(after) - (end - start)))
        last = end
    new = ''.join(parts) + md[last:]
    moved = lambda i: i + sum(d for end, d in shift if end <= i)   # noqa: E731
    unnamed = bool(letter(group_key).fullmatch(after))
    was = spots.get(group_key, [])
    spots = {g: [_spot(new, moved(i), len(named[g])) for i in others_at.get(g, [])] or at
             for g, at in spots.items() if g != group_key}
    if unnamed:                                       # back to 講者 X: nothing left to remember for this voice
        names.pop(group_key, None)
    elif after:
        names[group_key] = after
        at = [_spot(new, i, len(after)) for i in mine] or was
        if at == [] and not guess and before != after:
            at = None                                 # the user picked it, and it stands nowhere
        if at != []:
            spots[group_key] = at
    data['speakers'], data['spots'] = names, spots
    (job / '人員.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    return new


def named_letters(job: Path, text: str) -> str:
    """Other text written with the minutes (the mail): 講者 X replaced by the name the minutes now use for it."""
    for g, n in (_people_file(job).get('speakers') or {}).items():
        if isinstance(n, str) and n:
            text = letter(g).sub(lambda _, n=n: n, text)
    return text


# A voice's places while the minutes are read for the side panel: its letter and the words there, between two characters
# no text has.
MARKED = re.compile('\ue000([A-Z])([^\ue001]*)\ue001')


def mark_voices(job: Path, md: str, called: dict, others=()) -> str:
    """The minutes with every place that is a voice's marked: 講者 X, and own_places() of the name the minutes use for
    it (`called`). with_letters() then reads them the same whatever name the voice goes by."""
    data = _people_file(job)
    names = {g: n for g, n in (data.get('speakers') or {}).items() if isinstance(n, str)}
    spots = data.get('spots') if isinstance(data.get('spots'), dict) else {}
    places = [(m.start(), m.end(), m[1] or m[2]) for m in letter('([A-Z])').finditer(md)]
    for g, name in called.items():
        places += [(i, i + len(name), g) for i in own_places(md, g, name, names, spots, others)] if name else []
    parts, last = [], 0
    for start, end, g in sorted(places, key=lambda p: (p[0], -p[1], p[2])):
        if start >= last:                             # no two over each other
            parts += [md[last:start], f'\ue000{g}{md[start:end]}\ue001']
            last = end
    return ''.join(parts) + md[last:]


def with_letters(marked: str) -> str:
    return MARKED.sub(r'Speaker \1', marked)


LINE_MARK = re.compile(r'\s*(?:[-*+]\s+|\d+[.)]\s+|\|\s*\d+\s*(?=\|))?')    # a list mark, or a table row's number


# what tells what a sentence is about: words of three letters or more, figures, each character of a script without spaces
TELLING = re.compile(r'[A-Za-z\u00c0-\u024f]{3,}|\d+|[^\W\d_A-Za-z\u00c0-\u024f]')
SENTENCE_END, CLAUSE_END = re.compile(r'(?<=[。！？；!?;])|(?<=\.)(?= )'), re.compile(r'[,，、;；:：]')


def _about(words: str, names: list[str]) -> set[str]:
    """What some words are about, whoever is named in them."""
    named = '|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return {w.casefold() for w in TELLING.findall(re.sub(named, ' ', words[LINE_MARK.match(words).end():]))}


def _sentences(md: str, names: list[str]) -> list[str]:
    """The minutes sentence by sentence, a table row in one piece. A name with a full stop in it is not cut."""
    found = []
    for line in md.split('\n'):
        inside = {i for n in names for m in re.finditer(re.escape(n), line) for i in range(m.start() + 1, m.end())}
        ends = [] if line.lstrip().startswith('|') else [m.start() for m in SENTENCE_END.finditer(line)]
        cuts = [0, *(i for i in ends if 0 < i < len(line) and i not in inside), len(line) + 1]
        found += [f'{line}\n'[i:j] for i, j in zip(cuts, cuts[1:])]
    return found


def _said_again(a: list[str], b: list[str], names: list[str]) -> dict:
    """{a sentence of `a`: the one of `b` that says it}, by their numbers. The same words, wherever they stand now, or
    other words about the same: at least half of what the two are about is in both. The closest two go together first
    and none goes twice, so that a sentence about somebody else stays theirs."""
    to, gone, came = {}, [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == 'equal':
            to.update(zip(range(i1, i2), range(j1, j2)))
        else:
            gone += range(i1, i2)
            came += range(j1, j2)
    words = lambda line: line[LINE_MARK.match(line).end():]  # noqa: E731
    was, now = {i: _about(a[i], names) for i in gone}, {j: _about(b[j], names) for j in came}
    pairs = [(2 * len(was[i] & now[j]) / (len(was[i]) + len(now[j])), words(a[i]) == words(b[j]), -abs(i - j), i, j)
             for i in gone for j in came if was[i] & now[j]]
    for close, *_, i, j in sorted(pairs, reverse=True):
        if close >= 0.5 and i not in to and j in now:
            to[i] = j
            del now[j]
    return to


def _same_place(line: str, now: str, off: int, name: str, others: list[str]):
    """Where the name at `off` in a sentence stands in its new words, or None. When it moved, the first stays the first."""
    here, there = _whole_name(line, name, others), _whole_name(now, name, others)
    kept = next((q + off - p for p, q, n in difflib.SequenceMatcher(None, line, now, autojunk=False).get_matching_blocks()
                 if p <= off and off + len(name) <= p + n), None)
    return kept if kept in there else there[here.index(off)] if off in here and len(here) == len(there) else None


def keep_spots(job: Path, old: str, new: str, off: dict | None = None):
    """The minutes get other words: a voice's name in them is remembered by what stands around it now too, or a later
    name for that voice would miss it. The old spots stay, for when the words come back, but not one that by now stands
    in what was said of somebody else. A voice whose name stood nowhere has the lines that get it now. `off`: the
    voices taken off with the names they had, as they may be put back."""
    data = _people_file(job)
    names, spots = data.get('speakers'), data.get('spots')
    if old == new or not isinstance(names, dict) or not isinstance(spots, dict):
        return
    on, before = {g: n for g, n in names.items() if isinstance(n, str) and n}, dict(spots)
    names = {**{g: n for g, n in (off or {}).items() if isinstance(n, str) and n}, **on}
    others = [n for n in data.get('people') or [] if isinstance(n, str) and n] + list(names.values())
    for g, name in on.items():
        if spots.get(g, []) is None and not _in_text(old, name, others) and list(on.values()).count(name) == 1:
            spots[g] = [_spot(new, at, len(name)) for at in _in_text(new, name, others)] or None
    places = {g: at for g, name in names.items() if (at := _found(old, name, spots.get(g)))}
    if places:
        a, b = _sentences(old, others), _sentences(new, others)
        to = _said_again(a, b, others)
        starts = [[0, *itertools.accumulate(len(line) for line in lines)] for lines in (a, b)]
        for g, all_at in places.items():
            name, own, mine = names[g], {at: bisect.bisect_right(starts[0], at) - 1 for at in all_at}, []
            # what was said of somebody else of that name, and is not there by now
            away = [_about(a[i], others) for i in range(len(a))
                    if i not in to and i not in own.values() and _whole_name(a[i], name, others)]
            for at, i in own.items():
                now = b[to[i]] if i in to else ''
                same = _same_place(a[i], now, at - starts[0][i], name, others) if now else None
                if same is None:
                    continue
                part = _about(CLAUSE_END.split(now[:same])[-1] + CLAUSE_END.split(now[same:])[0], others)
                # two sentences made one, and the name left in it may be theirs
                if a[i] == now or not any(len(part & x) > len(part & _about(a[i], others)) for x in away):
                    mine.append(_spot(new, starts[1][to[i]] + same, len(name)))
            # where the name was said before by now: its own places are in `mine`, the rest is about somebody else
            said = {j for i, j in to.items() if _whole_name(a[i], name, others)}
            left = [spot for spot in spots[g]
                    if not any(bisect.bisect_right(starts[1], at) - 1 in said for at in _found(new, name, [spot]))]
            spots[g] = left + mine or None
    if spots != before:
        (job / '人員.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')


def guesses_into(job: Path, md: str, check) -> str:
    """Once the minutes are written: each voice nobody named gets the name the AI guessed (Vin 2026-10-17: the
    guess is the default; the user changes it under 人員). The voice itself is not remembered as that person, so
    a wrong guess does not label the next meeting. Two voices guessed as the same person keep their letters: one
    of the guesses is wrong, and one name for both could not be told apart later."""
    groups = load(job).get('groups') or {}
    given = {g.get('name') for g in groups.values() if g.get('name')}
    guesses = guessed(check)
    picked = {g: n for g, n in guesses.items() if g in groups and not groups[g].get('name') and not groups[g].get('off')
              and list(guesses.values()).count(n) == 1 and n not in given}
    for g, n in picked.items():
        md = name_voice(job, md, g, '', n, guess=True)
    return md


def take_off(job: Path, group_key: str, off: bool = True) -> dict:
    """The user took a voice off (Vin 2026-10-19: 講者 C was the recording splitting one person in two, or a noise):
    it is no one, its lines keep their words without a speaker, and a name it had is forgotten. `off=False` puts it
    back as a 講者 X."""
    data = load(job)
    g = (data.get('groups') or {}).get(group_key)
    if not g:
        raise SystemExit(t('speaker_missing'))
    if off and g.get('name'):
        forget(g['name'], job=job.name)
        g['name'], g['known'] = '', False
    if off:
        g['off'] = True
    else:
        g.pop('off', None)
    (job / '講者.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    return data


def clear_name(job: Path, group_key: str) -> dict:
    """The user took a person off the meeting: the voice they were given is a 講者 X again, and forgotten as them."""
    data = load(job)
    g = (data.get('groups') or {}).get(group_key)
    if not g:
        return data
    if g.get('name'):
        forget(g['name'], job=job.name)
    g['name'], g['known'] = '', False
    (job / '講者.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    return data


def labelled_transcript(job: Path, word: str = ZH['speaker']) -> str:
    """The transcript with each line's speaker after the time: [mm:ss] Alex：..., for Claude. A voice without a
    name is `word` X (講者 A for Chinese minutes, Speaker A for English ones)."""
    data = load(job)
    out, i = [], 0
    for line in (job / '逐字稿.txt').read_text(encoding='utf-8').splitlines():
        m = LINE.match(line)
        if not m:
            continue
        who = name_of(data, i, word) if data else ''
        stamp = line[:line.index(']') + 1]
        out.append(f'{stamp} {who}：{m.group(4)}' if who else line)
        i += 1
    return '\n'.join(out) + '\n'


def available() -> bool:
    try:
        import sherpa_onnx  # noqa: F401
        import soundfile  # noqa: F401
    except ImportError:
        return False
    return MODEL.exists()


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    job = Path(sys.argv[1]).expanduser()
    if '--name' in sys.argv:
        at = sys.argv.index('--name')
        args = sys.argv[at + 1:]
        if len(args) < 2:
            sys.exit(__doc__)
        set_name(job, args[0], args[1], int(args[2]) if len(args) > 2 else None)
        print('NAMED')
        return
    if not available():
        sys.exit('NOT INSTALLED: run recorder/install.sh (sherpa-onnx and the voice model)')
    result = run(job)
    live = result.pop('made_live', 0)
    print('SPEAKERS', ', '.join(f'{k} {g["name"] or "?"} {g["seconds"]}s' for k, g in result['groups'].items())
          + (f'; {live} lines printed during the recording' if live else ''))


if __name__ == '__main__':
    import vlog
    vlog.run(main)
