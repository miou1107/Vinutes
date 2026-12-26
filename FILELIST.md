# File list

| File | What it is |
|---|---|
| `README.md` | What Vinutes is, which languages it handles, how to install and update it |
| `README.zh-TW.md` | The same in Traditional Chinese |
| `CHANGELOG.md` | What changed in each version |
| `FILELIST.md` | This list |
| `VERSION` | The version number; the update button compares it with GitHub |
| `SKILL.md` | How Chinese minutes are written (Traditional Chinese, Taiwan usage); the AI reads it for every Chinese meeting |
| `references/minutes-guide-en.md` | How English minutes are written, with the same seven sections; the AI reads it for every English meeting |
| `references/example-minutes-en.md` | A made-up, complete set of English minutes the AI uses as a model |
| `references/example-minutes.md` | A made-up, complete set of minutes the AI uses as a model |
| `references/glossary.md` | Common speech-recognition mistakes and their correct spelling |
| `recorder/Capture.swift` | What a recording hears: the chosen microphone and the sound the Mac plays (an online meeting's other side, followed when its sample rate changes), mixed into 錄音.caf beside me.caf and other.caf |
| `recorder/tests/capture_tests.swift` | Tests of the mix, of noticing a changed sample rate, and of when to build a stopped tap again: `swiftc -parse-as-library -o /tmp/capture_tests recorder/Capture.swift recorder/tests/capture_tests.swift && /tmp/capture_tests` |
| `recorder/MenuPanel.swift` | The panel under the menu-bar icon: the big round button that starts and stops the recording, pause, the last three meetings, All meetings, Usage, Settings and Quit, the version and its update button; its height follows what it shows |
| `recorder/MeetingRecorder.swift` | The menu-bar app: recording, pause and shortcuts, the floating bar with its level bars and live captions, notifications, the meeting window |
| `recorder/Captions.swift` | The live-caption helper (built as Contents/MacOS/VinutesCaptions): reads the recording as it grows and runs Apple's on-device transcriber; logs to ~/Library/Logs/Vinutes/captions.log |
| `recorder/app/` | The meeting window's page (`index.html`, `app.css`, `app.js`, `docblink.js`, `docfind.js`), copied into the app when it is built; the side panel's clicks show at once and are saved in the background, the ones made meanwhile together |
| `recorder/app/usage.js`, `usage.css` | 用量統計 (Usage): a month by day or by project, opened from the list's corner and the menu-bar panel; the 設定 row under it opens the panel's Settings menu |
| `recorder/app/strings.js` | Every word the meeting window shows, in English and Traditional Chinese |
| `recorder/Info.plist` | The app's name, version and microphone permission text |
| `recorder/l10n/` | The microphone permission text in English and Chinese (`en.lproj`, `zh-Hant.lproj`) |
| `icon/make_icons.py` | Draws the app icon (a calligraphic V with a quill on cream card) from `icon/glyph.png`: `macos/AppIcon.icns` (macOS 26 and later) and `macos/AppIcon-legacy.icns` (older), one of which install.sh puts in the app, `macos/MenuBarIcon.png` and `MenuBarIcon@2x.png` for the menu bar, `ios/AppIcon.appiconset/` for Xcode, and `web/` favicons and touch icons |
| `icon/glyph.png` | The V and the quill as a mask, traced from the logo; the one drawing every icon size starts from |
| `recorder/install.sh` | Installs or updates Vinutes: Python packages, speech and voice models, builds and opens the app |
| `scripts/auto_minutes.py` | After a recording: transcript, calendar match, minutes by the chosen AI, Google Doc, draft email; also sends the email when the user presses Send |
| `scripts/briefs.py` | Each project's brief: its people with what they do, terms and how the transcript mishears them, background; what the AI reads before writing minutes |
| `scripts/contacts.py` | The addresses Vinutes knows for the mail's recipients: the company directory (once a day), calendar invitees, people mailed before; a name to its address, and the people offered while typing |
| `scripts/scores.py` | The score of each meeting's minutes: the AI's check against the transcript once the minutes are written, then the user's edits when the mail is sent; what lost points and how to do better |
| `scripts/minutes_app.py` | Everything the meeting window asks for: the list, syncing the Doc, saving edits, the side panel's clicks several at a time, AI rewrites, comments, history, skipping a blank nobody will fill, learning from the user's edits, the mail's recipients as the meeting's people are now, its purpose and highlights from the minutes as edited, archiving and deleting meetings, projects and tags, taking everyone who did not speak off the attendees |
| `scripts/ai_runner.py` | Runs Claude Code, Codex or Antigravity, each sandboxed to one meeting's folder; installs each with its maker's own script |
| `scripts/transcribe.py` | Turns a recording into a transcript on the Mac (Whisper, or Qwen3-ASR for Chinese meetings when the user chose it and downloaded it); audio is not uploaded. Reuses the pieces transcribed during the recording and does only the rest; runs `turns.py` beside it so that each line holds one person |
| `scripts/live_transcribe.py` | Runs beside the recording: transcribes it in pieces of about five minutes, cut at quiet moments, while the meeting goes on, with the voice prints of each piece's lines, so little is left to do after Stop |
| `scripts/connect_agents.py` | Adds Vinutes' MCP server to the AI tools installed on the Mac (Claude Code, Codex, Gemini CLI, Claude's app, Antigravity, Cursor); install.sh runs it |
| `scripts/mcp_server.py` | Vinutes as an MCP server: Claude Code searches and reads past meetings, and names speakers, adds notes, changes words, tags and projects when asked; reads and adds to project briefs, and serves the prompt that drafts one from past conversations |
| `scripts/turns.py` | Hears who is talking when in the whole recording (NVIDIA Nemotron 3 Diarization, on the Mac's processor) and cuts the transcript's lines where the voice changes; also downloads that model |
| `scripts/speakers.py` | Says who each voice is: compares its voice prints with the people named before, joins the parts of one person into one speaker, and remembers the names the user gives them. Without `turns.py`'s model it tells the voices apart line by line |
| `scripts/doc_sync.py` | Keeps the Markdown minutes and the Google Doc in step, paragraph by paragraph, so comments stay put |
| `scripts/minutes_html.py` | Turns what was edited in the window's preview back into Markdown |
| `scripts/key_points.py` | The key points on top of the minutes: the AI picks them, each is checked against the lines it comes from, and they follow when the minutes change; what colleagues changed in them stays until the minutes change that same thing. Kept beside the minutes as `<minutes>.md.points.json` |
| `scripts/key_points_view.py` | How the key points look: one set of tables for the Word file, the Google Doc (only what changed is sent) and the window's preview |
| `scripts/charts.py` | The chart pictures in minutes written before v0.4.46: draws one again when the words above it change (long words wrap inside their boxes) |
| `scripts/attachments.py` | Files, links and pictures from Add attachments: uploads them to Google Drive and lists them, each with its note, in the minutes' last section; reads that section back for the row under the title |
| `scripts/project_folders.py` | Each project's folder (Project settings), copied for the AI that writes the minutes: PDF and text as they are, Word, Excel and PowerPoint as text, with a list of the files; documents before data files when the limits leave some out |
| `scripts/references.py` | Files and links handed to the AI with a sentence: copied or read as text into its folder (Word, Excel, PowerPoint, web pages, Google files) |
| `scripts/setup_check.py` | The setup checklist: the speech model (Whisper, or Qwen3-ASR chosen and downloaded from its model page), the two voice models, the AI (installed, signed in, one test answer), Google connection |
| `scripts/i18n.py` | Which language the app speaks (the user's pick, else the Mac's) and which language the minutes are written in |
| `scripts/strings.py` | Every message the Python scripts show, in English and Traditional Chinese |
| `scripts/google_setup.py` | Google sign-in and the user's `settings.json` |
| `scripts/md_to_docx.py` | Lays the minutes out as a Word file |
| `scripts/md_to_gdoc.py` | Publishes the minutes as a Google Doc, updating the same Doc each time |
| `scripts/gdoc_to_md.py` | Pulls a Google Doc back as Markdown, without the key points on top |
| `scripts/workspace.py` | Gmail, Calendar and the company directory: reading, sending, invitations, and which calendar event a recording was (a note's 無 or N/A is no value) |
| `scripts/usage.py` | What each meeting used (AI runs and tokens, Google requests, mail, audio): the record in `usage/`, the one-time fill-in from older meetings' logs, and a month by day and by project |
| `scripts/vlog.py` | The scripts' log: one start and one end line per run in ~/Library/Logs/Vinutes/scripts.log, under 5 MB plus one older file |
| `scripts/notify.py` | Sends the Doc link through Google Docs sharing when Gmail is not available |
| `scripts/check_update.py` | Looks up the newest version on GitHub |
| `tests/` | `python3 -m unittest discover -s tests` |
| `docs/screenshots/` | The README's pictures (English UI, made-up meetings; `key-points.png` is the top of a Google Doc) and `demo_home.py`, which makes the example meetings they were taken with |
| `docs/bench/` | How a change to transcription is measured on real recordings (pieces against the whole file, a bigger model as the judge, audio cleaning, other recognisers, glossary terms found), how a change to the voice grouping is replayed against the speakers the user kept (`voices.py`), whether the speakers are right by the pitch of who is talking (`pitch.py`), whether the voice prints made during a recording are the ones made after Stop (`live_voices.py`), whether the project folders make the minutes better (`folders.py`), and the figures measured so far; `README.md` there explains |
| `.github/workflows/ci.yml` | The check GitHub runs on a clean Mac for every push and pull request: the Python tests, the meeting window's scripts, the installer, the plists and both Swift builds. main only takes changes that pass it |
| `prototypes/` | Design prototypes approved before building a screen |

The user's own files are not here. They live in `~/.config/vin-meeting-minutes-zh/` (settings, Google sign-in, glossary, voices, recordings), shared with the vin-meeting-minutes-zh skill.
