"""Full-game MP4 with local MP3 sound effects and Stockfish-inspired board badges."""
import io
import json
import os
import subprocess
import wave
import tempfile
import math
import sys
from pathlib import Path

import chess
import chess.pgn
import chess.engine
import imageio_ffmpeg
import imageio.v2 as imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent
WIDTH, HEIGHT, FPS = 1080, 1920, 30
BOARD_X, BOARD_Y, CELL = 60, 480, 120
OUT = BASE / 'videos'
OUT.mkdir(exist_ok=True)

# The studio supplies a single selected game JSON file.
GAME_FILE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else BASE / "selected_game.json"
DEPTH = 12
SHOW_ERRORS = True  # Set False to show only positive badges.
SHOW_BEST = True    # Show a green star for other best moves.
SHOW_INTERESTING = True  # Show !? for strong tactical alternatives.
SHOW_EXCELLENT = True    # Thumbs up
SHOW_GOOD = True         # Checkmark
SHOW_BOOK = True         # Book icon for known opening moves

# A small, curated opening repertoire; not a comprehensive opening database.
OPENING_LINES = (
    'e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7',
    'e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d4',
    'e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Bc5',
    'e4 e5 Nc3 Nc6 Nf3 Nf6 Bc4 Bc5',
    'e4 e5 Nf3 Nc6 Nc3 Nf6 Bc4 Bc5',
    'e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Nf6',
    'e4 e5 f4 exf4 Nf3',
    'e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6',
    'e4 c5 Nf3 Nc6 d4 cxd4 Nxd4',
    'e4 c5 Nc3 Nc6',
    'e4 e6 d4 d5 Nc3 Nf6',
    'e4 c6 d4 d5 Nc3 dxe4 Nxe4',
    'e4 d5 exd5 Qxd5 Nc3',
    'd4 d5 c4 e6 Nc3 Nf6',
    'd4 d5 c4 dxc4 Nf3',
    'd4 Nf6 c4 g6 Nc3 Bg7',
    'd4 Nf6 c4 e6 Nc3 Bb4',
    'd4 d5 Bf4 Nf6 e3',
    'c4 e5 Nc3 Nf6',
    'Nf3 d5 g3 Nf6 Bg2',
)


with GAME_FILE.open(encoding='utf-8') as f:
    game = json.load(f)
if game.get('rules', 'chess') != 'chess':
    raise ValueError('Only standard chess is supported.')
pgn = chess.pgn.read_game(io.StringIO(game['pgn']))
if pgn is None or pgn.errors:
    raise ValueError('Invalid PGN in selected game.')
moves = list(pgn.mainline_moves())
start = 0
end = len(moves)
if not moves:
    raise ValueError('The selected game has no moves.')
board = pgn.board()
# Always orient the board from ENNOUINI's perspective.
PLAYER_COLOR = chess.WHITE if game['color'].lower() == 'white' else chess.BLACK
# The Stockfish highlight only controls pacing, never which moves are shown.
slow_start = max(0, end - 8)
if game.get('selected_highlight'):
    slow_start = max(0, min(end - 1, int(game['selected_highlight']['ply'])))

WIN = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
def font(size, kind='regular'):
    candidates = {
        'regular': [WIN / 'arial.ttf', 'DejaVuSans.ttf'],
        'bold': [WIN / 'arialbd.ttf', 'DejaVuSans-Bold.ttf'],
        'pieces': [WIN / 'seguisym.ttf', 'DejaVuSans.ttf'],
    }[kind]
    for path in candidates:
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            pass
    raise RuntimeError(f'No usable font for {kind}.')

F = { 'small': font(27), 'label': font(33, 'bold'),
      'name': font(40, 'bold'), 'title': font(70, 'bold'),
      'move': font(65, 'bold'), 'piece': font(101, 'pieces'), 'badge': font(38, 'bold') }
BG, PANEL, LIGHT, DARK = '#101822', '#1d2a38', '#ead4b1', '#b58a68'
GOLD, INK, MUTED = '#f3cd75', '#f7f5ee', '#a4b4c5'
GLYPHS = {chess.KING:'\u265a', chess.QUEEN:'\u265b', chess.ROOK:'\u265c',
          chess.BISHOP:'\u265d', chess.KNIGHT:'\u265e', chess.PAWN:'\u265f'}

