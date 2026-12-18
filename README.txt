BAR FEUD - LOCAL WINDOWS HOSTED GAME
====================================

WHAT THIS IS
A first working version of a human-hosted Family Feud-style bar game.
It runs locally on a Windows laptop. No cloud subscription or player phones
are required. The host reveals answers and awards points manually. Scoring,
team totals and rankings are calculated by the app.

FEATURES IN THIS VERSION
- Unlimited teams per game (limited only by your computer/display space)
- Multiple rounds
- All-teams-answer and traditional-turn round labels
- Survey-point and manual-award scoring
- Add/edit/delete survey questions and answers
- SQLite database stored in family_feud.db
- Excel import and export
- Separate host console and TV display
- Manual answer reveal/hide
- One-click survey-answer scoring: reveal an answer, select the team, award its survey points
- Manual host awards and score adjustments
- Persistent game history with saved team totals and rankings

INSTALLATION
1. Install Python 3.10 or newer from https://www.python.org/downloads/
   During setup, enable "Add Python to PATH".
2. Extract this ZIP to a folder on your Windows laptop.
3. Double-click START_BAR_FEUD.bat.
4. A browser opens at http://127.0.0.1:5000.
5. Create a game, add teams, and open the TV display in a second browser
   window. Drag that window to the TV and press F11 for full screen.

EXCEL QUESTION DATABASE
Use the "Download Excel template" button in Question Database.
Required columns:
Category | Question | Answer | Points

Repeat the question on each answer row. Example:
Bar | Name a drink ordered at a bar | Beer | 40
Bar | Name a drink ordered at a bar | Wine | 25

NOTES / CURRENT LIMITATIONS
- This is a functional starter application, not a polished commercial release.
- "Traditional team turns" is currently stored as a round setting; host-led
  turn order is not yet enforced by the app.
- All-teams-answer is currently a host-led format; answer collection from
  teams is intentionally not automated.
- Survey answer scoring is one-click: reveal an answer, choose the team, and
  award its assigned points. Each answer can only be awarded once per round.
- Manual host awards remain available for discretionary points.
- Game history records each game's teams, totals and rankings in SQLite.
- The TV page refreshes every second. The host can switch between the
  answer board and full-screen team standings in the same TV window.
  Closing a round shows standings; starting a new
  round returns to the answer board. Reveal all does not switch screens.
- There is no authentication because this is intended for one local host
  computer. Do not expose it directly to the public internet.
- Back up family_feud.db regularly. It contains your questions and game data.

BACKUP
Close the app and copy family_feud.db to a safe location.

STOP
Close the command window running the application.

POPULARITY SCORING
The existing Points field is the survey popularity count and the score awarded.
Answers are ranked by descending points on the host, TV, database editor and export.
Equal counts retain their original order. New rounds copy the current database values;
existing round scores are not recalculated. Historical response collection is not included.

Answer display limits: Set a number on each saved question (0 = all). Override it before starting a round. Only the highest popularity answers are copied to the round; other database answers remain intact. Existing questions default to all. Excel imports default to all; exports retain all answers but do not include the display setting. Manually adding a round answer can extend the board.

TEAM RESPONSES: Select a team, then click an existing answer or enter a new one.
Each distinct answer per team per round adds one to the saved popularity count.
Only answers on the frozen round board earn survey points; manual mode earns none automatically.
All-teams mode allows multiple teams to score the same answer; traditional mode awards it once.
New answers are saved for future rounds without changing the TV board. Reveal separately.

Answer layout: host assignment buttons, host reveal controls and TV board fill the left column first, then the right. Narrow screens use a single column.

VERSION 2.0 — consolidated release
Separate team setup, saved drag-and-drop question order, fast alphabet flip TV animation, response history and Excel export, equivalent-answer merging with aliases. Previous scoring, answer limits, team assignment and column layout retained. Back up your existing database before replacing application files. Existing popularity counts are retained; merging preserves historical awarded scores. Browser runtime not tested in build environment.

Version 2.0.1: Team management now supports adding, renaming and safely removing teams; duplicate names are rejected and teams with scores or responses are protected.

Version 2.0.2: Preserve host scroll position after Reveal, Hide, Reveal all and Hide all; fallback anchor returns to reveal controls.

2.0.3: Drag team names onto answers; per-round maximum answers (0 unlimited), enforced for existing and new responses; assignment scroll preservation.

2.0.4: Move assigned teams between answers or back to team pool; remove via ×; reverse points and popularity, restore answer capacity.

2.0.5: Add unassigned answers directly to the database and host scoring list at zero initial popularity; team submissions increase popularity. TV board stays frozen.

2.0.6: TV question heading uses title case; stored question text and other displays are unchanged.

2.0.7: Saving a team name (button or Enter) restores focus to that team’s name field, with the caret at the end.

2.0.8: Added answers and submitted off-board answers now get zero-point TV reveal slots; existing active-round responses are recovered on startup.

2.0.9: Additional answers score one point per submitting team; scores adjust on assignment/removal. Original board values stay fixed. Traditional mode awards only the first team; manual mode remains manual. Active zero-point slots migrate to dynamic scoring.

Version 2.0.10: Live cumulative popularity scoring for every answer. Each response increments the database count and immediately updates board order and points for all eligible teams. Removing or moving responses reverses counts and scores. Existing active rounds are reconciled on startup. Closed rounds are unchanged. The initial answer limit selects the starting board; submitted additional answers expand it.

Version 2.0.11: TV board capped at the round answer limit; live ranking replaces lower-ranked answers without expanding the board. Host scoring retains all answers. Zero means unlimited. Older rounds recover the saved question limit because prior overrides were not stored; start a new round to apply a different override.

Version 2.0.12: Host TV reveal controls and bulk reveal/hide use the same live ranked answer limit as the TV board. Scoring choices remain unrestricted.

Version 2.0.13: Fix team rename redirect rendering by parsing focus_team in Python rather than Jinja. Preserve cursor restoration.

Version 2.0.14: Wider TV answer and standings boards; long names and answers scale and wrap without overlapping scores.
<<<<<<< HEAD

Version 2.0.15: TV answer and standings boxes grow to fit full text, without maximum width, wrapping or label font shrinking. Hidden answers reserve their full width; very long content can require horizontal scrolling.

Version 2.0.16: Removed strike, reset strikes and steal controls from the host screen. Legacy database fields and routes retained for compatibility.

Version 2.0.17: Center TV standings at intrinsic content width, with aligned ranks and scores and no maximum width. TV answer board unchanged.

Version 2.0.18: TV answer board uses intrinsic content width per column, centered without full-width stretching. Standings unchanged.

Version 2.0.19: New questions and custom rounds default to six displayed answers; new games default to one answer per team. Existing saved settings and explicit zero (unlimited) are preserved.

Version 2.0.20: Both TV answer columns share the width required by the longest answer; compact centered standings retain equal row widths.

Version 2.0.21: Host answer display limit defaults to six per game and persists across rounds and question selection. Zero remains unlimited. Question-specific limits no longer override the host setting.

Version 2.0.22: Select Subway Board or Family Feud rolling reveal in TV screen control. Selection persists per game; existing games default to Subway Board.

Version 2.0.23: Prominent Answer Reveal Style panel at top of host console; explicit Apply reveal style button; version shown in upper-right header on management pages.

Version 2.0.24: Enhanced Family Feud rolling reveal with full-panel 3D rotation, gold sweep and delayed score animation. Subway style unchanged.
=======
>>>>>>> 61f00cfa9be3dae567f8cd6961d4716dd43329a7
