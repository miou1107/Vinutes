"""How the voice grouping (scripts/speakers.py) does on meetings already recorded on this Mac, against what the
user kept under People: a voice they named is that person, a voice they removed (移除講者 X) was no one, and a
voice left as 講者 X is a person they did not name.

Every recorded meeting keeps its line prints (聲紋.npz), so the grouping is run again from them, without the
prints that meeting itself taught the voice library, and each voice it makes is matched to the person who owns
most of its seconds. Compare two rule sets by editing the constants in speakers.py and running this before and
after (ONE_VOICE = -1 joins nothing); the reference figures are in README.md under "Fewer phantom speakers" and
"One person, one speaker". The last line adds the meetings up: "split" is a voice whose person already has another
one at that meeting, "mixed" a voice with 20 seconds or more of two people the user named, "right" and "wrong" the
names given to voices of people the user named.

Usage:
  python3 docs/bench/voices.py [how many of the latest meetings, default 7]
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import speakers  # noqa: E402
import turns  # noqa: E402
from briefs import same_name  # noqa: E402

RECORDINGS = speakers.CONFIG / 'recordings'


def library_without(job: str) -> dict:
    """The voice library without what this meeting taught it (what later meetings taught stays, so the
    before-and-after of one rule change is a fair pair, not what the app saw on the day)."""
    out = {}
    for name, file in speakers._index().items():
        rows, tags = speakers._rows(file)
        if rows is None:
            continue
        keep = [i for i, t in enumerate(tags) if not t.startswith(job + ':')]
        if keep:
            out[name] = rows[keep]
    return out


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    jobs = sorted(p for p in RECORDINGS.iterdir() if (p / '聲紋.npz').exists() and (p / '講者.json').exists())[-count:]
    total = dict.fromkeys(('meetings', 'voices', 'split', 'mixed', 'right', 'wrong'), 0)
    for job in jobs:
        saved = np.load(job / '聲紋.npz')
        V, ok = saved['V'], saved['ok']
        spans = speakers.lines_of(job)
        if len(spans) != len(V):
            print(job.name, 'skipped: the transcript changed since the prints were made')
            continue
        dur = np.array([b - a for a, b in spans])
        kept = json.loads((job / '講者.json').read_text(encoding='utf-8'))
        groups = kept.get('groups') or {}
        if not groups:
            print(job.name, 'skipped: no voices were kept for it')
            continue
        truth = [groups[k].get('name') or ('removed' if groups[k].get('off') else 'unnamed ' + k) for k in kept['lines']]
        print(f"\n{job.name}  kept by the user: " + ', '.join(
            f"{k}: {v.get('name') or ('removed' if v.get('off') else 'unnamed')} {v['seconds']}s" for k, v in groups.items()))
        active = turns.load(turns.beside(job / '逐字稿.txt'))    # from v0.4.43: who is talking when
        result = (speakers.label(V, ok, spans, library_without(job.name)) if active is None
                  else speakers.label_heard(V, ok, spans, library_without(job.name), active, speakers.invited(job))[0])
        rows, seen = [], []
        total['meetings'] += 1
        for key, info in sorted(result['groups'].items(), key=lambda kv: -kv[1]['seconds']):
            mine = [i for i, w in enumerate(result['lines']) if w == key]
            by = {}
            for i in mine:
                who = next((o for o in by if same_name(o, truth[i])), truth[i])
                by[who] = by.get(who, 0) + dur[i]
            owner = max(by, key=by.get)
            people = [w for w in by if w != 'removed' and not w.startswith('unnamed ')]
            total['voices'] += 1
            total['mixed'] += sum(by[w] >= 20 for w in people) > 1
            if owner in people:
                total['split'] += any(same_name(owner, s) for s in seen)
                seen.append(owner)
                if info['name']:
                    total['right' if same_name(info['name'], owner) else 'wrong'] += 1
            share = by[owner] / max(info['seconds'], 1e-9)
            rows.append(f"{info['name'] or key} {info['seconds']}s = {owner}" + ('' if share > 0.8 else f' ({share:.0%})'))
        print(f"  grouped now: {len(result['groups'])} voices; " + '; '.join(rows))
    print('\n' + ', '.join(f'{v} {k}' for k, v in total.items()))


if __name__ == '__main__':
    main()