def center(draw, text, y, face, color=INK):
    draw.text((WIDTH//2, y), str(text), font=face, fill=color, anchor='mm')

def square_xy(sq):
    file = chess.square_file(sq)
    rank = chess.square_rank(sq)
    if PLAYER_COLOR == chess.WHITE:
        col, row = file, 7-rank
    else:
        col, row = 7-file, rank
    return BOARD_X + col*CELL, BOARD_Y + row*CELL

def piece(draw, p, x, y):
    symbol = GLYPHS[p.piece_type]
    fill, outline = ('#fffaf0', '#34373c') if p.color else ('#202730', '#f5e8d6')
    # Center using the actual glyph bounds, not its baseline.
    box = draw.textbbox((0, 0), symbol, font=F['piece'], stroke_width=2)
    draw.text((x-(box[0]+box[2])/2, y-(box[1]+box[3])/2), symbol,
              font=F['piece'], fill=fill, stroke_width=2, stroke_fill=outline)

BADGE_COLORS = {'!!':'#35b9a5', '!':'#78a9c1', '★':'#83b51d',
                'thumb':'#83b51d', 'good':'#83b51d', '!?':'#699c82',
                '??':'#df4945', 'miss':'#df4945', '?':'#ef995a',
                '?!':'#eab51f', 'book':'#d49b7c'}


def draw_badge(d, sq, symbol, scale=1.0):
    x,y = square_xy(sq)
    r = max(1, round(27*scale))
    cx = min(BOARD_X+8*CELL-r-3, x+CELL-7)
    cy = max(BOARD_Y+r+3, y+8)
    d.ellipse((cx-r,cy-r,cx+r,cy+r), fill=BADGE_COLORS[symbol],
              outline='#24332c', width=max(1,round(2*scale)))
    def pt(x,y): return (cx+x*r,cy+y*r)
    def poly(coords, color='white'):
        d.polygon([pt(x,y) for x,y in coords],fill=color)
    def stroke(coords,width=.19,color='white'):
        d.line([pt(x,y) for x,y in coords],fill=color,width=max(1,round(width*r)),joint='curve')
    if symbol == '★':
        poly([(math.sin(i*math.pi/5)*(.78 if i%2==0 else .34),
               -math.cos(i*math.pi/5)*(.78 if i%2==0 else .34)) for i in range(10)])
    elif symbol == 'good':
        stroke([(-.57,.00),(-.19,.40),(.60,-.45)],.25)
    elif symbol == 'miss':
        stroke([(-.46,-.46),(.46,.46)],.24)
        stroke([(-.46,.46),(.46,-.46)],.24)
    elif symbol == 'thumb':
        poly([(-.35,-.08),(-.10,-.33),(.05,-.70),(.24,-.66),(.32,-.46),
              (.23,-.18),(.60,-.18),(.71,-.04),(.55,.53),(.40,.62),(-.35,.54)])
        poly([(-.72,-.10),(-.47,-.10),(-.47,.56),(-.72,.56)])
    elif symbol == 'book':
        poly([(-.70,-.56),(-.27,-.50),(-.06,-.36),(-.06,.59),(-.31,.44),(-.70,.40)])
        poly([(.06,-.36),(.27,-.50),(.70,-.56),(.70,.40),(.31,.44),(.06,.59)])
    else:
        face = font(max(10,round((32 if len(symbol)>1 else 40)*scale)), 'bold')
        d.text((cx,cy),symbol,font=face,fill='white',anchor='mm')

def render(b, title, sub, label, detail, last=None, moving=None, badge=None, badge_scale=1.0):
    im = Image.new('RGB', (WIDTH, HEIGHT), BG)
    d = ImageDraw.Draw(im)
    center(d, 'ENNOUINI  /  FULL GAME', 104, F['label'], GOLD)
    center(d, title, 220, F['title'])
    center(d, sub, 310, F['label'], MUTED)
    # Opponent at the top; ENNOUINI at the bottom, for either color.
    for y, color in [(391, not PLAYER_COLOR), (1500, PLAYER_COLOR)]:
        header = 'White' if color == chess.WHITE else 'Black'
        name = pgn.headers.get(header, header)
        elo = pgn.headers.get(header+'Elo', '?')
        d.rounded_rectangle((60, y-43, 1020, y+43), 18, fill=PANEL)
        d.ellipse((88, y-18, 124, y+18), fill='#f9f7ed' if color else '#20242b', outline='#a4b4c5', width=2)
        d.text((146, y), name[:27], font=F['name'], fill=INK, anchor='lm')
        d.text((988, y), elo, font=F['label'], fill=MUTED, anchor='rm')
    left_file = 0 if PLAYER_COLOR == chess.WHITE else 7
    bottom_rank = 0 if PLAYER_COLOR == chess.WHITE else 7
    for sq in chess.SQUARES:
        x, y = square_xy(sq)
        color = LIGHT if (chess.square_file(sq)+chess.square_rank(sq))%2 else DARK
        if last and sq in (last.from_square, last.to_square):
            color = '#f2df77' if badge and sq == last.to_square else '#d9c16e'
        if b.is_check() and sq == b.king(b.turn):
            color = '#cf7169'
        d.rectangle((x,y,x+CELL-1,y+CELL-1), fill=color)
        if chess.square_file(sq)==left_file:
            d.text((x+5,y+3), str(chess.square_rank(sq)+1), font=F['small'], fill='#283a39')
        if chess.square_rank(sq)==bottom_rank:
            d.text((x+CELL-8,y+CELL-5), chess.FILE_NAMES[chess.square_file(sq)], font=F['small'], fill='#283a39', anchor='rb')
    hidden = set()
    if moving:
        m, t = moving
        hidden.add(m.from_square)
        # Remove the captured pawn during en passant; static final frame is exact.
        if b.is_en_passant(m):
            hidden.add(m.to_square + (-8 if b.turn else 8))
        if b.is_castling(m):
            rank = chess.square_rank(m.from_square)
            king_side = b.is_kingside_castling(m)
            rook_from = chess.square(7 if king_side else 0, rank)
            rook_to = chess.square(5 if king_side else 3, rank)
            hidden.add(rook_from)
    for sq, p in b.piece_map().items():
        if sq not in hidden:
            x, y = square_xy(sq)
            piece(d, p, x+CELL/2, y+CELL/2)
    if moving:
        m, t = moving
        t = t*t*(3-2*t)
        def glide(p, src, dst):
            x1, y1 = square_xy(src); x2, y2 = square_xy(dst)
            piece(d, p, x1+(x2-x1)*t+CELL/2, y1+(y2-y1)*t+CELL/2)
        if b.is_castling(m):
            glide(b.piece_at(rook_from), rook_from, rook_to)
        glide(b.piece_at(m.from_square), m.from_square, m.to_square)
    if badge and last and not moving:
        draw_badge(d, last.to_square, badge, badge_scale)
    center(d, label, 1645, F['move'], GOLD)
    center(d, detail, 1735, F['label'])
    center(d, 'REAL GAME  /  CHESS.COM', 1845, F['small'], MUTED)
    return np.asarray(im)

# Classifications are our own conservative heuristics, not Chess.com ratings.
# The engine compares the played move with the best available move.
MATE_SCORE = 10000
VALUES = {chess.PAWN:100, chess.KNIGHT:320, chess.BISHOP:330,
          chess.ROOK:500, chess.QUEEN:900, chess.KING:0}

def cp(info, color):
    return info['score'].pov(color).score(mate_score=MATE_SCORE)

def material(b, color):
    return sum(v*(len(b.pieces(p,color))-len(b.pieces(p,not color)))
               for p,v in VALUES.items())

def sacrifice(b, sequence, i):
    # Detect an actual accepted piece sacrifice (including after a recapture).
    # This intentionally misses some positional and unaccepted sacrifices.
    if i+1 >= len(sequence):
        return False
    color = b.turn
    before = material(b,color)
    probe = b.copy()
    probe.push(sequence[i])
    reply = sequence[i+1]
    victim = probe.piece_at(reply.to_square)
    if not probe.is_capture(reply) or not victim or victim.color != color or victim.piece_type == chess.PAWN:
        return False
    probe.push(reply)
    if i+2 < len(sequence):
        probe.push(sequence[i+2])
    return before-material(probe,color) >= 200

def classify_game():
    b = pgn.board()
    tags = []
    opening_prefix = []
    opening_lines = [line.split() for line in OPENING_LINES]
    standard_start = b.fen() == chess.Board().fen()
    with chess.engine.SimpleEngine.popen_uci(str(BASE/'stockfish.exe')) as engine:
        engine.configure({'Threads':2, 'Hash':128})
        limit = chess.engine.Limit(depth=DEPTH)
        for i,m in enumerate(moves):
            color = b.turn
            san = b.san(m)
            opening_prefix.append(san)
            book_move = standard_start and any(
                line[:len(opening_prefix)] == opening_prefix
                for line in opening_lines)
            top = engine.analyse(b, limit, multipv=2)
            best = cp(top[0],color)
            best_move = top[0]['pv'][0]
            if m == best_move:
                actual = best
            elif len(top)>1 and m == top[1]['pv'][0]:
                actual = cp(top[1],color)
            else:
                actual = cp(engine.analyse(b,limit,root_moves=[m]),color)
            loss = max(0,best-actual)
            gap = best-cp(top[1],color) if len(top)>1 else 0
            tag = None
            # Avoid treating different lengths of a winning forced mate as blunders.
            both_mates = best > 9000 and actual > 9000
            if both_mates:
                loss = 0
            if (i>=8 and loss<=25 and actual>=-25 and best<9000
                and best<500 and sacrifice(b,moves,i)):
                tag = '!!'
            elif (i>=8 and m==best_move and len(top)>1 and gap>=120
                  and actual>=-50 and not both_mates and best<9000):
                tag = '!'
            elif (i>=8 and m==best_move and len(top)>1 and gap>=120
                  and best>9000 and cp(top[1],color)<9000):
                tag = '!'
            elif SHOW_ERRORS and not both_mates:
                # Missed win: a winning position becomes non-winning.
                if best >= 250 and actual <= 80 and loss >= 200:
                    tag = 'miss'
                elif best > -700:
                    if loss>=250: tag='??'
                    elif loss>=120: tag='?'
                    elif loss>=60: tag='?!'
            if not tag and SHOW_BOOK and book_move:
                tag = 'book'
            # Interesting: a non-best tactical alternative with little loss.
            if (not tag and SHOW_INTERESTING and i >= 8 and m != best_move
                and loss <= 35 and actual >= -50 and abs(best) < 9000
                and abs(actual) < 9000):
                victim = b.piece_at(m.to_square)
                tactical = (b.gives_check(m) or bool(m.promotion)
                            or (b.is_capture(m) and victim is not None
                                and victim.piece_type != chess.PAWN)
                            or sacrifice(b, moves, i))
                if tactical:
                    tag = '!?' 
            if not tag and SHOW_BEST and m==best_move:
                tag='★'
            if not tag and m!=best_move:
                if SHOW_EXCELLENT and loss<=25:
                    tag='thumb'
                elif SHOW_GOOD and loss<60:
                    tag='good'
            # Checkmate itself is not automatically a brilliant move.
            b.push(m)
            tags.append(tag)
            print(f'Analysis {i+1}/{end}: {san} {tag or ""} (loss {loss} cp)',flush=True)
    return tags

# Load local MP3 effects. No online download, voice-over or music.
SR = 44100
VOLUME = 0.8  # 0.0 = mute, 1.0 = original volume
SOUND_DIR = BASE / "sounds"
SOUND_NAMES = (
    "game-start", "game-end", "capture", "castle",
    "move-self", "move-opponent", "move-check", "promote"
)

def load_sounds():
    missing = [name + ".mp3" for name in SOUND_NAMES
               if not (SOUND_DIR / (name + ".mp3")).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing files in {SOUND_DIR}: " + ", ".join(missing))
    sounds = {}
    for name in SOUND_NAMES:
        path = SOUND_DIR / (name + ".mp3")
        try:
            data = subprocess.check_output([
                imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
                "-i", str(path), "-vn", "-f", "f32le", "-acodec", "pcm_f32le",
                "-ac", "1", "-ar", str(SR), "pipe:1"
            ], stderr=subprocess.PIPE)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"Cannot decode {path}: {exc.stderr.decode(errors='replace')}") from exc
        sample = np.frombuffer(data, dtype="<f4").copy()
        if not sample.size or not np.all(np.isfinite(sample)):
            raise ValueError(f"Invalid audio: {path}")
        sounds[name] = sample * VOLUME
        print(f"Sound loaded: {path.name} ({len(sample)/SR:.2f} s)")
    return sounds

SOUNDS = load_sounds()


class Timeline:
    def __init__(self,writer):
        self.writer=writer
        self.frames=0
        self.events=[]
    def add(self,frame,n=1):
        for _ in range(n):
            self.writer.append_data(frame)
        self.frames+=n
    def hold(self,frame,seconds):
        self.add(frame,round(seconds*FPS))
    def play(self,kind,delay=0.0):
        self.events.append((self.frames+round(delay*FPS),kind))
    def write_audio(self,path):
        audio=np.zeros(round(self.frames*SR/FPS),dtype=np.float32)
        for frame,kind in self.events:
            start=round(frame*SR/FPS)
            if start >= len(audio):
                continue
            sample=SOUNDS[kind][:len(audio)-start]
            audio[start:start+len(sample)]+=sample
        with wave.open(str(path),'wb') as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR)
            f.writeframes((np.clip(audio,-1,1)*32767).astype('<i2').tobytes())

safe_name = ''.join(c for c in game['opponent'] if c.isalnum() or c in '-_') or 'opponent'
# Optional output path supplied by the studio. Direct runs also avoid overwriting.
if len(sys.argv) > 2:
    output = Path(sys.argv[2]).resolve()
    if output.parent != OUT.resolve() or output.suffix.lower() != '.mp4':
        raise ValueError('Output must be an MP4 inside videos/.')
    if output.exists():
        raise FileExistsError(output)
else:
    stem = f'ENNOUINI_vs_{safe_name}_SOUNDS'
    output = OUT / (stem + '.mp4')
    version = 2
    while output.exists():
        output = OUT / f'{stem}_{version:02d}.mp4'
        version += 1
print('Adversaire :', game['opponent'])
print('Demi-coups :', end)
print('Stockfish analysis of all moves...',flush=True)
tags = classify_game()
board = pgn.board()
print('Rendering :',output,flush=True)
with tempfile.TemporaryDirectory(prefix='chess_',dir=OUT) as tmp:
    raw = Path(tmp)/'silent.mp4'
    wav = Path(tmp)/'moves.wav'
    with imageio.get_writer(str(raw), fps=FPS, codec='libx264',
                            quality=8, macro_block_size=1, pixelformat='yuv420p',
                            ffmpeg_params=['-movflags','+faststart']) as writer:
        tl = Timeline(writer)
        tl.play('game-start')
        tl.hold(render(board,'THE FULL GAME',f'{(end+1)//2} moves  |  Real game',
                       'GAME START','White to move' if board.turn else 'Black to move'),
                max(2, len(SOUNDS['game-start'])/SR + .1))
        for i,move in enumerate(moves):
            san=board.san(move)
            notation=f'{board.fullmove_number}{"." if board.turn else "..."} {san}'
            tag=tags[i]
            slow=i>=slow_start
            title='FINAL MOVES' if slow else 'THE FULL GAME'
            progress=f'Move {(i+2)//2} / {(end+1)//2}'
            moving_frames=10 if slow else 6
            capture=board.is_capture(move)
            castle=board.is_castling(move)
            promotion=bool(move.promotion)
            own_move=board.turn == PLAYER_COLOR
            for k in range(moving_frames):
                tl.add(render(board,title,progress,notation,
                              'White to move' if board.turn else 'Black to move',
                              last=move,moving=(move,(k+1)/(moving_frames+1))))
            board.push(move)
            mate=board.is_checkmate()
            # One effect per move, with checkmate receiving both check and end.
            if mate:
                tl.play('move-check')
                mate_delay = len(SOUNDS['move-check'])/SR + .08
                tl.play('game-end', delay=mate_delay)
            elif board.is_check():
                tl.play('move-check')
            elif promotion:
                tl.play('promote')
            elif castle:
                tl.play('castle')
            elif capture:
                tl.play('capture')
            else:
                tl.play('move-self' if own_move else 'move-opponent')
            title='CHECKMATE!' if mate else title
            winner = pgn.headers.get('Black' if board.turn else 'White', 'Winner') if mate else ''
            sub=f'{winner} wins' if mate else progress
            detail='GAME OVER' if mate else ('White to move' if board.turn else 'Black to move')
            if tag:
                for scale in (.55,.8,1.06,1.16,1.08,1.0):
                    tl.add(render(board,title,sub,notation,detail,last=move,badge=tag,badge_scale=scale))
            still=render(board,title,sub,notation,detail,last=move,badge=tag)
            tl.hold(still,max(4, mate_delay + len(SOUNDS['game-end'])/SR + .1) if mate else (1.1 if slow else .65 if tag else .40))
            print(f'Render {i+1}/{end}: {notation} {tag or ""}',flush=True)
        if not board.is_checkmate():
            tl.play('game-end')
            result = pgn.headers.get('Result', '*')
            winner = pgn.headers.get('White' if result == '1-0' else 'Black', 'Winner')
            outcome = f'{winner} wins' if result in ('1-0','0-1') else ('Draw' if result == '1/2-1/2' else 'Game ended')
            tl.hold(render(board,'GAME COMPLETE',outcome,result,'Chess.com game'),max(3,len(SOUNDS['game-end'])/SR+.1))
    tl.write_audio(wav)
    # Mux inside the temporary folder so failed exports never appear as completed videos.
    final_tmp = Path(tmp) / 'final.mp4'
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-n','-loglevel','error',
                    '-i',str(raw),'-i',str(wav),'-map','0:v:0','-map','1:a:0',
                    '-c:v','copy','-c:a','aac','-b:a','128k','-movflags','+faststart',
                    str(final_tmp)],check=True)
    if output.exists():
        raise FileExistsError(output)
    final_tmp.rename(output)
print('VIDEO CREEE :',output)
print('Duration:',round(tl.frames/FPS,1),'seconds')
print('Badges:', {s:tags.count(s) for s in BADGE_COLORS})
