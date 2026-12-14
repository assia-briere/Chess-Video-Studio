"""Chess Video Studio: find games first, analyze only the game you choose."""
import argparse
import calendar
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

import requests

BASE = Path(__file__).resolve().parent
VIDEOS = BASE / 'videos'
HISTORY = BASE / 'video_history.json'
LAST_SEARCH = BASE / 'last_search.json'
SELECTED = BASE / 'selected_game.json'
USERNAME = 'ennouini'
API = f'https://api.chess.com/pub/player/{USERNAME}/games'
GENERATOR = BASE / 'generate_video_sounds.py'


def read_json(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def game_id(game):
    url = game.get('url', '')
    match = re.search(r'/game/(?:live|daily)/(\d+)(?:[/?#]|$)', url)
    return match.group(1) if match else hashlib.sha256((url or game.get('pgn', '')).encode()).hexdigest()[:16]


def local_timestamp(raw):
    # Chess.com end_time is UTC Unix time. Convert to the computer's local time.
    stamp = raw.get('end_time')
    if stamp is not None:
        return datetime.fromtimestamp(float(stamp)).astimezone()
    # Fallback for unusual records: PGN start time (not necessarily end time).
    pgn = raw.get('pgn', '')
    day = re.search(r'^\[UTCDate "(\d{4}\.\d{2}\.\d{2})"\]', pgn, re.M)
    clock = re.search(r'^\[UTCTime "(\d{2}:\d{2}:\d{2})"\]', pgn, re.M)
    if day and clock:
        return datetime.strptime(day.group(1)+' '+clock.group(1), '%Y.%m.%d %H:%M:%S').replace(tzinfo=timezone.utc).astimezone()
    return None


def normalize(raw):
    white, black = raw.get('white', {}), raw.get('black', {})
    if white.get('username', '').casefold() == USERNAME.casefold():
        player, opponent, color = white, black, 'white'
    elif black.get('username', '').casefold() == USERNAME.casefold():
        player, opponent, color = black, white, 'black'
    else:
        return None
    stamp = local_timestamp(raw)
    result = player.get('result', '?')
    draw_reasons = {'agreed', 'repetition', 'stalemate', 'insufficient', '50move', 'timevsinsufficient'}
    status = 'WIN' if result == 'win' else ('DRAW' if result in draw_reasons else ('LOSS' if opponent.get('result') == 'win' else 'OTHER'))
    return {'game_id': game_id(raw), 'opponent': opponent.get('username', '?'),
            'color': color, 'rating': player.get('rating'), 'opponent_rating': opponent.get('rating'),
            'result': status, 'result_reason': result, 'rules': raw.get('rules', 'chess'),
            'time_class': raw.get('time_class', '?'), 'time_control': raw.get('time_control', '?'),
            'game_date': stamp.date().isoformat() if stamp else '',
            'game_time': stamp.strftime('%H:%M:%S') if stamp else '',
            'end_time': raw.get('end_time'), 'timestamp_basis': 'end' if raw.get('end_time') is not None else 'start',
            'url': raw.get('url', ''), 'pgn': raw.get('pgn', '')}


def utc_months(first, last):
    # Archive boundaries are UTC. Include adjacent UTC months when local dates cross them.
    a = datetime.combine(first, datetime.min.time()).astimezone(timezone.utc).date()
    b = (datetime.combine(last + timedelta(days=1), datetime.min.time()).astimezone(timezone.utc) - timedelta(microseconds=1)).date()
    y, m = a.year, a.month
    while (y, m) <= (b.year, b.month):
        yield y, m
        y, m = (y+1, 1) if m == 12 else (y, m+1)


class ChessAPI:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({'User-Agent': 'ChessVideoProject/1.0'})
        self.cache = {}

    def get(self, url):
        response = self.session.get(url, timeout=40)
        response.raise_for_status()
        return response.json()

    def archives(self):
        periods = set()
        for url in self.get(API+'/archives')['archives']:
            m = re.search(r'/games/(\d{4})/(\d{2})/?$', url)
            if m:
                periods.add((int(m[1]), int(m[2])))
        return periods

    def month(self, year, month):
        key = year, month
        now = datetime.now(timezone.utc)
        # Refresh current month on every search; reuse past months during this session.
        if key not in self.cache or key >= (now.year, now.month):
            raw = self.get(f'{API}/{year:04d}/{month:02d}')['games']
            self.cache[key] = [g for item in raw if (g := normalize(item)) is not None]
        return self.cache[key]

    def search(self, first=None, last=None, opponent=''):
        available = self.archives()
        periods = sorted(available.intersection(utc_months(first, last)) if first else available, reverse=True)
        found = {}
        for index, (year, month) in enumerate(periods, 1):
            print(f'Loading {year}-{month:02d} ({index}/{len(periods)})...', flush=True)
            for g in self.month(year, month):
                if first and not (first.isoformat() <= g['game_date'] <= last.isoformat()):
                    continue
                if opponent and opponent.casefold() not in g['opponent'].casefold():
                    continue
                found[g['game_id']] = g
        return sorted(found.values(), key=lambda g: (g['game_date'], g['game_time'], g['game_id']), reverse=True)


def valid_video(path):
    return path.is_file() and path.stat().st_size > 0


def known_video(game, history):
    gid = game['game_id']
    return (any(str(h.get('game_id')) == gid and h.get('file') and valid_video(BASE / h['file']) for h in history)
            or any(valid_video(p) for p in VIDEOS.glob(f'*_{gid}_SOUNDS*.mp4')))


def show_history():
    records = sorted(read_json(HISTORY, []), key=lambda h: h.get('generated_at', ''), reverse=True)
    print('\n===== VIDEO HISTORY | newest first =====')
    tracked = set()
    for h in records:
        if not h.get('file'):
            continue
        p = BASE / h['file']
        tracked.add(p.resolve())
        print(f"{h.get('generated_at', '')[:19]} | {h.get('opponent', '?')} | Game: {h.get('game_date', '?')} | {'AVAILABLE' if valid_video(p) else 'MISSING'}")
        print(f"  {h['file']} | {h.get('url', '')}")
    other = sorted((p for p in VIDEOS.glob('*.mp4') if valid_video(p) and p.resolve() not in tracked), key=lambda p: p.stat().st_mtime, reverse=True)
    if other:
        print('\nExisting exports without an exact history record:')
        for p in other:
            print(datetime.fromtimestamp(p.stat().st_mtime).strftime('%Y-%m-%d %H:%M'), '|', p.name)
    if not records and not other:
        print('No exports yet.')
    input('\nEnter to return...')


def output_path(game):
    VIDEOS.mkdir(exist_ok=True)
    opponent = re.sub(r'[^a-zA-Z0-9_-]', '', game['opponent']) or 'opponent'
    stem = f'ENNOUINI_vs_{opponent}_{game["game_id"]}_SOUNDS'
    path = VIDEOS / (stem + '.mp4')
    i = 2
    while path.exists():
        path = VIDEOS / f'{stem}_{i:02d}.mp4'
        i += 1
    return path


def generate(game):
    if game.get('rules') != 'chess' or not game.get('pgn'):
        print('This game cannot be rendered by the standard chess generator.')
        return False
    history = read_json(HISTORY, [])
    if known_video(game, history) and input('Already exported. Generate a new version? [y/N]: ').strip().lower() != 'y':
        return False
    if not GENERATOR.is_file():
        raise FileNotFoundError(GENERATOR)
    if not (BASE / 'stockfish.exe').is_file():
        raise FileNotFoundError(BASE / 'stockfish.exe')
    output = output_path(game)
    write_json(SELECTED, game)
    print('\nSelected:', game['opponent'], '|', game['game_date'], '|', game['result'], '|', game['url'], flush=True)
    print('Stockfish will analyze this game only.', flush=True)
    try:
        subprocess.run([sys.executable, str(GENERATOR), str(SELECTED), str(output)], cwd=BASE, check=True)
    except subprocess.CalledProcessError as e:
        print(f'Generation failed (exit {e.returncode}). No history recorded.')
        return False
    if not valid_video(output):
        print('Expected video not found; no history recorded.')
        return False
    history.append({'game_id': game['game_id'], 'opponent': game['opponent'], 'game_date': game['game_date'],
                    'result': game['result'], 'url': game['url'], 'generated_at': datetime.now().astimezone().isoformat(timespec='seconds'),
                    'file': output.relative_to(BASE).as_posix()})
    write_json(HISTORY, history)
    print('VIDEO READY:', output)
    return True


def choose_games(games, title):
    if not games:
        print(f'\n{title}: no completed games found.')
        return
    page_size = 25
    page = 0
    while True:
        history = read_json(HISTORY, [])
        first = page * page_size
        print(f'\n===== {title} | {len(games)} games | page {page+1}/{(len(games)+page_size-1)//page_size} =====')
        print(f'{"No.":>4} {"Date":<10} {"Time":<8} {"Opponent":<23} {"Color":<6} {"Result":<6} {"Mode":<8} Status')
        for i, g in enumerate(games[first:first+page_size], first+1):
            status = ('UNSUPPORTED' if g['rules'] != 'chess' or not g['pgn'] else 'DONE' if known_video(g, history) else 'NEW')
            print(f'{i:>4} {g["game_date"]:<10} {g["game_time"]:<8} {g["opponent"][:23]:<23} {g["color"]:<6} {g["result"]:<6} {g["time_class"]:<8} [{status}]')
        pick = input('\nGame number | N next page | P previous | H history | Q back: ').strip().lower()
        if pick == 'q':
            return
        if pick == 'n':
            page = min(page+1, (len(games)-1)//page_size)
        elif pick == 'p':
            page = max(0, page-1)
        elif pick == 'h':
            show_history()
        elif pick.isdigit() and 1 <= int(pick) <= len(games):
            generate(games[int(pick)-1])
        else:
            print('Invalid choice.')


def search_and_show(api, title, first=None, last=None, opponent=''):
    games = api.search(first, last, opponent)
    write_json(LAST_SEARCH, {'title': title, 'games': games})
    choose_games(games, title)


def month_range(text):
    if not re.fullmatch(r'\d{4}-\d{2}', text):
        raise ValueError('Use YYYY-MM, e.g. 2026-12.')
    y, m = map(int, text.split('-'))
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cached', action='store_true', help='Open last search without calling the API')
    args = parser.parse_args()
    api = ChessAPI()
    if args.cached:
        cached = read_json(LAST_SEARCH, {})
        choose_games(cached.get('games', []), cached.get('title', 'LAST SEARCH'))
    else:
        today = date.today()
        print(f'ENNOUINI | Local date: {today.isoformat()}')
        try:
            search_and_show(api, f'TODAY {today}', today, today)
        except (requests.RequestException, OSError, ValueError, KeyError) as exc:
            print('Today search failed:', exc)
    while True:
        print(f'\n===== ENNOUINI - CHESS VIDEO STUDIO | {date.today()} =====\n1. Today\'s games\n2. Search by opponent name\n3. Search by exact date\n4. Search by year and month\n5. Last search (offline)\n6. Video history\nQ. Exit')
        choice = input('Your choice: ').strip().lower()
        try:
            if choice == '1':
                today = date.today()
                search_and_show(api, f'TODAY {today}', today, today)
            elif choice == '2':
                name = input('Opponent username (full or partial, Enter to cancel): ').strip()
                if not name:
                    continue
                scope = input('Optional year-month YYYY-MM (Enter = all archives): ').strip()
                first, last = month_range(scope) if scope else (None, None)
                search_and_show(api, f'OPPONENT {name} | {scope or "ALL ARCHIVES"}', first, last, name)
            elif choice == '3':
                text = input('Date YYYY-MM-DD (Enter to cancel): ').strip()
                if text:
                    day = date.fromisoformat(text)
                    search_and_show(api, f'DATE {day}', day, day)
            elif choice == '4':
                text = input('Year and month YYYY-MM (Enter to cancel): ').strip()
                if text:
                    first, last = month_range(text)
                    search_and_show(api, f'MONTH {text}', first, last)
            elif choice == '5':
                cached = read_json(LAST_SEARCH, {})
                choose_games(cached.get('games', []), cached.get('title', 'LAST SEARCH'))
            elif choice == '6':
                show_history()
            elif choice == 'q':
                return
            else:
                print('Invalid choice.')
        except (requests.RequestException, OSError, ValueError, KeyError) as exc:
            print('Operation failed:', exc)


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print('\nStopped.')
