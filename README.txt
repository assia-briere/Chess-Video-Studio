ENNOUINI CHESS VIDEO STUDIO V3

INSTALLATION
1. Back up your current project. Extract the two Python files into it, replacing
   run_chess.py and generate_video_sounds.py. Keep stockfish.exe, sounds/, videos/
   and video_history.json (if it exists).
2. Run: python run_chess.py
   Today's completed games are displayed automatically in local computer time.
   Q returns to the main menu. Search by opponent (full/partial), date YYYY-MM-DD,
   or month YYYY-MM. Select a number to analyze only that game and render it.
   N/P turn result pages; H opens export history.
3. Optional: python run_chess.py --cached opens the last successful search offline.

Dependencies (already installed in the existing project):
python -m pip install requests python-chess pillow imageio imageio-ffmpeg numpy

Required sounds in sounds/: game-start.mp3, game-end.mp3, capture.mp3,
castle.mp3, move-self.mp3, move-opponent.mp3, move-check.mp3, promote.mp3.

The old chess_games.py, select_games.py and analyze_games.py and their JSONs
are no longer used. You may archive them after checking the new workflow.
New files selected_game.json and last_search.json are created automatically.
video_history.json is retained and updated after successful generation only.
Legacy videos without exact game IDs appear in history, but may not be marked DONE.

Only completed games available through Chess.com's public archive API can be found.
Dates use game completion time (local PC timezone); unusual records without end_time
use PGN start time when available. Non-standard chess variants appear in search but
are not rendered. Search across all archives may require many sequential API calls.
Move classifications are custom Stockfish heuristics, not Chess.com's official
review classifications. Confirm rights to any third-party audio before publication.

Validation: syntax checked; filtering tested on 118 previously downloaded games;
selected-game handoff/history/versioning tested with a simulated generator.
Live API calls and full Stockfish/FFmpeg rendering not tested in this environment.
