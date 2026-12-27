# Changelog

## v0.4.46 (2026-12-27)

- The minutes open with their key points (會議重點): the conclusion in one line, the key figures, a bar chart or a flow chart, what was agreed, what is still open, and who does what by when. They stand above the full text in the Google Doc, in Word and PDF files and in the window's preview. In the Doc they are the Doc's own tables and text instead of a picture, so colleagues can edit, copy and search them. Meetings written before this version do not get them.
- Each key point is checked against the minutes. Its figures, dates and names have to be in the lines it comes from, and the AI reads them all once more for the meaning; what does not match is left out. Picking and checking takes one to two and a half minutes, so the minutes are ready that much later than before.
- The key points follow the minutes. After a change in the window or in the Doc they change too, about a minute later, while the meeting is open in Vinutes. What a colleague changes in the key points themselves stays, until the minutes change that same thing. A part with an open comment on it is not drawn again until the comment is resolved.
- There are no new chart pictures inside the text; a meeting's chart is in its key points, and what used to be a pie chart is now a bar chart. The pictures earlier minutes have stay where they are, and one is still drawn again when the words above it change.

## v0.4.45 (2026-12-27)

- Every click in the side panel shows at once, and the next one no longer waits for it. After 確認無誤 a card used to stay until the click was saved, and taking someone off under 人員 locked the other names for about two seconds. While Claude was rewriting the minutes the card stayed until Claude was done, and nobody could be taken off. Of 319 cards confirmed so far, 91 took more than three seconds to go, one of them three minutes. Vinutes now saves the clicks in the background, and the ones made while it was busy go into the Google Doc together. When a click cannot be saved, its card comes back and a message says why. Clicks not saved yet when the window closes are still saved.
- The box under the minutes stays open. It used to lock for a few seconds when a 待補充 card was skipped, while 復原 ran and while an attachment was being added. What is sent then now waits under 待修改, as it does while Claude is at work. Claude still does one request at a time, each with its own answer.
- 略過 on a 待補充 card also works while Claude is rewriting the minutes; until now nothing happened. When two cards have the same name, a click on one goes to its own line and 略過 takes its own blank, not always the first one's. A line that only asks for something goes as a whole, also when it ends with a full stop: an empty list item used to stay behind. When a card goes, the list under 待處理 stays where it was scrolled to instead of jumping to the top.
- A new name for a voice now also reaches the lines that Claude or a colleague worded differently or moved in the meantime, and the ones where Claude had put the name itself when another voice was named first. Those lines used to keep the old name, and so did the 主持人 line when that name came first in the list of people right below it.
- When a voice got the wrong name and then the right one, every line about the first person could end up with the second one's name. The lines about that person now stay as they are.
- When one person was heard as two voices, giving one of the two another name no longer takes that person off the list of people at the meeting.
- Cards and names with letters such as é work like the others. Such a card used to say it could not be found, and ✕ did nothing to such a name.

## v0.4.44 (2026-12-24)

- The recipients in 發送信件 follow the People tab. Someone taken off there stayed a recipient, either until another meeting was opened and this one again, or for good when the calendar event listed them; now the list is the meeting's people each time the mail opens.
- 全部移除 above the recipients empties the list, so a mail for two people no longer means removing everyone else by hand. 重新整理 brings the meeting's people back, without whoever was added or removed by hand. Each asks once before it changes anything.
- The recipients are easier to read. They stand four to a row with the name and nickname only; the address shows when the pointer rests on a name. People Vinutes has no address for used to sit in the middle of the list; now one line says how many will not get the mail, and 查看 lists them. A long list scrolls inside its box, so the mail's text stays in view. The design is `prototypes/mail-tidy.html`.
- Choosing Word or PDF no longer interrupts what is being typed while the file is prepared, and it works before there is a recipient.

## v0.4.43 (2026-12-24)

- The speakers of a meeting come out right much more often. A meeting of three people used to list eight voices in the People tab, five of them removed by hand; the same recording now lists three. The transcript often wrote a question and its answer as one line, and the whole line went to one of the two people. Vinutes now listens to the recording for who is talking when, cuts the line where the voice changes, and gives each part to who said it. On eight meetings of two to seven people, checked by pitch (a man's voice is lower than a woman's), 96% of the talk has a speaker of the right kind, up from 94%. At those meetings 13 extra voices had been removed by hand; two are left now, both at one meeting.
- A voice takes a person's name only when all it said sounds clearly more like them than like anyone else, and, when the calendar event lists who was invited, only an invited person's name. When a colleague's lines had been kept under the wrong name, that name used to go to someone else at the next meeting; now the voice shows as 講者 X for you to pick, and what you pick is learned only from the lines nobody else talks in. An event that names a department does not list everyone, so there every kept name can still be used. You may be asked for a few names again in the first meetings after this update.
- The transcript of an hour's meeting is ready up to about a minute later than before. Updating downloads one more model (68 MB, 104 MB on the disk; NVIDIA Nemotron 3 Diarization) and a package to run it. The recording is still not sent anywhere. If the model cannot be downloaded, the speakers are told apart as before, and voices that sound the same are joined into one. Meetings already written keep their speakers.

## v0.4.42 (2026-12-13)

- The words in a chart stay whole and inside their boxes. A flow chart cut a step's name after 12 characters and its note after 14, so 提交 Google Search Console showed as 提交 Google Se, and a long name ran out of its box over the arrows or past the edge of the picture. A step's name now keeps up to 24 characters and its note up to 30; words that do not fit a box go on to the next line, an English word stays whole, and the boxes in a row grow together to hold them. Five or six steps are drawn as two rows of three, so each box is wider. A bar chart's long names and a pie chart's legend wrap the same way instead of running off the picture. Charts already in the minutes look the same until they are drawn again.

## v0.4.41 (2026-12-13)

