"""Who is talking when, heard straight from the recording, on this Mac.

Usage:
  turns.py <audio file> <out.npz>        writes the activity of up to eight voices, one row per 10 ms
  turns.py fetch                         downloads the model (once; recorder/install.sh and the setup checklist)

A transcript line can hold two people: one asks, the other answers, and the recogniser writes one sentence. A voice
print of such a line is nobody's, and the line can only be given to one of them. NVIDIA's Nemotron 3 Diarization
hears the whole recording and says, every 10 ms, which of up to eight voices are talking, two at once included, so
transcribe.py can cut a line where the voice changes and speakers.py knows whose line it is. Who each voice is
comes from the voice prints (speakers.py): this model only tells them apart.

The model (about 104 MB; NVIDIA's weights under the OpenMDW licence, exported to ONNX by the sherpa-onnx project) is
downloaded once into $MINUTES_HOME/models/ (68 MB, packed) and runs through onnxruntime on the processor: an
hour takes one to two minutes. How the recording is cut into windows and what is remembered between them follows
sherpa-onnx's nemotron-diarization.cc (Apache-2.0), its 27.2-second setting for finished recordings.

out.npz: active (frames x 8, bool)
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from google_setup import CONFIG  # noqa: E402  (standard library only)

MODEL = CONFIG / 'models' / 'nemotron-3-diarization.int8.onnx'
URL = ('https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-segmentation-models/'
       'sherpa-onnx-nemotron-3-diarization-int8-2026-12-21.tar.bz2')
SHA256 = 'cbc655c4bead88b20d4b229b84db6084631a1699170d3c8c5ea38bfa3e5ccf53'
PACKED = 67_813_246         # bytes to download
PART = MODEL.with_suffix('.tar.bz2.part')
RATE = 16000
FRAME = 0.01                # seconds a row of the activity stands for
HOP, FFT, WIN = 160, 512, 400
VOICES, HIDDEN = 8, 512
SUB = 8                     # 10 ms rows per model frame
CHUNK, AHEAD = 340, 40      # model frames: a window's own (27.2 s), and those after it that are heard but not yet judged
CACHE, FIFO, UPDATE = 264, 40, 300   # frames remembered: the clearest of each voice so far, and the latest ones
THREADS = 4


def here() -> bool:
    return MODEL.is_file() and MODEL.stat().st_size > 1_000_000


def available() -> bool:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return here()


def fetch(url: str = URL, sha256: str = SHA256):
    """Download the model, check it is the file this was written for, and unpack only the model from it."""
    if here():
        return
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    fresh = MODEL.with_suffix('.onnx.part')
    try:
        subprocess.run(['curl', '-fsSL', '--retry', '2', '-o', str(PART), url], check=True)
        got = hashlib.sha256(PART.read_bytes()).hexdigest()
        if got != sha256:
            raise ValueError(f'the downloaded voice model is not the expected file (sha256 {got})')
        with tarfile.open(PART) as pack:
            inside = next(m for m in pack if m.isfile() and Path(m.name).name == MODEL.name)
            with pack.extractfile(inside) as src, fresh.open('wb') as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
        fresh.replace(MODEL)
    finally:
        PART.unlink(missing_ok=True)
        fresh.unlink(missing_ok=True)


def clearest(p):
    """The CACHE frames worth remembering out of p (frames x voices, how sure each voice is talking): each voice's
    clearest moments, a guaranteed share for everyone. Frame numbers in order, voice by voice; len(p) = an empty slot."""
    import numpy as np
    n, log2 = len(p), np.log(np.float32(2))
    share = CACHE // VOICES - 1
    quiet = np.log(np.maximum(np.float32(0.25), 1 - p))
    with np.errstate(divide='ignore'):
        score = np.where(p > 0.5, np.log(p) - quiet + quiet.sum(1, keepdims=True) + log2, -np.inf).T
    for s in score:
        enough = (s > 0).sum() >= share // 2
        late = np.arange(n) >= CACHE
        if enough:
            weak = s <= 0
            s[weak] = -np.inf
            late &= ~weak
        s[late] += np.float32(0.05)
        best = np.argsort(-s, kind='stable')[:share * 3 // 2]
        s[best[:share * 3 // 4]] += 2 * log2
        s[best] += log2
    score = np.concatenate([score, np.full((VOICES, 1), np.inf, score.dtype)], axis=1)   # each voice's empty slot
    flat, wide = score.ravel(), n + 1
    top = np.argsort(-flat, kind='stable')[:CACHE]
    top = np.sort(np.where(flat[top] == -np.inf, flat.size, top))
    return np.where(top == flat.size, n, top % wide)


class Memory:
    """What the model is shown again with every window: the clearest frames of each voice, then the latest ones. It is
    how voice 3 stays voice 3 an hour later."""

    def __init__(self):
        import numpy as np
        self.frames = np.zeros((0, HIDDEN), dtype=np.float32)
        self.kept = 0                                # how many of them are the clearest ones
        self.sure = np.zeros((0, VOICES), dtype=np.float32)

    def add(self, embeds, logits, silence):
        import numpy as np
        end = len(self.frames) + CHUNK
        fresh = end - self.kept
        upto = self.kept + min(fresh, max(UPDATE, fresh - FIFO))
        rows = logits[self.kept * SUB:upto * SUB].reshape(-1, SUB, VOICES)
        with np.errstate(over='ignore'):
            sure = np.concatenate([self.sure, (1 / (1 + np.exp(-rows))).mean(1)]).astype(np.float32)
        pick = clearest(sure)
        self.sure = np.concatenate([sure, np.zeros((1, VOICES), np.float32)])[pick]
        self.frames = np.concatenate([np.concatenate([embeds[:upto], silence[None]])[pick], embeds[upto:end]])
        self.kept = CACHE


def activity(samples, run):
    """active (frames x VOICES) of 16 kHz mono floats. run(window, its valid frames, memory) -> logits, embeds,
    silence: the model."""
    import numpy as np
    x = np.asarray(samples, dtype=np.float32)
    x = x - np.float32(0.97) * np.concatenate([np.zeros(1, np.float32), x[:-1]])
    most = (CHUNK + AHEAD) * SUB
    reach = (most - 1) * HOP + WIN // 2              # samples one window hears
    memory, out, at = Memory(), [], 0
    while (left := min(len(x) - at, reach)) >= HOP:
        valid = left // HOP
        frames, own = min(most, valid + 1), min(CHUNK * SUB, valid)
        window = np.zeros((frames - 1) * HOP + FFT, dtype=np.float32)
        start = at - FFT // 2
        a, b = max(0, start), min(at + left, start + len(window))
        window[a - start:b - start] = x[a:b]
        logits, embeds, silence = run(window, valid, memory.frames)
        now = logits[len(memory.frames) * SUB:]
        out.append(now[:own] > 0)
        if valid > own:
            memory.add(embeds, logits, silence)
        at += own * HOP
    return np.concatenate(out) if out else np.zeros((0, VOICES), dtype=bool)


def model(threads: int = THREADS):
    import numpy as np
    import onnxruntime
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = threads
    options.log_severity_level = 3
    session = onnxruntime.InferenceSession(str(MODEL), options, providers=['CPUExecutionProvider'])

    def run(window, valid, memory):
        logits, embeds, silence = session.run(['logits', 'embeds', 'silence'], {
            'frontend/preemphasized': window[None], 'chunk_mel_length': np.array(valid, dtype=np.int64),
            'context_embeds': memory[None], 'context_length': np.array(len(memory), dtype=np.int64)})
        return logits[0], embeds[0], silence
    return run


def beside(transcript: Path) -> Path:
    """Where the activity of a transcript's recording is kept."""
    return transcript.with_suffix('.turns.npz')


