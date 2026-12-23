# Transcription bench

How Vinutes measures a change to the way a recording becomes a transcript, and what has been measured so far.
Everything here runs on a Mac with the app's own Python (`~/.config/vin-meeting-minutes-zh/venv/bin/python`,
which has mlx-whisper, sherpa-onnx and OpenCC) against real recordings; nothing leaves the Mac. The
measurements below were taken on 2026-10-20 on an Apple-silicon Mac with three real meetings (40, 58 and 44
minutes, Chinese, recorded with the Mac's microphone in a meeting room).

## The method

There is no hand-made transcript of a whole meeting, so a change is judged three ways, and a conclusion needs
all three to agree:

1. **Against a bigger model.** `judge.py` transcribes the recording with whisper-large-v3 (not turbo, about twice
   as slow) and reports, for every transcript in the folder, the share of the judge's characters that differ.
   The judge is a Whisper too, so this is fair between two Whisper runs and only indicative for another recogniser.
2. **Against the model's own noise.** The same recording transcribed twice the same way (`pieces.py --twice`)
   already differs: by 12% of its characters on the 40-minute meeting, and by 1.9 points in its distance to the
   judge. A change smaller than that is not a change. `breakdown.py` shows where two transcripts differ, per
   five-minute stretch: the noisy stretches (questions from the floor, far from the microphone) move by 36 to 44%
   between two runs, the clear ones by 0 to 5%.
3. **Names and terms.** `terms.py` counts how often each word of the glossary and of the project briefs appears in
   each transcript. The minutes care about the company's names more than about any other character, and a Whisper
   judge cannot score another model on them.

A folder per recording holds the job (`job/錄音.caf`), the transcripts (`A.txt` whole file, `A2.txt` whole file
again, `B.txt` pieces, `C.txt` judge, `agc.txt`, `denoise.txt`, `qwen.txt`, `sense.txt`) and the JSON reports.

```bash
PY=~/.config/vin-meeting-minutes-zh/venv/bin/python
$PY docs/bench/pieces.py ~/.config/vin-meeting-minutes-zh/recordings/20261019-105319/錄音.m4a /tmp/bench/m1 --twice
$PY docs/bench/judge.py /tmp/bench/m1
$PY docs/bench/breakdown.py /tmp/bench/m1
$PY docs/bench/clean.py /tmp/bench/m1               # pip install noisereduce first
$PY docs/bench/models.py sense /tmp/bench/m1        # the SenseVoice model folder and silero_vad.onnx under docs/bench/models/
$PY docs/bench/models.py qwen /tmp/bench/m1         # pip install mlx-qwen3-asr opencc-python-reimplemented in a venv of its own
$PY docs/bench/terms.py /tmp/bench/m1 A B C qwen sense
```

## Transcribing in pieces during the recording (v0.4.16, issue #1)

Share of the judge's characters that differ:

| Meeting | Whole file (A) | Whole file again (A2) | Pieces (B) |
|---|---|---|---|
| 10/19, 40 min, 7 pieces | 25.3% | 23.4% | 25.1% |
| 10/20, 58 min, 11 pieces | 20.7% | | 21.9% |
| 10/20, 44 min, 8 pieces | 28.0% | | 27.7% |

The pieces' transcript is as far from the judge as the one-go transcript, within the model's own 1.9-point noise.
The character count per five-minute stretch matches to within 1 to 2% everywhere, so nothing is lost at a cut.

Glossary terms found, whole file against pieces: 64 against 81 on the 10/19 meeting (KOL 6 against 11, 台灣 PASS
6 against 12), 2 against 2 on the 58-minute meeting (a data meeting with few glossary words), 13 against 22 on the
44-minute meeting (台灣 PASS 2 against 11). The glossary hint reaches the model once per piece instead of once per
meeting, so the pieces spell the company's names right more often.

Time on this Mac: a five-minute piece takes 11 to 16 s in the background; after Stop the rest took 19, 21 and
14 s, against 148, 152 and 132 s for the whole file at once.

Two things learned on the way, both kept out of the shipped code:

- **A prompt made of the previous piece's last words hurts.** Giving each piece the last 80 characters of the
  piece before (as the issue first asked) made the model skip most of the next piece's first half minute on a real
  meeting (4:38 to 5:01 came back empty), and with a full company glossary the prompt overran Whisper's 223-token
  window, pushing the glossary out. Pieces get exactly the prompt a whole recording gets.
- **The model sometimes gets stuck** repeating one character for a whole segment (seen once in three meetings,
  inside a piece). `transcribe.py` drops such a segment in every transcript since v0.4.16.

## Cleaning the audio before Whisper (not shipped)

| Meeting | Raw | Gain levelling (agc) | Levelling + noise reduction |
|---|---|---|---|
| 10/19, 40 min | 25.3% | 23.7% | 28.2% |
| 10/20, 58 min | 20.7% | 20.6% | 21.5% |
| 10/20, 44 min | 28.0% | 28.5% | 29.5% |

Levelling the quiet speakers up to the loud ones changes nothing across the three meetings (one point either way,
inside the noise). Spectral-gating noise reduction (the `noisereduce` package, light setting) makes every meeting
worse: it takes part of the far voices with the noise. This matches the published results: enhancement in front
of Whisper gains a point at best and often loses ([EUSIPCO 2024](https://arxiv.org/pdf/2406.12699),
["When De-noising Hurts", Dec 2025](https://arxiv.org/pdf/2512.17562)); Whisper's training data is noisy enough.
Neither is in the app.

## Other recognisers (measured 2026-10-20; Qwen3-ASR shipped as a choice in v0.4.17)

For Chinese meetings Whisper is the weak link, not the audio: on the WenetSpeech meeting subset the published
character error rates are 18.9% for whisper-large-v3, 6.7% for SenseVoice-L, 7.0% for Paraformer-large and
lower still for Qwen3-ASR and FireRedASR (all reported by the model makers,
[FireRedASR's table](https://github.com/FireRedTeam/FireRedASR), [Qwen3-ASR report](https://arxiv.org/pdf/2601.21337)).
Two of them run on a Mac and were tried on the same three meetings: Qwen3-ASR 1.7B through MLX
(`mlx-qwen3-asr`, the 8-bit build, 2.2 GB plus a 1.8 GB aligner for timestamps, Apache-2.0) and SenseVoice through sherpa-onnx on the CPU
(FunASR model licence). FireRedASR's best model is an 8B LLM and too heavy for a laptop. A Whisper judge cannot
rank them, so they are compared on what they write.

Glossary terms found (the names the minutes need):

| Meeting | Whisper whole | Whisper pieces | SenseVoice | Qwen3-ASR |
|---|---|---|---|---|
| 10/19, 40 min | 64 | 81 | 45 | 88 |
| 10/20, 58 min | 2 | 2 | 4 | 3 |
| 10/20, 44 min | 13 | 22 | 11 | 26 |

Characters transcribed in the whole meeting (more is better here: the far voices either come out or they don't):

| Meeting | Whisper whole | Whisper pieces | SenseVoice | Qwen3-ASR |
|---|---|---|---|---|
| 10/19, 40 min | 9,448 | 9,770 | 7,820 | 9,956 |
| 10/20, 58 min | 10,362 | 10,516 | 11,222 | 11,385 |
| 10/20, 44 min | 7,742 | 8,082 | 8,190 | 8,508 |

Qwen3-ASR hears the most and names the most. In the 10/19 meeting's questions from the floor (minute 30),
Whisper wrote 教育國立人 / 賺款 / 票數 where Qwen3-ASR wrote 高鐵國旅 / 轉換 / 跳出去 / 加入購物車, which is what was
said; in the 58-minute meeting Whisper's 把理科帶進來臺灣玩 is Qwen3-ASR's 把旅客帶進來臺灣玩. SenseVoice reads
the clear stretches well but its voice detector drops the far voices (the 10/19 meeting's last 15 minutes came
out at a third to a half of Whisper's length), and it found the fewest names. Qwen3-ASR's weak spots: no
punctuation, long run-on lines (the minutes AI copes), a name it has never seen comes out by sound (臺灣巴斯 for
Taiwan PASS) because the glossary hint was not given to it, and it is slow: 559, 490 and 330 s for the three
meetings on this Mac (while SenseVoice ran beside it) against 148, 152 and 132 s for Whisper turbo. In pieces
during the recording that is about a minute per five-minute piece, which the background still absorbs.

### Qwen3-ASR with the glossary as its context (the shipped path, measured 2026-10-21)

v0.4.17 gives Qwen3-ASR the glossary hint as its `context`, the way Whisper gets it as a prompt, and writes one
line per sentence with the aligner's times. The three meetings again through `scripts/transcribe.py` with
`MINUTES_SPEECH_MODEL=qwen3-asr`, glossary terms found:

| Meeting | Whisper whole | Whisper pieces | Qwen3-ASR, no context | Qwen3-ASR, glossary context |
|---|---|---|---|---|
| 10/19, 40 min | 64 | 81 | 88 | 97 |
| 10/20, 58 min | 2 | 2 | 3 | 8 |
| 10/20, 44 min | 13 | 22 | 26 | 35 |

With the context Taiwan PASS comes out as the glossary spells it, and the lines are punctuated. One thing to
know before trusting a count like this: over a quiet stretch Qwen3-ASR sometimes writes its context down as a
sentence, the whole term list joined by 、 as if someone had read it out (four times in the 44-minute meeting,
once in the 58-minute one). Counted naively those two meetings read 131 and 32. `transcribe.echoes()` drops a
sentence that runs through four or more of the context's terms in the context's own order; the table above is
after that filter, and a sentence that names three people in passing is kept. Any jump in a term count should
be checked that way first: open the transcript and look at the lines the extra hits are on.

Timing alone on this Mac: 572 s for the 40-minute meeting and 295 s for the 44-minute one; the 58-minute meeting
took 1214 s but a browser and a Swift build ran beside it. A clean five-minute piece is about 50 s with Qwen3-ASR
against 40 s with Whisper turbo, so the pieces during a recording keep pace.

Conclusion: the next quality step for Chinese meetings is Qwen3-ASR as the transcriber (with the glossary given
to it as context, and Whisper kept for other languages or as a fallback), not audio cleaning. Not built yet; it
needs the model in install.sh (2.5 GB), the pieces path in live_transcribe.py, and the same bench run again.

## Fewer phantom speakers (v0.4.19)

`voices.py` runs the voice grouping of `scripts/speakers.py` again on the meetings recorded on this Mac, from
the line prints each meeting kept, without the prints that meeting itself taught the voice library, and matches
every voice it makes to the person who owns most of its seconds under People: a voice the user named is that
person, a voice they removed was no one, a voice left as 講者 X is a person they did not name.

Measured on 2026-10-21 on the last seven meetings, before and after the three rules of v0.4.19 (a group within
0.25 of a named person's voice at this meeting is that person; a new voice needs 20 s of lines of 3 s or more; a
known voice heard in under 20 s of lines of 1.5 s or more is not there):

| Meeting | People kept by the user | Voices before | Voices after |
|---|---|---|---|
| 2026-10-16 15:30 | Vin, Phyllis, 小婷 | 7 (Vin split in two, 小婷 in three, Alma 26 s, a second Vin 20 s) | 3 |
| 2026-10-19 10:53 | Phyllis, 小婷, Vin, Alma, two unnamed | 8 (Vin split in two, a third Vin 16 s, Phyllis's 87 s apart) | 5 (one of the unnamed was Phyllis, 0.13 from her) |
| 2026-10-19 17:04 | Vin, Leo, one removed | 4 | 3 |
| 2026-10-20 11:03 | Vin, Alan, one removed | 4 | 3 |
| 2026-10-20 15:00 | Vin, Alan, Evan, two removed | 5 | 4 (Alan, 0.33 from Vin, stays apart) |
| 2026-10-21 10:07 | alan, Alma, Vin, two unnamed, one removed | 6 | 3 (the 967 s unnamed voice was Alma, 0.09 from her) |
| 2026-10-21 13:44 | 小婷, Vin, five removed | 7 | 3 |

What the distances look like: a person's own voice cut in two was 0.01 to 0.16 apart (0.24 once, 24 s), two
different people were never closer than 0.33 (Vin and Alan) and usually 0.5 to 0.85. The removed voices that
remain (51 to 90 s, long lines, far from everyone) are another sound in the room, such as a video played during
the meeting; nothing in the prints tells them from a person who spoke for a minute, so they stay 講者 X to be
removed by hand. The 2026-10-20 11:03 meeting shows a library problem the rules do not touch: Alan's kept prints
match 59% of Vin's lines there.

```bash
~/.config/vin-meeting-minutes-zh/venv/bin/python docs/bench/voices.py 7
```

## One person, one speaker (v0.4.43)

Replayed on the 54 meetings kept to 2026-12-23, with the voices of one meeting that are within 0.15 of each other
joined (`one_voice` in `scripts/speakers.py`), except two names that sound further apart than that. "Split": a voice
whose person already has another voice at that meeting. "Mixed": a voice with 20 s or more of two people the user
named. The figures are the last line of `voices.py 60`, with `ONE_VOICE` at -1, 0.15, 0.17 and 0.2.

| Rule | Voices | Split | Mixed | Right names | Wrong names |
|---|---|---|---|---|---|
| Before | 219 | 15 | 20 | 111 | 19 |
| Joined within 0.15 | 197 | 8 | 19 | 108 | 16 |
| Joined within 0.17 or 0.2 | 195 | 7 | 19 | 106 | 16 |

The right names go down partly because a person who was two named voices is now one. The parts of one person were 0.02 to
0.15 apart; the closest two people the user had named were 0.24 apart, and one pair that may be two people was 0.16.

Two other rules were tried and left out. Putting the prints kept under two spellings of a name together first mixed two
colleagues in the meeting it was meant for. Matching only against the people the calendar lists (30 meetings) gave 16
mixed voices instead of 12 and named a manager's voice as someone else, since who comes is not always who was invited.

## Who is talking when (v0.4.43)

Joining voices leaves the cause where it was: a transcript line often holds two people, and it can go to one of them
only. `scripts/turns.py` hears who is talking every 10 ms, the lines are cut where the voice changes, and a voice is
named by all it said. Neither the names the user kept nor the voice prints can judge that fairly, so `pitch.py` asks
something neither knows: whether the voice at each clear half second is a low or a high one, as its speaker's mostly is.
It says nothing about two men, or two women.

| Meeting | Lines, cut into | As kept on the day | Joined only | Cut and named by voice | Speakers on the day, now |
|---|---|---|---|---|---|
| 2026-11-25 10:34 | 578, 621 | 96.0% | 97.0% | 97.1% | 8, 7 |
| 2026-12-03 09:46 | 285, 297 | 93.5% | 93.5% | 95.5% | 3, 2 |
| 2026-12-07 10:09 | 85, 91 | 95.6% | 95.6% | 96.7% | 2, 2 |
| 2026-12-09 10:31 | 342, 379 | 95.6% | 95.6% | 97.5% | 7, 4 |
| 2026-12-11 10:33 | 287, 307 | 94.4% | 94.4% | 97.2% | 4, 5 |
| 2026-12-15 13:29 | 528, 574 | 88.9% | 88.9% | 94.2% | 2, 2 |
| 2026-12-15 15:02 | 669, 708 | 93.2% | 93.2% | 95.5% | 6, 2 |
| 2026-12-23 15:02 | 650, 712 | 91.4% | 91.4% | 95.5% | 8, 3 |
| Mean | | 93.6% | 93.7% | 96.2% | |

These lines came from old transcripts, so the words' times were worked out evenly from the line's. Transcribed again with
the times Qwen3-ASR's aligner gives each word, the last meeting (three people) has 736 lines and 96.1%, and three
speakers. The model by itself, every 10 ms, is at 98.3% on the eight; part of the difference is short words (under a second)
kept inside the sentence they interrupt. The speakers on the day include 13 voices the user had removed by hand. Two
extra ones are left: on 2026-12-11 the voice they had removed (148 s, like nobody kept) most likely comes out as two (84
and 54 s).

The model's two sizes gave the same mean (98.3%), so the smaller one is used. `turns.py` gives the same answer as the
sherpa-onnx program on every 10 ms of three recordings (10, 27 and 70 minutes). The 70 minutes took 85 s on three threads,
beside the recogniser, and 0.9 GB of memory. The 7 min of the full run (no pieces made during the recording) were the
recogniser's.

A voice is named at 0.6 or more alike with a kept person and 0.1 more than with anyone else. When the calendar event lists
who was invited and names no department, the most alike person has to be on the list, and only the others on it count as
the anyone else. The voices of the eight meetings (their lines as kept, not cut), against the names the user had given:

| | Same name | No name | Another name | Named, the user had not |
|---|---|---|---|---|
| Everyone kept | 13 | 11 | 1 | 2 |
| With the event's list | 14 | 11 | 0 | 2 |

The other name was that of someone whose kept lines, all from one meeting, sound like a colleague's; at a meeting without
a list that can still happen. Most of the voices without a name had one on the day: the kept prints of two people held
each other's lines, so neither is clearly the closer. Naming such a voice once, with the prints of its clear lines only,
was enough for the next meeting in four of six cases, and gave no wrong name in those six. The
six events so far that name a department all left out people who talked, which is why their lists are not used.

```bash
~/.config/vin-meeting-minutes-zh/venv/bin/python docs/bench/pitch.py ~/.config/vin-meeting-minutes-zh/recordings/20261223-150253
```

## Voice prints during the recording (v0.4.20, issue #1)

After v0.4.16 the slowest step after Stop was telling the voices apart: a CAM++ print for every transcript line,
about 50 ms a line on 8 threads (grouping the prints takes about a second). On the meetings of 2026-10-21 it took
35 s (52 minutes, 952 lines) and 121 s (1 h 55 min, 2,527 lines), against 17 to 19 s for the transcript.

Each piece now gets its lines' prints during the recording (`speakers.piece_prints`), from the samples the helper
reads out of the CAF file, which are the samples `speakers.prints` reads after Stop: the voices are told apart
before the audio becomes AAC (tests/test_live.py checks the two give the same samples on a CAF the test writes).
Replayed on the 52-minute meeting with the real model, cut where its nine pieces were cut (the log's times), with the
helper's two threads, and the user's kept voices (`live_voices.py`; the CAF is gone, so both paths read the same
decoded AAC):

| | Lines printed after Stop | Seconds after Stop |
|---|---|---|
| Before | 952 | 57.9 |
| v0.4.20 | 145 (the last 5½ minutes, and lines that run past a cut) | 6.0 |

Every line got the same speaker. The prints differ by at most 0.0000025 (onnxruntime adds up in another order on two
threads than on eight); the grouping's thresholds are 0.05 and up. A piece took 2.2 to 5.4 s more in the background.
A line whose stretch runs past its piece is left for after Stop, so no print is made from a cut-off stretch.

```bash
$PY docs/bench/live_voices.py ~/.config/vin-meeting-minutes-zh/recordings/20261021-134441 /tmp/bench/lv 0,320,646,932,1259,1585,1859,2179,2477,2805
```

## Do project folders make the minutes better? (`folders.py`, issue #2, 2026-11-21)

Three meetings already sent (a client project's 47-minute review, a campaign meeting, a data-platform meeting),
each written again six times by Claude: three times without the project folders and three times with them,
every run scored against the minutes as they were sent (the window's "edits" score). Only what existed before
each meeting was given to the AI; the folders were read with the documents-before-data rule of v0.4.36.

| Meeting | Without folders | With folders |
|---|---|---|
| 1 | 69, 64, 70 (avg 68) | 64, 71, 67 (avg 67) |
| 2 | 69, 79, 68 (avg 72) | 70, 70, 77 (avg 72) |
| 3 | 68, 63, 61 (avg 64) | 77, 66, 67 (avg 70) |

The folders move the average by 2 points over the 18 runs, and one run differs from the next by up to 11 points
under the same condition, so the folders make no difference that can be told from the noise. Points were lost, on
average per run, on the basics (place, attendees, attachments: 9.4 of 25), action items' owners and deadlines
(6.8 of 20), people (6.0 of 20), decisions (4.6 of 15) and numbers (4.4 of 20). The basics are lost where the
calendar holds no event the user is on (a discussion after the meeting, a room booked by a colleague without an
invitation); no project document holds them either.
