audience: agent

# Key points on top of the minutes (會議重點)

Date: 2026-12-25
Status: approved (the user saw two samples made of a Doc's own tables and said "build it like this")

## Intent / why

A full set of minutes is three to five pages. A colleague who was not there wants the conclusion, what is still open
and what to do by when, and had to read all of it to find them. The minutes sometimes had a chart, but it was a small
picture somewhere inside the text, in fewer than half of the meetings.

## Decided with the user

- It is part of the ordinary minutes: every new meeting gets it, there is no button.
- It is made of the Google Doc's own tables and text, not a picture, so people can edit, copy and search it. The price:
  no rounded corners or icons, and a pie chart becomes a bar chart.
- A bar does not move by itself when someone changes its number in the Doc; the app draws it again after the save.
- What a colleague writes in the block stays.
- Shorter, outside and government versions of the minutes are a separate proposal and not part of this.

## Goals

- The first screen of the Doc answers: what did it come to, what is open, who does what by when.
- Nothing in it that the minutes do not say. A missing item is better than a wrong one.
- It follows the minutes without anyone asking, and never gets in the way of someone typing.

## Non-goals

- Minutes written before this version do not get it.
- The block is no source: editing it does not change the minutes below it.

## Approaches considered

- A. A picture on top (as the chart pictures were). Rejected by the user: nobody can edit or search it.
- B. A chart from Google Sheets linked into the Doc. The Docs API cannot insert one.
- C (chosen). Tables with coloured cells; a bar is a run of no-break spaces with a background colour. One description of
  the tables (`key_points_view.Table`) is written three ways: Word, Docs API requests, HTML.

## How it works

1. `auto_minutes.run`: the minutes are finished and the voices named, then `key_points.make` runs. The AI gets the
   minutes line by line and names the lines each item comes from.
2. `checked`: figures, dates and names must be in those lines, a date compared as a date and a number as a number (the 10
   of 10/7 is no 10 orders). "Tomorrow", "next Friday" and "the 17th" stand for dates too, counted from the day of the
   meeting as the minutes have it. An action item that fails takes its own words from the minutes; any other item is left out.
   Every row of the action items has an item, whatever the AI left out. No headline that holds means no key points at all.
   A date is printed without its day of the week, which would stay behind when somebody moves the date.
3. `verified`: a second run of the AI, which has not seen the first, reads the items against the minutes for meaning.
   No answer means no key points: nothing goes out that nobody checked.
4. The items are kept in `<minutes>.md.points.json`: each has an id for good, the words of the lines it comes from
   (an action item's own row first), and what colleagues typed over it. Beside them, for each table in the Doc: the words it
   was given, its rows, and which item every line is of.
5. After an edit (`points_after_edit`), one background process per meeting (`follow_points`) waits for eight seconds
   without another edit. `follow` puts in at once what takes no judgement: an owner, and a name, a date or a figure that an
   item took from its line as it stands there. When a line changed in words the item leaves out, or lost or gained some,
   the meaning may have changed with them, and `ask_again` has the AI change only the items the edit touched, outside the
   meeting's turn, so the window never waits. The AI is asked too when the edit changes something the comparison passes
   over (a year, a sign in front of a figure, a full stop turned into a question mark: `passed_over`), and when an item put
   together from pieces of its line leaves out the figure that changed (「達成目標」 when 124% becomes 74%).
   All the edits of a line go in at the same time (`put`): when a schedule moves by a week, 10/14 becomes 10/21 and
   10/21 becomes 10/28. When somebody puts the day of the meeting right in the minutes (`meeting_day`), the block has it
   too, and what counts from it (明天) is judged again.
6. `changes` sends the Doc only what differs: words line by line, a table again only when its number of rows changes.
   It sends on top of the revision the minutes know, so a colleague's edit always comes in first. What is sent is written
   down before it goes: when no answer comes back, the next look at the Doc tells whether it arrived (`arrived`).

## What counts as agreed, and as still to do

`lines_of` goes by the headings: the lines under 初步共識 and the rows under 行動方案, or under a heading like them. A
heading, or a title inside the section, that says the opposite (尚未決議, 待確認事項, 已完成事項, 已取消) takes them out
again. So a line that is moved, or whose heading is renamed, changes what it is although its words stay:

- An action nobody sees any more is worse than one too many. So rows are taken out without asking only when their title says
  of all of them that they are done or cancelled (`over`). A title that may say so, or only of some of them (行動方案（暫緩）,
  上次會議追蹤, 已完成與未完成), is for the AI to judge (`Line.doubt`), and until it has, the actions stay.

- There is no end to the ways of saying that something is not agreed (雙方意見整理, 待主管決定事項). When the title over an
  agreement changes, the AI judges it again, unless the new title says that it is agreed and nothing else
  (`agreed_for_sure`). When the AI does not answer, the agreement is left out.
- An open question whose line gets an answer, or moves to the agreements, is for the AI to judge. Only a figure, or
  another name for who decides, goes in at once.
- An agreement goes by its own line. The same words in the discussion do not keep it when that line is changed, deleted
  or moved out from under the agreements.
- A row moved to what is done, or deleted, takes its action item with it.
- A line the AI left out, and that says something else now, is shown to it again: 客戶還沒同意 may have become 客戶已經同意.
- A voice that gets its name (講者 A) has it everywhere at once only when it got one name and no line has the voice any more.
  A row given to somebody else changes that row alone.

A row whose date changes often moves in the same save, since the table is in the order of dates. So `changed_lines` looks for
each changed line in the whole minutes and takes the one most like it: an action item by its title, then by what it is about,
and only then by its place, its dates and its figures. Two rows with one title are told apart by a part of the row that no
other row has, then by who does them.
A name a colleague typed for an action then stays with that action, also when a row like it is put in above or deleted.
Another action written over a row is not the old one, although the same person does it by the same day: what a colleague
did to the old one is not meant for it.

By when an action is to be done is not any date in its row: 整理 9 月訂單報表 has no due date. What the row says by itself
(`due`) counts when a column has it or when a part of the sentence begins with it and says so (10/14 前, by May 5). Further
in, the same words are often about something else: 整理 10/14 前報名的名單, 11/8 前三天, orders placed before May 5. With
anything else the AI decides, and as long as nobody has, the place for the date stays empty. A time the AI has seen in a row
without giving it as the day (10/31 前下單的客人加送贈品) is not put there by the program either when the row is reworded.
While a changed row waits for the AI, the date it had stands only when its lines still bear it out and the words around
every time in them are the same. When only the discussion names the day, those words decide too whether the AI looks at the
action again: a line that says 原訂 10/14，延到 10/21 still has the old day in it.

## What colleagues change in the block

`heard` compares every line with what the Doc was given and keeps the change on the item the line is of:

- Other words (`hand`: what stood there, what they typed) are printed as typed until the minutes change that very thing;
  then the minutes win. When both change different places of one line before the Doc has the first, both go in.
- A line they add is an item of its own (`typed`), and stays where they put it until the minutes say the same thing in the
  same words (`looked_at`). A line they delete stays away (`gone`).
- A person or a date typed for a row covers the actions that row showed, and no later ones.
- Work without a date shows one action per person and counts the others (＋1 件). An action a colleague put in their own
  words is never one of those only counted, and the count stays whatever they do to the line it stands behind: other words,
  no words, or a line of their own under it.
- A table whose rows they changed, or that they deleted, is theirs (`theirs`) and not drawn again. When they delete all of
  them the block is gone for good, also after the whole Doc is uploaded again.

What was tried first and dropped: finding a colleague's words again by the words around them. Two lines that read the same,
or a line that moved, made that put words on the wrong item without a trace.

## When it waits or gives up

- An open comment on a table that has to be drawn again, or a suggestion anywhere in the Doc: that waits.
- The Doc does not have the block as uploaded: it is left alone for good (`gone`), the minutes are still kept in step.
- The Doc cannot be reached, or Google refuses the change: tried again ten minutes later, while the meeting is open.
- The AI gives no answer about an edit: asked again after a minute, an hour, another hour, a day and another day, and then
  with the next edit (`LATER`). From the first missing answer until there is one the block says word for word what is sure and
  leaves out the rest (`settle`, `as_shown`): an action item its row; an agreement and the headline their line, when it is one
  sentence under a title that says agreed, since a second sentence may take the first one back; no figure, chart or open
  question the edit touched. That is only how the items are shown. They wait as they were, with what colleagues typed over
  them, so the answer finds everything in its place, and what a colleague types over the shown words stays on the new ones.
- Minutes that leave as a mail, a Word file or a PDF wait for the AI for 150 seconds at the longest (`points_settled`), then
  the same `settle`. While a meeting is written, the AI has five minutes at the longest.
- Anything that goes wrong in the block itself is written to the meeting's log, and the minutes go on without it
  (`safely`): they are saved, sent and uploaded as if there were no block. The block then rests until the next edit, or for
  an hour (`stumbled`), so an error no rule foresaw does not start a process at every look at the Doc.

## How the block is told from the minutes

`key_points_view.ours`: the paddings of the block's cells are a few twentieths of a point off, a different few for each of
its tables (`MARKS`). Nobody sees that, Google keeps it through the upload and through every edit, and rows, words and
places may change without losing it. So a table a colleague puts above or below the block, or a title of the block typed in
a table of the minutes, stays part of the minutes. A copy somebody makes of one of the block's tables is the minutes' too.
The block's own tables take no part in reading the Doc back into Markdown.

## Checked with

`tests/test_points.py` and `tests/docsim.py` (a stand-in for the Docs API that moves indexes the way Google does), random
mixes of edits on both sides with answers lost on the way, conditions of the code turned round one by one to see whether a
test notices, and by hand on ten real meetings and a private Doc: picking, an edit in the window, an edit in the Doc, words
typed in the block, an open comment, a chart of steps, the whole Doc uploaded again.
