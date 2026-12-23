"""Are the speakers right? Judged by pitch, which knows nothing of the voice prints or the names the user kept: a man
talks near 100 Hz, a woman near 190 Hz. Every half second with a clear low or high pitch is compared with the speaker
its transcript line was given; a speaker counts as low or high, whichever most of it is. A half second of the other
kind is wrong. It cannot tell two men, or two women, from each other, so a meeting needs both to say anything.

For each meeting: the speakers kept for it, and the ones scripts/turns.py and speakers.py give now (the model hears
the recording again, about a minute for an hour; the transcript is not made again, so a line that is cut has its
words' times worked out evenly). The prints the meeting itself taught are left out, as in voices.py. Nothing is
written to the meeting. Figures: README.md, "Who is talking when".

Usage:
  python3 docs/bench/pitch.py <meeting folder> ...
"""
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / 'scripts'), str(Path(__file__).resolve().parent)]
import speakers  # noqa: E402
import transcribe  # noqa: E402
import turns  # noqa: E402
from voices import library_without  # noqa: E402

HOP, HALF = 800, 10                                  # 50 ms, and ten of them


def pitches(x):
    """1 (low), 2 (high) or 0 (no clear pitch) for every half second, by autocorrelation."""
    hz = np.zeros(len(x) // HOP)
    for at in range(0, len(hz), 2000):
        rows = x[at * HOP:min(at + 2000, len(hz)) * HOP].reshape(-1, HOP)
        rows = rows - rows.mean(1, keepdims=True)
        corr = np.fft.irfft(np.abs(np.fft.rfft(rows, 2048)) ** 2)[:, :260]
        corr = corr / np.maximum(corr[:, :1], 1e-9)
        lag = corr[:, 55:230].argmax(1) + 55         # 70 to 290 Hz
        top = corr[np.arange(len(corr)), lag]
        half = np.array([c[max(k // 2 - 2, 40):k // 2 + 3].max() if k >= 84 else 0 for c, k in zip(corr, lag)])
        real = np.where(half > 0.85 * top, lag / 2, lag)    # twice the period is no lower voice
        hz[at:at + 2000] = np.where((top > 0.55) & ((rows ** 2).sum(1) > 1e-3), transcribe.RATE / real, 0)
    out = np.zeros(len(hz) // HALF, dtype=int)
    for i in range(len(out)):
        v = hz[i * HALF:(i + 1) * HALF]
        v = v[v > 0]
        if len(v) >= HALF / 2:
            out[i] = 1 if (v < 140).mean() >= 0.9 else 2 if (v > 160).mean() >= 0.9 else 0
    return out


def right(kind, spans, labels) -> float:
    """The share of the clear half seconds whose speaker is of their kind."""
    who, at = np.full(len(kind), '', dtype=object), (np.arange(len(kind)) + 0.5) / 2
    for (a, b), k in zip(spans, labels):
        who[(at >= a) & (at < b)] = k
    use = (kind > 0) & (who != '')
    return sum(np.bincount(kind[use & (who == k)], minlength=3)[1:].max() for k in set(who[use])) / max(use.sum(), 1)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if not turns.available():
        sys.exit('NOT INSTALLED: run recorder/install.sh (onnxruntime and the model that tells the voices apart)')
    show = lambda data: ', '.join(f"{v['name'] or k} {v['seconds']}s" for k, v in data['groups'].items())    # noqa: E731
    run, voice, before, after = turns.model(), speakers.extractor(), [], []
    for job in (Path(p).expanduser() for p in sys.argv[1:]):
        x = np.asarray(transcribe.load_audio(next(job.glob('*.m4a'))), dtype=np.float32)
        kept, spans, kind = speakers.load(job), speakers.lines_of(job), pitches(x)
        said = [m.group(4) for m in map(speakers.LINE.match, (job / '逐字稿.txt').read_text(encoding='utf-8').splitlines()) if m]
        active = turns.activity(x, run)
        lines = turns.cut([[a, b, text] for (a, b), text in zip(spans, said)], active)
        cut = [(a, b) for a, b, _ in lines]
        V, ok = np.zeros((len(cut), voice[1]), dtype=np.float32), np.zeros(len(cut), dtype=bool)
        for i, span in enumerate(cut):
            w = speakers.window(*span)
            if w:
                V[i], ok[i] = speakers.one_print(voice[0], x[w[0]:w[1]], voice[1])
        now, _ = speakers.label_heard(V, ok, cut, library_without(job.name), active, speakers.invited(job))
        before.append(right(kind, spans, kept['lines']))
        after.append(right(kind, cut, now['lines']))
        print(f'\n{job.name}: {len(spans)} lines, {len(cut)} once cut; {(kind == 1).sum() / 120:.0f} min low, '
              f'{(kind == 2).sum() / 120:.0f} min high\n  kept {before[-1]:.1%}: {show(kept)}\n  now  {after[-1]:.1%}: {show(now)}',
              flush=True)
    print(f'\nmean: kept {np.mean(before):.1%}, now {np.mean(after):.1%}')


if __name__ == '__main__':
    main()
