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
- Three-strike counter, reset control, and steal-the-round-pot award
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
  turn order and strike/steal flow are not yet enforced by the app.
- All-teams-answer is currently a host-led format; answer collection from
  teams is intentionally not automated.
- Survey answer scoring is one-click: reveal an answer, choose the team, and
  award its assigned points. Each answer can only be awarded once per round.
- Manual host awards remain available for discretionary points.
- Strike counter supports three strikes and reset. The steal control awards
  the sum of the round's answer values to the selected team and closes the round.
- Game history records each game's teams, totals and rankings in SQLite.
- The TV page refreshes every second. The host can switch between the
  answer board and full-screen team standings in the same TV window.
  Closing a round (or awarding a steal) shows standings; starting a new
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