- The meeting window has its own 設定 (Settings), under 用量統計 in the list's corner. It opens the same menu as the gear in the menu bar panel, just above the row: the setup checklist, open at login, the app and meeting languages, the microphone, the recordings folder and Check for Updates. Until now these were only in the menu bar panel. A second click while the menu is open does not open another one. The design is `prototypes/settings-entry.html`.

## v0.4.40 (2026-12-11)

- A meeting booked with 參與部門：無 in the calendar note no longer lists a crowd of people who were never there. Vinutes read 無 as a department named 無, learned who attended one such meeting, and brought those people into every later meeting whose note also said 無: a three-person meeting showed 21 people under 沒有發言. 無, 暫無, 沒有, 未定, 待定, 不適用, N/A, TBD and a lone dash now mean no host, department or attendee, in new notes and in ones already saved.
- 移除全部 next to 沒有發言 in the People tab takes everyone who did not speak off the attendees at once, after one confirmation. The people who spoke and the names picked for the voices stay. The link shows once at least one voice has a name, since before that everyone looks silent. Meetings that already show the extra people are cleaned this way. The design is `prototypes/silent-remove-all.html`.

## v0.4.39 (2026-11-30)

- The menu bar panel is as tall as what it shows. Opened after a recording, it kept the height it had while recording (with the time, the bars and the pause button), and the 開始錄音 line and its ⌃⌥R slid down over the recent meetings. It now takes its height again each time it opens and while it is open, so a recording that starts or ends resizes it. The panel was also 16 points too short on a plain open, which cut into the version line at the bottom.

## v0.4.38 (2026-11-22)

- The minutes can carry charts. When a paragraph of the discussion has numbers worth comparing, steps in order, or systems and how they connect, the AI may describe a bar, pie, flow or architecture chart for it, at most three per meeting; Vinutes draws it on the Mac (nothing to install) and puts it under that paragraph, in the Google Doc, the Word file and the meeting window. A comparison of two or three options is written as a table the Doc can edit. When you change the words above a chart and save, in the Doc or in the window, Vinutes asks the AI for the chart's new numbers in the background and puts the new picture in the Doc where the old one was. A chart is a picture because Google Docs' own charts come from a spreadsheet and cannot be put into a Doc by a program. The design is `prototypes/minutes-charts.html`.

## v0.4.37 (2026-11-22)