def load(path: Path):
    """The activity saved beside a transcript, or None."""
    import numpy as np
    try:
        with np.load(path) as d:
            active = d['active']
        return active if active.ndim == 2 and active.shape[1] == VOICES else None
    except Exception:                               # noqa: BLE001  none, or a broken file: told apart by the prints alone
        return None


# --- cutting the transcript's lines where the voice changes ---------------------------------------------------

SHORT = 1.0                 # seconds: a voice heard for less than this inside someone's sentence (a 對, a laugh) stays in it
SHORT_GUESSED = 2.0         # ... when the words' times are only worked out from the line's
STOPS = '，。、！？；：,.!?;: '
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9.'%-]*|\S")


def evenly(text: str, start: float, end: float) -> list[list]:
    """Each word's [place in the text, start, end], for a recogniser that times only the line: as if every word (a
    Chinese character) took as long as the next."""
    at = [m.start() for m in WORD.finditer(text)] or [0]
    step = (end - start) / len(at)
    return [[p, start + i * step, start + (i + 1) * step] for i, p in enumerate(at)]


def voice_at(active, start: float, end: float, before: int = -1) -> int:
    """The voice heard most between two moments, -1 for none. `before` keeps the floor while it still talks for half
    of it: someone talking over a sentence does not take it."""
    if end - start < 0.3:
        start, end = (start + end) / 2 - 0.15, (start + end) / 2 + 0.15
    heard = active[max(0, round(start / FRAME)):max(0, round(end / FRAME))]
    if not len(heard) or not heard.any():
        return -1
    talk = heard.sum(0)
    if before >= 0 and talk[before] * 2 >= len(heard):
        return before
    return int(talk.argmax())