- Claude Code can draft a project's brief (專案背景) from what you typed in past conversations in the project's folder: type `/mcp__vinutes__draft_brief` there. Claude reads only your own messages, not its replies, tool output or anything longer than 2,000 characters, and shows the draft next to what the brief already has. Only the rows you approve are saved; nothing in the brief is taken off, and the background changes only when you approve a new one. Prices, budgets and opinions about people are left out, since the minutes go to clients. Vinutes never reads the conversations itself: Claude does, in the folder. Two new tools for agents, `get_brief` and `add_to_brief`, back it (issue #2).

## v0.4.36 (2026-11-21)

- A project folder full of data no longer hides the project's documents from the AI that writes the minutes. Only the newest 200 files of a folder are read, and a folder that also holds crawled pages, exports or backups filled that limit with them: a website project's folder gave 187 crawled-page files and 2 of its 86 notes, a client project's folder gave its JSON backups and none of its 6 PDFs or 5 slide decks. Proposals, minutes, schedules and other documents now come first and data files (JSON, CSV, TSV) fill what room is left, so the same folders give 46 notes and every PDF and deck. The list the AI reads is still newest first.
- A bench script, `docs/bench/folders.py`, writes past meetings' minutes again with and without the project folders and scores each run against the minutes as they were sent.

## v0.4.35 (2026-11-19)

- Fewer duplicates in the 人員 list and fewer 找不到信箱 in the mail sheet. The same colleague written several ways — 吳雅婷, Lena, 吳雅婷(lena) — is now kept as one person wherever two spellings point to the same company address, under the fuller spelling. A name is also no longer left without an address because an English nickname it carries happens to fit a second colleague too: 吳雅婷(lena) finds 吳雅婷's address instead of tying with another Lena, a bracketed nickname with digits like 陳怡安(QX7Z) finds the name in front of it, and a name missing its first part like 小 Cora still finds the one person. A bare first name two people share (two Hugos) is still left for you to pick, and that pick — remembered for the bare name — never overrides a clear match on someone's full name. Two spellings of one person already sitting in a list collapse into one as soon as a third is added. Builds on v0.4.33's nickname-in-address matching.

## v0.4.34 (2026-11-11)

- The recording keeps the other side when the system tap stops in the middle of a meeting on Bluetooth earphones. On 2026-11-11 a call through Bluetooth earphones recorded the other side clearly for about five and a half minutes, then the tap on the Mac's sound stopped and the rest of the meeting had no other side at all. The Mac's output device had not changed, so the listener that re-taps on an output change never fired. Vinutes now watches the tap during a call (while another app holds the microphone): when no sound from the Mac arrives for several seconds, it builds the tap again, so the other side comes back on its own. A quiet other side is left alone, since a working tap still delivers silent sound and only a stopped one delivers nothing. The rebuild keeps being tried through a failed attempt (a Bluetooth mode-switch can make one fail) and only stands down where the tap never worked at all.

## v0.4.33 (2026-11-10)

- Fewer attendees come up as 找不到信箱 in the mail sheet. Someone the company directory lists by their Chinese name but whom colleagues write to by an English nickname (Dean, Rosa) is now matched by the nickname in their address, not only by the display name; a clear match by name is never upset by an address that merely starts the same way. When one nickname fits two people's addresses (two Hugos), it is still left for you to pick in the recipient box, and the one you fill in and send to is remembered with that name, so next time the name resolves to it on its own.
- The next meeting of a project starts with the people its last mail went to. A room booking or an ambient recording invites nobody through the calendar, so until now the recipient list was often the wrong people; the recipients you corrected and sent to are kept with the project, and the next meeting of that project begins its 人員 from them.
## v0.4.32 (2026-10-30)

- The menu bar shows the app icon's calligraphic V with its quill in place of the microphone, black or white to suit the menu bar. While the minutes are being written it still shows the waveform, and while recording the red dot and the time. If the V's file is missing, the update still goes through and the menu bar shows the microphone as before. The message at the end of an install and the setup steps name the V.

## v0.4.31 (2026-10-30)

- Editing the minutes in the preview saves to the Google Doc again when the last section of the minutes was removed too. On 2026-10-30 a title was changed while 「七、參考附件」 and the 無 under it at the very end were gone; Vinutes sent Google two deletes, the second reaching past the end of the Doc, and Google refused the whole save, so the edit stayed on this Mac only (先存在這台電腦). The paragraphs at the end now go in one delete, a picture between them stays, and the paragraph left last keeps its own look. An edit held that way goes to the Doc the next time the meeting is opened.
- When the Google Doc does not load in the meeting window, a yellow line above the minutes says so: 「Google 文件載入失敗，目前顯示這台電腦上的版本」, with 重新載入 (Reload) to open the Doc again; what was typed in the meantime is saved first. Before, the window switched to the minutes on this Mac without a word, and the side panel lost 待處理 (To do). Why the Doc did not load is written to the app log.
- Settings > 檢查更新 (Check for Updates) in the menu bar asks GitHub at once, instead of waiting for the hourly look-up. A newer version comes with 版本更新 (Update), the same update as the panel's; during a recording it says the update waits for the end. Before, a version released at 22:31 on 2026-10-30 showed up only after the next look-up at 23:31.
- Made-up names in place of real ones in two design prototypes, a benchmark note and the tests.

## v0.4.30 (2026-10-30)

- A new app icon: a brown calligraphic V whose right stroke ends in a quill, on cream card, in place of the white microphone on navy. The Dock and Finder show it after this update. The same drawing comes as an iOS app icon and as web favicons under `icon/`, for a phone app or a web page later. The menu-bar icon stays the microphone. If the icon file is missing, the update still goes through, without an icon.

## v0.4.29 (2026-10-29)

- A 待補充 (To fill) card has 略過 (Skip) in its corner. Pressing it takes that blank out of the minutes and the Google Doc together with the words that ask for it: 「設計稿會後提供；時程 [__]」 becomes 「設計稿會後提供」, a line that is only a blank (「簡報連結：[__]」) goes, and a table cell that is only a blank is left empty. Every blank on the card's line goes, so the card does not come back. 復原 (Undo) brings it back.
- Picking a 待補充 card puts its question in the box under the Doc and keeps the keyboard there, so the answer can be typed or pasted at once. Before, the Doc moving to that place opened Google's find in the background, which took the keyboard, and a paste went nowhere until the box was clicked.

## v0.4.28 (2026-10-29)

- The other side of an online meeting is recorded right with Bluetooth earphones too. When a meeting app opens the earphones' microphone, the earphones switch to their call mode and the Mac plays sound at 16 kHz instead of 48 kHz; Vinutes kept reading it as 48 kHz, so the other side came out three times too fast, and the transcript of the 2026-10-29 meeting was English-looking noise. Vinutes now follows the rate macOS reports, and also counts the samples coming in, so a change macOS does not report is caught within about three seconds. The same holds when the output changes in the middle of a meeting (earphones connected, wired headphones plugged in, back to the speakers).
- Settings has 麥克風 (Microphone): 自動 (Automatic, the one macOS uses) or any microphone of this Mac, such as the built-in one or the earphones. Picking one while recording switches at once. A chosen microphone that is not connected, is put away in the middle of a meeting or cannot start is replaced by the one macOS uses, so a recording never goes on with no microphone.
- While recording, 我 (Me) and 對方 (Others) each have their own bars on the floating bar and in the menu-bar panel. When another app has a microphone open (an online meeting is on) and the other side has been silent for two minutes, the floating bar shows 沒收到對方聲音 (No sound from the other side) in yellow, until sound comes in again.

## v0.4.27 (2026-10-29)

- Beside the mixed `錄音.caf`, each recording now also keeps two tracks of its own: `me.caf` (your microphone alone) and `other.caf` (the Mac's sound alone — the other side of an online meeting). The mix is unchanged, and the captions and the transcriber still read it. The two side tracks make it possible to tell, after a meeting, whether the other side was recorded at all — a silent `other.caf` means it was not — and to tell the two voices apart. Groundwork for the Bluetooth-headset case, where the other side can come through poorly; it does not yet change how that case is handled.

## v0.4.26 (2026-10-29)

- The 待補充 (To fill) cards beside the minutes now follow the minutes as they stand, not the list made when the minutes were first written. After the assistant translated a set of minutes from English into Chinese, the cards stayed in English and kept showing fields that were already filled (the chair, say), because the panel read its labels from that first list and only looked at the Doc to tell whether a blank was still open — and the English labels no longer matched the Chinese Doc. Now each card is read from the current minutes: a card shows only while its own `[__]` is still open, and any blank the first list no longer names is read straight from the Doc (the field before it, a table row's first cell, or the section heading it sits under). So the cards are always in the minutes' own language, and a blank that has been filled no longer shows.

## v0.4.25 (2026-10-28)

- In the list, each meeting's project is a small folder on the project's colour and the project's name in grey, then · 已寄出 2 人 (Sent to 2). In v0.4.24 the name sat on a coloured tag, and a list of many projects read as patches of colour; now only the folder keeps the colour. The meeting titles in the list are a size larger.

## v0.4.24 (2026-10-28)

- A voice can be named under People while the AI rewrites the minutes. Until now every menu there stayed grey until the rewrite was done, a minute or more. The name picked shows at once, with 「Claude 改完後寫入紀錄」 (Goes into the minutes once Claude is done) under it, and goes into the minutes and the Doc right after the rewrite; names picked meanwhile go in one after another, in the order picked, and a voice named twice before its name went in gets only the last name. Closing the window first still puts them in after the rewrite. Removing a voice, putting one back and taking a name off the list still wait for the rewrite.
- The tags are no longer shown: the row above the minutes keeps only the attachments and the score, the list on the left has no 標籤 (Tags) filter and no tags under each meeting. The tags already set are kept, the search still finds them, and the AI tools can still set them.
- Each meeting in the list reads its project's name on the project's own colour, then 已寄出 3 人 (Sent to 3) once the minutes went out. The round mark with the project's first character, and the time the recording started, are gone; the time read as the time the mail was sent. The project's name shows when the list has every project or 已封存 (Archived).
- The minutes have seven sections instead of eight: 待確認事項 (Open Questions) went into 行動方案 (Action Items), since both are what is to be followed up after the meeting. What is to be confirmed is an action item whose owner is who will ask, `[__]` when nobody was named, and a thing someone is already to ask about is not listed twice. 其他建議 (Other Suggestions) is now section 6 and 參考附件 (Attachments) section 7. Minutes written before keep their eight sections, and attachments still go into their section 8; the window's messages and the AI tools say 參考附件 (Attachments) instead of 第八章 (section 8).

## v0.4.23 (2026-10-28)

- Each project can have a folder: Project settings has 專案資料夾 (Project folder), and Choose folder picks the folder on this Mac where the project's files are. When the AI writes a meeting's minutes it now reads that project's earlier minutes, proposals and schedules from it, for background and to check names, dates and action items. Before, it read only the meeting's own transcript and calendar entry, the brief and the minutes Vinutes wrote before; minutes written by hand inside a project folder got names, owners and dates right that Vinutes' did not (issue 2). The AI gets a copy: PDF and text files as they are, Word, Excel and PowerPoint as text, with a list of the files, newest first; hidden files, ~/Library, pictures, videos and web pages are left out, and so are the oldest files past 200 files or 60 MB per project. A Word, Excel or PowerPoint file is made into text once and kept until it changes. A file that can't be read is left out and never stops the minutes, and the copy is removed once the minutes are written. The files in the folder are never changed, and the folder is kept on this Mac only.
- Project settings is one page: the project's name, its folder, and its people, terms and background, with no tabs. A brief too long for the window scrolls instead of squeezing its rows together.
- The project name above a meeting opens the list of projects: picking one moves the meeting there, and 新增專案… (New project…) names a new one. Moving a meeting used to be in Project settings, under 名稱 (Name). A meeting with no project has no Project settings.
- The Chinese window calls each project's brief 專案背景 (project background) instead of 小抄; the file the AI reads is 專案背景.md. Lines written in a meeting's log before this version keep the old word.

## v0.4.22 (2026-10-27)

- The mail's 會議目的 (purpose) and 重點 (highlights) follow the minutes as you edited them. The AI writes them when it writes the minutes, and until now they stayed as written: a meeting of 2026-10-27 went out naming one colleague as the owner of a task after the minutes had been corrected to another. Now, when the minutes differ from what the AI wrote, the mail sheet opens with the purpose and highlights taken line by line from the minutes as they are, and asks the chosen AI to write them again from those minutes, about 15 seconds; the sheet says so meanwhile and Send waits for it. Only those two paragraphs are replaced: what you typed elsewhere in the text box stays, and if you rewrote them yourself, yours stay. The rewrite is kept for those minutes, so opening the sheet again does not ask the AI again; minutes left as the AI wrote them keep its own purpose and highlights without asking. This also happens when you edit the minutes and open the sheet without leaving the meeting. If the AI gives nothing usable, the lines taken from the minutes stay. A mail text the sheet has already kept, after a Word or PDF preview or a send that failed, stays as you left it when you changed its purpose or highlights; otherwise they follow the minutes again. Each rewrite is one more run of the chosen AI, counted with the edits in Usage.
- The highlights no longer name who is to do each thing; that stays in the minutes' action items. Before, the action items in them ended with their owner, such as `KOL 試行合作：Kai`.
- After a Word or PDF preview, the mail sheet opened again without the Doc's link: a mail sent as the Google Doc link then said "see the attachment" with nothing attached. The link is put back when the sheet opens.
- The mail's last line says which Vinutes sent it: `Sent by Vinutes v0.4.22`. It is in the text box, so it can be deleted before sending.

## v0.4.21 (2026-10-27)

- Each meeting's minutes get a score, a grey number at the end of the tags. A click opens 評分 (Score) beside the minutes: the points of five kinds of fact (meeting details, names and speakers, numbers and dates, decisions, action items) and each lost point with what would fix it next time, such as naming the voice under People or adding the attendees to the project's brief. Until the mail is sent, the score is the AI's own check of the minutes against the transcript and the calendar, made in the background once the minutes are written, so the minutes don't wait for it; it can't see what nobody said aloud, such as who was invited, so it scores higher than your edits would. When the mail is sent, the score becomes the one from your edits: the minutes as sent are the answer key for the minutes the AI wrote, and what you added, changed or deleted costs points; it is worked out once, in the background; minutes sent as they were written score 100 without asking the AI. A click on a lost point moves the minutes to the words it is about, when the minutes still have them. Each score is one more run of the chosen AI per meeting, counted with the edits in Usage. Meetings written before this version have no score, and one whose check fails shows none and says why in its log. (issue 17)

## v0.4.20 (2026-10-27)

- The speakers are mostly told apart before you press Stop. Since v0.4.16 the transcript was ready under half a minute after Stop, but telling the voices apart still took 35 seconds for the 52-minute meeting of 2026-10-21 and two minutes for its two-hour meeting that morning: a voice print for every line of the transcript, made after Stop. Now each piece transcribed during the recording also gets its lines' prints, a few seconds per piece in the background, and after Stop only the last few minutes' lines are left. Replayed on the 52-minute meeting with the real voice model: 6 seconds after Stop instead of 58, 807 of its 952 lines printed during the recording, and every line got the same speaker as before (the prints differ by at most 0.000003, from the model adding up in a different order on two threads). During the recording the voice model uses two threads, so the call keeps its share of the Mac, and takes 2 to 6 seconds a piece. Without the voice model, if its packages fail to load, if a print fails during the meeting or a print file is damaged, the pieces are transcribed as before and those lines are printed after Stop.

## v0.4.19 (2026-10-21)

- Fewer phantom speakers. The meeting of 2026-10-21 13:44 had two people and People listed seven voices; five had to be removed by hand, and a 7-second voice was given a name of someone who was not there. Three things changed in how the voices are told apart. A group of lines that sounds like a person already named at this meeting (within 0.25 of their voice, and clearly nearer to them than to anyone else named) is that person again: a named speaker's shorter lines, 0.11 from her own voice, were 講者 C. A new voice needs 20 seconds of lines of three seconds or more: the prints of 嗯 and 對 are noise, and a group made only of them was always removed. And a known voice heard in under 20 seconds of lines (of 1.5 seconds or more) is not a person at the meeting; one who speaks in short sentences for longer than that stays, and a recording made only of short sentences still gets its 講者 A. Replayed from the kept prints of the last seven meetings (`docs/bench/voices.py`): 7 voices became 3 for that meeting, 7 became 3 for 2026-10-16 (three people), 8 became 5 for 2026-10-19 morning (six voices kept), and no two people the user had named were put together; a voice that is a video or a phone played in the room still shows as 講者 X. The figures are in docs/bench/README.md.
- A long link in the 紀錄 tab and in the answer line under the minutes wraps instead of running past the edge of the window.

## v0.4.18 (2026-10-21)

- A name the company calendar writes with a nickname inside the nickname, 王小明(小明(Ming)), is the same person as the voice Vinutes already knows as Ming. Before, only the outer bracket was read, so the meeting of 2026-10-21 listed Ming under People twice: once as the voice named 王小明(小明(Ming)) and once as Ming among the people who did not speak. Every part of a nested bracket now counts as the person, and a meeting's list kept with two spellings of one person shows that person once.

## v0.4.17 (2026-10-21)

- A second speech model, Qwen3-ASR, for Chinese meetings. On three recorded meetings it heard the questions from the floor that Whisper turned into nonsense and spelled the glossary's names more often (the figures are on issue 32 and in docs/bench); with the glossary given to it as context it writes Taiwan PASS as the glossary does, and it punctuates. Whisper stays the default and is used for every other language, and for a Chinese meeting whenever Qwen3-ASR is not downloaded. A five-minute piece takes about 50 s with Qwen3-ASR on the author's Mac against 40 s with Whisper, so the pieces during a recording keep up as before. Item 3 of the setup checklist now says which model is in use and has a Change link: its page offers the two models, keeps the choice at once, and downloads Qwen3-ASR (about 4 GB with its aligner) with a progress bar; nothing is downloaded unless it is chosen. A recording started with Qwen3-ASR chosen but not downloaded goes on as usual, and the menu-bar panel says that this meeting is transcribed with Whisper. During a Chinese meeting with Qwen3-ASR the Mac holds about 4 GB more than with Whisper alone. The pieces transcribed during a recording and the transcript's JSON say which model wrote them, and the rest of a recording is transcribed with the model its pieces were, even if the choice changed during the meeting. Over a quiet stretch Qwen3-ASR sometimes writes its context back as if someone had read the glossary out (four times in one of the three meetings); a sentence that runs through the glossary's terms in the glossary's own order is dropped from the transcript. The installer adds the small mlx-qwen3-asr package; it does not download the model.
- `docs/bench/`: the scripts and the figures behind v0.4.16's quality check, so the next change to transcription (another model, cleaned audio) is measured the same way: pieces against the whole file, whisper-large-v3 as the judge, the model's own run-to-run noise, and how many glossary terms each transcript gets right. Measured so far: levelling the volume changes nothing, noise reduction makes every meeting worse, and the pieces find more glossary terms than the whole file because the hint reaches the model once per piece.

## v0.4.16 (2026-10-20)

- The transcript is mostly done when you press Stop. While a meeting is recorded, Vinutes transcribes it in pieces of about five minutes in the background, each cut at a quiet moment so no sentence is split. After Stop only the last piece is transcribed, so the transcript takes under a minute instead of three to five, and the minutes arrive that much sooner. Each piece is transcribed exactly as a whole recording was: the same model, the same glossary hint, the same language setting. Checked on three recorded meetings (40, 58 and 44 minutes) against a transcript by the larger whisper-large-v3 model: the pieces' transcript was as close to it as the one-go transcript (25.1% vs 25.3%, 21.9% vs 20.7%, 27.7% vs 28.0% of characters differing), and the one-go transcript itself moves by 1.9 points between two runs; the figures are on issue 1. A segment where the model gets stuck repeating one character is now dropped from every transcript. Pausing needs nothing, and pieces survive a crash or a restart. `live_transcribe: false` in settings.json turns it off.

## v0.4.15 (2026-10-20)

- Naming a voice, adding or removing a person under People no longer teaches Vinutes anything: the change it makes to the 與會人員 line is the app's own, not your wording, so no "照你的寫法" rule is written to notes.md for it. Your own edits right after are still learned.

## v0.4.14 (2026-10-20)

- 發送信件 opens with the meeting's people as the recipients, each with the address Vinutes found: the calendar invitation, the company directory (read once a day) or a mail you sent before. A person it has no address for is a dashed chip; click it and type one. Typing a name or part of an address offers people to pick (Enter or a click adds them); a full address still works as before. What Vinutes knows is in ~/.config/vin-meeting-minutes-zh/contacts.json.
- The mail says what the meeting was for and what came out of it: after the link, 會議目的 (one sentence from the minutes' section 二) and 重點 (up to five lines from the agreements in section 四 and the action items in section 六, the owner after each). The AI writes them for new minutes; for minutes already written, Vinutes fills them in from the minutes when the mail opens. Edit them before sending as before.

## v0.4.13 (2026-10-20)

- Section 8 of the minutes is now 參考附件 (Attachments in English minutes) and every set of minutes has it: the AI writes 無 (None) when nothing was attached, and the first attachment you add takes the place of that line. Minutes written before this version keep their 補充資訊 heading, and attachments still go there.

## v0.4.12 (2026-10-20)

- A room booking made in a company system (an ERP) that invites nobody on Google, but writes the host and the participants into the calendar event's note, now counts as your meeting when the note names you. The note's host and participants start the meeting's people, spelled as the note spells them, and the minutes AI reads them with the calendar.
- Under People, a voice that was given the wrong name can be removed like an unnamed one (移除講者 X), and each person listed as not having spoken has ✕ to take them off this meeting. A description the AI wrote beside a name on the 與會人員 line ("Alan（負責 AI SEO，逐字稿標記為講者 B）") is no longer split into two people; the name is Alan.
- The department such a note names (參與部門) remembers the people you confirm under People at that meeting. The next meeting that names the department starts with them, under People and in the minutes the AI writes, so its voices are matched against them first. People shows what the calendar note said and which meeting the roster came from. Vinutes never takes anyone off a roster; the rosters are in ~/.config/vin-meeting-minutes-zh/departments.json.

## v0.4.11 (2026-10-19)

- Add attachments, beside Tags under the meeting's title, opens a window for the files, links and pictures that go into section 8 of the minutes, Supporting Materials. Each one has a note of its own, which leads its line ("September traffic report from Amy: report.xlsx"); one without a note shows its name only. Beside the button are the attachments section 8 already holds, and a click opens one.
- ＋ and the picture button beside the box under the minutes now hand files, links and pictures to the AI with your sentence, as a pasted screenshot already was; they no longer go into the minutes. The AI reads PDF, Word, Excel, PowerPoint and text files, and web pages; a Google Docs, Sheets or Slides link is read with your Google sign-in. A link that needs some other sign-in stops the request and says so.

## v0.4.10 (2026-10-19)

- Update in the corner of the meeting list shows within an hour of a new version, no longer the next day: GitHub is asked about the newest version once an hour instead of once a day.
- An item under To confirm that was answered elsewhere (a voice named under People) leaves the side panel even while a Fix box is open on another item.

## v0.4.9 (2026-10-19)

- Usage (用量統計), in the meeting window above the version and in the menu-bar panel between All Meetings and Settings, shows a month by day or by project: meetings and minutes of audio, AI runs (write-ups and edits) with their minutes and tokens, Google requests, emails sent, and disk. A day with a run stopped by the AI's usage limit says so. A project opens to its meetings, and a meeting opens from there.
- The disk tile shows the meetings, the speech-to-text model and Vinutes' own program apart, so it shows whether deleting old meetings frees much space.
- Each AI is asked for a short report after it runs, so its tokens can be counted. The words the window shows and the meeting's log are the same as before; when the AI reports an error, the log also keeps its report.
- Meetings recorded before this version are filled in once from their logs: AI runs and their minutes, minutes of audio and mail sent. Tokens and Google requests were not written down then; those days carry a Filled in tag.
- What is counted stays on the Mac, in ~/.config/vin-meeting-minutes-zh/usage/, as meeting ids, project names and numbers: no meeting titles, people's names or addresses.

## v0.4.8 (2026-10-19)

- An item under To confirm now goes once you have sent a Fix and the AI has answered, also when the AI finds the minutes already right. Before, the item came back.
- A To confirm line about one voice (Speaker B …, Speaker C …) goes once that voice is named or removed under People, and Fix with a name on it names the voice.
- A sentence typed into the Fix box goes to the AI but is no longer learned as the word: only a name or a term is learned.

## v0.4.7 (2026-10-19)

- Typing Chinese with Zhuyin or another input method, the Enter that picks a word no longer sends what is in the box under the minutes. A second Enter while the first sentence is on its way doesn't send it twice either.
- While the AI is changing the minutes, the box stays open. What you send meanwhile waits under To change and goes to the AI one after another, each answer showing as it comes in; ✕ takes a waiting one off. Opening another meeting or closing the window doesn't stop them. Before, the box was greyed out until the AI was done.
- A screenshot pasted into the box (⌘V) shows small above it and goes to the AI with your sentence, so it can see what you mean. It no longer becomes an attachment in section 8 of the minutes; the picture button beside the box still adds pictures there.
- Each item under To confirm has Fix and Skip beside Looks right. Fix opens a box that starts from the guess: what you type goes to the AI, the minutes change to it, and the right word is learned. Skip takes the item off and learns nothing. Before, a wrong guess could only be confirmed, which taught Vinutes the wrong word.
- Under People, a voice's menu ends with Remove Speaker C (or whichever letter), for a voice that is no one: the recording split one person in two, or picked up a noise. Its lines in the transcript keep their words without a speaker, the To confirm items about it go too, and Undo brings it back.

## v0.4.6 (2026-10-19)

- The minutes put the slides shown in a meeting in Meeting Details, right under the attendees, as Slides: [deck title](link), so readers find them first. When the AI can't find the link it writes Slides: [__], which shows under To fill in until someone pastes the link. Other files stay on their own Materials line.

## v0.4.5 (2026-10-19)

- Each project has a brief. The gear by the project's name opens Project settings on its first page, Brief: the project's people with what each one does, its terms with what they mean, and a few lines of background. The people are the same list as the People tab; the project's name and moving a meeting are on the second page.
- The AI that writes the minutes reads every project's brief, decides which project the meeting is, and writes names, who does what and terms as that brief has them, putting right the spellings the transcript keeps getting wrong. Before, it knew only the people on the calendar invitation.
- A name in the minutes that the project's brief doesn't have waits under To confirm as New name; Looks right adds the person, with what they do, to the brief.
- The People tab of a meeting with no calendar invitation starts from the attendees the minutes name and the voices you named, no longer from the whole project list. Taking someone off a meeting only says they weren't there; they stay in the project's brief, and the Brief page is where someone leaves the project.
- Looks right on a misheard word, and an edit Vinutes learns, now go into the project's brief; under the AI's note about your edits each word can go to the project brief or to the glossary instead. A meeting without a project still adds words to the glossary.

## v0.4.4 (2026-10-19)

- Item 5 of the setup checklist (the AI that writes the minutes) walks through four steps: pick Claude Code, Codex or Antigravity (each card names the account it needs), Vinutes installs it with its maker's own script, you sign in, and the AI answers one short test. Before, the checklist only opened each AI's install page, and the install was up to you in Terminal.
- Vinutes now asks about the AI's sign-in when it starts too: an AI that is installed but signed out opens the checklist, with Sign in again on item 5. Before, that showed only after a meeting, when its minutes could not be written.
- A recording started while the AI isn't set up still records. The menu-bar panel opens once with a yellow note and Set Up; the transcript is kept, and Write up again makes the minutes once the AI is ready.
- In the AI menu by the prompt box, an AI that isn't installed or signed in opens these steps for it. Before, it was greyed out and could not be picked.
- An AI installed from the checklist is connected to your meetings right away, the way install.sh connects the AI tools already on the Mac.
- The README no longer asks you to install an AI before installing Vinutes.
- install.sh downloads one small file from the counter on GitHub after it installs or updates the app, so its download count shows roughly how many Macs use Vinutes. Nothing about the Mac or its user is sent. A file named no-count in ~/.config/vin-meeting-minutes-zh (or VINUTES_NO_COUNT=1) leaves a Mac out.

## v0.4.3 (2026-10-18)

- The README shows the menu-bar panel, the meeting window and the floating bar with live captions (English, made-up meetings; docs/screenshots/demo_home.py makes those meetings again for new pictures).
- While recording, the meeting being recorded no longer shows up among the panel's recent meetings, and Pause has no blue ring around it when the panel opens.
- The times in the panel's recent meetings line up, whatever symbol each meeting has.

## v0.4.2 (2026-10-18)

- The menu-bar icon opens a panel instead of a menu. In the middle is a big round button: red with a white dot to start recording, white with a red ring and a red square to stop it (⌃⌥R still does both). While recording, the panel shows how long it has run with the level bars, and Pause.
- Under it are the last three meetings, then All Meetings (opens the meeting list), Settings and Quit in three equal buttons. Settings has the setup checklist, open at login, the two languages and the recordings folder.
- The bottom line shows the version. When GitHub has a newer one, Update to … sits beside it (not while recording).
- The Vinutes line at the top of the old menu, which did nothing when clicked, is gone, and so are More… and Discard this recording; a wrong recording is deleted from the meeting list.

## v0.4.1 (2026-10-18)

- Updating Vinutes no longer asks again for the microphone and the Mac's sound. The installer now signs the app with a certificate of its own, made once in the login keychain (Vinutes Local Signing), instead of a new ad hoc signature every time. The first update with this change asks one last time. The certificate's key can't be exported, but a program running as you could use it to sign itself as Vinutes and get the same permissions; remove the certificate in Keychain Access to go back to asking after every update.
- The tabs at the top of the right column are underlined tabs: the one you are on is blue with a line under it, the others light up under the pointer, and their numbers sit in small round badges. In Chinese they read 待處理, 人員 and 紀錄 (was 操作紀錄).

## v0.4.0 (2026-10-18)

Online meetings are recorded with the other side's voices, also with headphones on (issue #3).

- A recording now has the microphone and the sound the Mac plays, mixed into the same file, so a Meet, Teams, Zoom or LINE call is in the transcript and the minutes even when you wear headphones or AirPods. Sound Vinutes itself plays (a recording in the meeting window) is left out.
- The first recording after this version asks once to let Vinutes record the Mac's sound (macOS 14.2 and later). If you don't allow it, or on an older Mac, Vinutes records the microphone only, as before.
- Other sounds the Mac plays during the meeting (music, notification sounds) are recorded too.
- Plugging in or taking off headphones, or AirPods connecting, mid-meeting: Vinutes keeps recording both, on the new microphone and output.

Claude Code can look things up in your meetings, and change them when you ask (issue #4).

- Installing or updating Vinutes connects it to the AI tools on the Mac: Claude Code, Codex, Gemini CLI, Claude's desktop app, Antigravity and Cursor (the last three after a restart). Their other settings stay as they were; a tool installed later is connected by running scripts/connect_agents.py.
- Claude Code (or any of them), opened in any folder, then searches the minutes and transcripts, reads a meeting, lists projects and open action items, and answers with the meeting's date and title. Archived meetings come up only when named.
- When you ask it to, it names a voice, adds a paragraph to 八、補充資訊, changes words in the minutes (words that appear exactly once), sets the tags or moves a meeting to a project. The Google Doc follows, and 操作紀錄 says Claude Code made the change. It can't delete a meeting or send mail.
- When the minutes were already mailed, Claude Code is told so: the people who got them see the new text in the Doc, without a new mail.

Each meeting shows which project it belongs to, and can carry tags.

- In the list, a meeting's icon is the first character of its project on a colour of its own, the same colour every time. A meeting without a project shows an empty dashed circle. Meetings still being written up and ones that failed keep their own icons, and "Not finished" is in red.
- Tags sit under the path at the top of a meeting: remove one with its ×, or type a new one with Add tag. Claude suggests a few when it writes the minutes, shown dashed; a suggestion is on the meeting only once you add it, and suggestions go away when the minutes are sent.
- The list shows each meeting's tags. Pick one in the new Tags menu, or click a tag on a meeting, to see only the meetings with it. Search finds tags too.
- The gear beside the project name opens Project settings: rename the project (every meeting of it gets the new name; a name another project already uses puts the two together), or move this meeting to another project or a new one.
- Claude's next minutes see the project names and tags you chose, so a series keeps them.
- The box of what Claude learned from your edits is two lines high and scrolls (Expand shows six), and it goes away 5 seconds after something new is learned, unless the pointer is on it; 操作紀錄 keeps every line.

The meeting window is easier to start with and has more room for the Doc.

- Before the first meeting is recorded, the window shows Record your first meeting with a Start recording button and the shortcut ⌃⌥R. The new recording shows up in the list as soon as it starts.
- Send email is at the right of the top row. Once the minutes are sent, it becomes "Sent to N people" (the time and format show when you point at it), and the bottom row is gone unless a recording is playing.
- 待補充 and 待確認 are one tab, 待處理, with one number; each card says which it is.
- The People tab shows each voice in the recording with a menu of who it is. The menu starts on the name the AI guessed, and the minutes already use it (a guess is written in when the minutes are, and the voice is not remembered from a guess); pick someone else, or type a name under 其他人⋯, and the minutes and the mail change at once where that voice is meant (講者 B, or the name it was given there), while the same name said about someone else stays; Vinutes remembers that voice for the next meeting. Two voices the AI guessed as the same person keep their letters until you pick. ▶ 聽錄音 plays that person's stretch and stops. The people invited who didn't speak are listed under it. The names offered come from the meeting's calendar invitation (an ERP room booking's invitees come through it), the project's own list from earlier meetings, and the minutes' 與會人員 line, which follows the list.
- When the AI has used up its limit, the window says when it is back (明天中午 12 點) instead of only that the change failed.
- The number of meetings shown is beside the list's title, 所有會議記錄 (2), instead of on a row of its own.
- ⌘V in the box where you ask Claude adds a picture on the clipboard (a screenshot, an image copied from a page, a picture file copied in Finder), the same as one chosen with the picture button; text still pastes as text.
- The quick buttons (精簡摘要, 完整詳盡 and the rest) are under the box where you ask Claude, and the ＋ menu opens upward like the AI menu.

The minutes are filed under the right meeting.

- Only a calendar event you are invited to (and haven't declined) counts as the meeting you recorded, and the one that overlaps the recording most wins. Room bookings on a shared company calendar that you are not on are only offered to the AI as maybes, to use when the transcript is plainly about them.
- The next meeting of the same series is looked up in the next four weeks, so the minutes give its real date instead of one heard in the transcript.
- A later recording of the same series is given the name and project used before.

The floating bar shows that the recording is running, and can show live captions.

- The red dot is now five small red bars that jump with how loud the room is, so a glance shows both that the recording runs and that the microphone hears. They lie flat and turn orange while paused.
- CC on the floating bar turns live captions on or off (macOS 26 and later); Vinutes remembers the choice. The captions are one line under the bar and follow it: purple words with a white edge and no background, shown as soon as they are heard, the newest on the right and older words fading out on the left.
- Captions come from Apple's transcriber on the Mac itself; nothing is sent anywhere, and they are not written into the transcript or the minutes. The arrow next to CC picks the language (Chinese, English, Japanese, Korean, Spanish, French); each recording starts in the meeting language from Settings. The first time a language is used, the Mac downloads it once.
- The captions run in a helper of their own that reads the recording file, so they can't stop or spoil the recording. What they did is logged to ~/Library/Logs/Vinutes/captions.log.

Vinutes keeps logs, to find out why something went wrong.

- ~/Library/Logs/Vinutes/ holds app.log (starting and quitting, recording started, paused, stopped or discarded, the shortcuts, the microphone permission, the meeting window and each thing done in it, every script run with how long it took and how it ended, every error shown), scripts.log (each run of a script, and the traceback when one crashes) and captions.log. Console.app shows them too.
- They hold what happened, never the transcript, the minutes, what you typed, mail text or addresses.
- Each log stays under 5 MB; past that it becomes an .1 file that replaces the older one, so a log never takes more than 10 MB.

## v0.3.0 (2026-10-16)

Meetings can be archived and deleted from the list.

- Select, beside the list's title, puts a checkbox on each meeting; Select all checks every meeting the list shows. Archive and Delete at the bottom act on the checked ones. Right-clicking a meeting offers the same two for that meeting, or for all the checked ones when it is one of them.
- An archived meeting leaves the list and the menu bar's recent meetings, and is shown under Archived in the project picker, where Unarchive brings it back.
- Delete asks first, listing the meetings. The recording, transcript and minutes (with their picture copies) go to the Mac's Trash, and the Google Doc and the files the meeting attached to Google Drive's trash, whether or not the minutes were sent. Meetings of one series share a Drive folder for attachments; it stays as long as another meeting uses it. A meeting that was sent to others is marked in the dialog, with a warning that they can no longer read the Doc.
- Offline, nothing is deleted and the dialog says so; with several meetings picked, the first failure stops the rest. A meeting still being written up can't be archived or deleted.

## v0.2.0 (2026-10-16)

Vinutes speaks English, with Traditional Chinese as the second language.

- The menu bar, the meeting window, notifications and messages follow the Mac's language. Change it under Settings > App Language in the menu bar (Same as Mac, English or 繁體中文), or with English／中文 at the top of the setup checklist.
- People who used Vinutes before this version stay in Chinese, even on an English Mac.
- Each recording's language is detected from its start, middle and end. Settings > Meeting Language can fix it to English or Chinese instead.
- English meetings get English minutes, with the same eight sections as Chinese ones; Chinese meetings get Chinese minutes as before. A meeting in another language gets minutes in the app's language, and its transcript keeps the original words.
- The email to attendees is in the minutes' language. Unnamed voices are "Speaker A" in English and 「講者 A」 in Chinese.
- The README lists how well each language is recognised; a Chinese README is added.
- Earlier meetings are not rewritten: switching the language changes the app's words only.

## v0.1.0 (2026-10-15)

First release as its own repository. Until now the app lived inside the vin-meeting-minutes-zh skill under the name 「Vin 會議記錄助手」.

- The app is now called Vinutes. Installing it removes the old app; macOS asks for the microphone again, and "open at login" has to be turned on again from the menu.
- Version numbers and the update button follow this repository.
- Settings, Google sign-in and recordings stay where they were, so nothing has to be set up again.