def cut_line(line: list, active) -> list[list]:
    """One line, [start, end, text] or [start, end, text, words], as one line per voice."""
    start, end, text = line[:3]
    timed = len(line) > 3 and bool(line[3])
    words = line[3] if timed else evenly(text, start, end)
    short = SHORT if timed else SHORT_GUESSED
    if end - start < 2 * short or len(words) < 2:
        return [[start, end, text]]
    runs, voice = [], -1                             # [voice, first word, the word after its last]
    for i, (_, a, b) in enumerate(words):
        now = voice_at(active, a, b, voice)
        voice = now if now >= 0 else voice
        if runs and (runs[-1][0] == voice or runs[-1][0] < 0):
            runs[-1][0], runs[-1][2] = voice, i + 1
        else:
            runs.append([voice, i, i + 1])
    length = lambda r: words[r[2] - 1][2] - words[r[1]][1]    # noqa: E731
    while len(runs) > 1:
        k = min(range(len(runs)), key=lambda k: length(runs[k]))
        if length(runs[k]) >= short:
            break
        sides = [j for j in (k - 1, k + 1) if 0 <= j < len(runs)]
        runs[k][0] = runs[max(sides, key=lambda j: length(runs[j]))][0]
        joined = []
        for r in runs:
            if joined and joined[-1][0] == r[0]:
                joined[-1][2] = r[2]
            else:
                joined.append(r)
        runs = joined
    cuts = []
    for r in runs[1:]:                               # a word or two off a comma: the comma is where the voice changed
        near = [j for j in range(max(r[1] - 2, 1), min(r[1] + 3, len(words))) if text[words[j][0] - 1] in STOPS]
        cuts.append(min(near, key=lambda j: abs(j - r[1])) if near else r[1])
    edges = [0, *sorted(set(cuts)), len(words)]
    out = []
    for a, b in zip(edges, edges[1:]):
        said = text[0 if a == 0 else words[a][0]:len(text) if b == len(words) else words[b][0]].strip()
        out.append([start if a == 0 else words[a][1], end if b == len(words) else max(words[b - 1][2], words[a][1]), said])
    return [line for line in out if line[2]]


def cut(lines: list, active) -> list[list]:
    """The recogniser's lines, cut where the voice changes."""
    return [piece for line in lines for piece in cut_line(line, active)]


def main():
    import numpy as np
    import transcribe
    if sys.argv[1:] == ['fetch']:
        fetch()
        return
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    if not available():
        sys.exit('NOT INSTALLED: run recorder/install.sh (onnxruntime and the model that tells the voices apart)')
    parent, hear = os.getppid(), model()

    def run(*window):
        if os.getppid() != parent:                   # transcribe.py was stopped: nobody waits for this
            sys.exit('STOPPED: the transcriber is gone')
        return hear(*window)
    active = activity(transcribe.load_audio(Path(sys.argv[1]).expanduser()), run)
    out = Path(sys.argv[2]).expanduser()
    tmp = out.with_name(f'{out.name}.{os.getpid()}.tmp')
    with open(tmp, 'wb') as f:
        np.savez_compressed(f, active=active)
    tmp.replace(out)
    print(f'TURNS {out} ({len(active) * FRAME:.0f}s, {int(active.any(0).sum())} voices)')


if __name__ == '__main__':
    import vlog
    vlog.run(main)
