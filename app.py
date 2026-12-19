from flask import Flask, render_template, request, redirect, url_for, jsonify, send_file, flash
import sqlite3, os, json, io, csv
from datetime import datetime
from openpyxl import Workbook, load_workbook

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "family_feud.db")
APP_VERSION = "2.0.24"
app = Flask(__name__)
app.jinja_env.globals["app_version"] = APP_VERSION
app.secret_key = "change-this-local-secret"

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL DEFAULT '',
            question TEXT NOT NULL,
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
            answer TEXT NOT NULL,
            points INTEGER NOT NULL DEFAULT 0,
            sort_order INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS games (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            format TEXT NOT NULL DEFAULT 'all',
            scoring TEXT NOT NULL DEFAULT 'survey',
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS teams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            total INTEGER NOT NULL DEFAULT 0,
            UNIQUE(game_id, name)
        );
        CREATE TABLE IF NOT EXISTS rounds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
            question_id INTEGER REFERENCES questions(id) ON DELETE SET NULL,
            round_number INTEGER NOT NULL,
            question_text TEXT NOT NULL,
            scoring TEXT NOT NULL DEFAULT 'survey',
            format TEXT NOT NULL DEFAULT 'all',
            status TEXT NOT NULL DEFAULT 'active'
        );
        CREATE TABLE IF NOT EXISTS round_answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            round_id INTEGER NOT NULL REFERENCES rounds(id) ON DELETE CASCADE,
            answer_text TEXT NOT NULL,
            points INTEGER NOT NULL DEFAULT 0,
            revealed INTEGER NOT NULL DEFAULT 0,
            sort_order INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
            round_id INTEGER NOT NULL REFERENCES rounds(id) ON DELETE CASCADE,
            team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
            points INTEGER NOT NULL DEFAULT 0,
            note TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """)
        c.execute("""CREATE TABLE IF NOT EXISTS team_responses (
            id INTEGER PRIMARY KEY, round_id INTEGER NOT NULL REFERENCES rounds(id),
            team_id INTEGER NOT NULL REFERENCES teams(id), question_id INTEGER REFERENCES questions(id) ON DELETE SET NULL,
            answer_text TEXT NOT NULL, answer_key TEXT NOT NULL, points INTEGER NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(round_id,team_id,answer_key))""")
        c.execute("CREATE TABLE IF NOT EXISTS answer_aliases(question_id INTEGER REFERENCES questions(id) ON DELETE CASCADE, alias_key TEXT, target_key TEXT, PRIMARY KEY(question_id,alias_key))")
<<<<<<< HEAD
        for table, column, definition in [("games", "reveal_style", "TEXT NOT NULL DEFAULT 'subway'"), ("games", "answer_limit", "INTEGER NOT NULL DEFAULT 6"), ("rounds", "tv_answer_limit", "INTEGER"), ("round_answers", "dynamic_points", "INTEGER NOT NULL DEFAULT 0"), ("rounds", "max_answers", "INTEGER NOT NULL DEFAULT 1"), ("games", "max_answers", "INTEGER NOT NULL DEFAULT 1"), ("questions", "display_order", "INTEGER NOT NULL DEFAULT 0"), ("questions", "answer_limit", "INTEGER NOT NULL DEFAULT 6"), ("games", "tv_view", "TEXT NOT NULL DEFAULT 'answers'"), ("rounds", "strikes", "INTEGER NOT NULL DEFAULT 0"), ("round_answers", "awarded", "INTEGER NOT NULL DEFAULT 0")]:
=======
        for table, column, definition in [("rounds", "tv_answer_limit", "INTEGER"), ("round_answers", "dynamic_points", "INTEGER NOT NULL DEFAULT 0"), ("rounds", "max_answers", "INTEGER NOT NULL DEFAULT 0"), ("games", "max_answers", "INTEGER NOT NULL DEFAULT 0"), ("questions", "display_order", "INTEGER NOT NULL DEFAULT 0"), ("questions", "answer_limit", "INTEGER NOT NULL DEFAULT 0"), ("games", "tv_view", "TEXT NOT NULL DEFAULT 'answers'"), ("rounds", "strikes", "INTEGER NOT NULL DEFAULT 0"), ("round_answers", "awarded", "INTEGER NOT NULL DEFAULT 0")]:
>>>>>>> 61f00cfa9be3dae567f8cd6961d4716dd43329a7
            try: c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            except sqlite3.OperationalError: pass
        # Legacy rounds did not persist the override; recover the saved question limit.
        c.execute("UPDATE rounds SET tv_answer_limit=COALESCE((SELECT answer_limit FROM questions WHERE id=rounds.question_id),0) WHERE tv_answer_limit IS NULL")
def ensure_board_answer(c, round_id, label):
    slots = c.execute("SELECT * FROM round_answers WHERE round_id=?", (round_id,)).fetchall()
    if not any(answer_key(a["answer_text"]) == answer_key(label) for a in slots):
        order = max((a["sort_order"] for a in slots), default=-1) + 1
        c.execute("INSERT INTO round_answers(round_id,answer_text,points,sort_order,dynamic_points) VALUES(?,?,0,?,1)", (round_id,label,order))

def refresh_dynamic_points(c, r, key):
    slot=next((a for a in c.execute("SELECT * FROM round_answers WHERE round_id=? ",(r["id"],)) if answer_key(a["answer_text"])==key),None)
    if not slot: return
    rows=c.execute("SELECT * FROM team_responses WHERE round_id=? AND answer_key=? ORDER BY id",(r["id"],key)).fetchall()
    qid=c.execute("SELECT question_id FROM rounds WHERE id=?",(r["id"],)).fetchone()[0]
    value=next((a["points"] for a in c.execute("SELECT * FROM answers WHERE question_id=?",(qid,)) if answer_key(a["answer"])==key),len(rows))
    c.execute("UPDATE round_answers SET points=?,awarded=? WHERE id=?",(value,int(bool(rows) and r["format"]=="traditional" and r["scoring"] in ("survey","both")),slot["id"]))
    for i,row in enumerate(rows):
        target=value if r["scoring"] in ("survey","both") and (r["format"]!="traditional" or i==0) else 0
        delta=target-row["points"]
        if delta:
            c.execute("UPDATE team_responses SET points=? WHERE id=?",(target,row["id"]))
            c.execute("UPDATE teams SET total=total+? WHERE id=?",(delta,row["team_id"]))
            c.execute("INSERT INTO scores(game_id,round_id,team_id,points,note) VALUES(?,?,?,?,?)",(r["game_id"],r["id"],row["team_id"],delta,"Live answer popularity: "+row["answer_text"]))

def parse_limit(value):
    try: return max(0, int(value or 0))
    except (ValueError, TypeError): return 0

def tv_ranked_answers(c, round_id):
    r = c.execute("SELECT tv_answer_limit FROM rounds WHERE id=?", (round_id,)).fetchone()
    if not r: return []
    rows = c.execute("SELECT * FROM round_answers WHERE round_id=? ORDER BY points DESC,sort_order,id", (round_id,)).fetchall()
    return rows[:r["tv_answer_limit"]] if r["tv_answer_limit"] else rows

def current_game():
    with db() as c:
        return c.execute("SELECT * FROM games WHERE status='active' ORDER BY id DESC LIMIT 1").fetchone()

@app.route("/")
def index():
    game = current_game()
    with db() as c:
        questions = c.execute("SELECT q.*, COUNT(a.id) answer_count FROM questions q LEFT JOIN answers a ON a.question_id=q.id GROUP BY q.id ORDER BY q.display_order,q.id").fetchall()
        games = c.execute("SELECT * FROM games ORDER BY id DESC LIMIT 15").fetchall()
    return render_template("index.html", game=game, questions=questions, games=games)

@app.route("/game/new", methods=["POST"])
def new_game():
    name = request.form.get("name","Bar Trivia Night").strip() or "Bar Trivia Night"
    fmt = request.form.get("format","all")
    scoring = request.form.get("scoring","survey")
    with db() as c:
        c.execute("UPDATE games SET status='closed' WHERE status='active'")
        cur = c.execute("INSERT INTO games(name,format,scoring,max_answers) VALUES(?,?,?,1)",(name,fmt,scoring))
        gid = cur.lastrowid
    return redirect(url_for("team_setup", game_id=gid))

@app.route("/game/<int:game_id>")
def host(game_id):
    with db() as c:
        game = c.execute("SELECT * FROM games WHERE id=?",(game_id,)).fetchone()
        teams = c.execute("SELECT * FROM teams WHERE game_id=? ORDER BY total DESC,name",(game_id,)).fetchall()
        rounds = c.execute("SELECT * FROM rounds WHERE game_id=? ORDER BY round_number DESC",(game_id,)).fetchall()
        questions = c.execute("SELECT * FROM questions ORDER BY display_order,id").fetchall()
        active_round = c.execute("SELECT * FROM rounds WHERE game_id=? AND status='active' ORDER BY round_number DESC LIMIT 1",(game_id,)).fetchone()
        answers = []
        choices = []
        responses = []
        if active_round:
            answers = tv_ranked_answers(c, active_round["id"])
            choices = c.execute("SELECT * FROM answers WHERE question_id=? ORDER BY points DESC,sort_order,id",(active_round["question_id"],)).fetchall()
            responses = c.execute("SELECT tr.*,t.name team_name FROM team_responses tr JOIN teams t ON t.id=tr.team_id WHERE round_id=? ORDER BY tr.id DESC",(active_round["id"],)).fetchall()
        history = c.execute("""SELECT s.*,t.name team_name,r.round_number FROM scores s
            JOIN teams t ON t.id=s.team_id JOIN rounds r ON r.id=s.round_id
            WHERE s.game_id=? ORDER BY s.id DESC LIMIT 25""",(game_id,)).fetchall()
    if not game: return "Game not found",404
    return render_template("host.html",game=game,teams=teams,rounds=rounds,questions=questions,
                           active_round=active_round,answers=answers,history=history,choices=choices,responses=responses,selected_team=request.args.get("team",type=int))

@app.route("/game/<int:game_id>/team", methods=["POST"])
def add_team(game_id):
    name=request.form.get("name", "").strip()
    with db() as c:
        if not c.execute("SELECT 1 FROM games WHERE id=?", (game_id,)).fetchone(): return "Game not found",404
        if not name: flash("Enter a team name.")
        elif c.execute("SELECT 1 FROM teams WHERE game_id=? AND lower(name)=lower(?)", (game_id,name)).fetchone(): flash("That team name already exists in this game.")
        else: c.execute("INSERT INTO teams(game_id,name) VALUES(?,?)", (game_id,name))
    return redirect(url_for("team_setup",game_id=game_id))

@app.post("/game/<int:game_id>/team/<int:team_id>/rename")
def rename_team(game_id,team_id):
    name=request.form.get("name", "").strip()
    with db() as c:
        if not c.execute("SELECT 1 FROM teams WHERE id=? AND game_id=?", (team_id,game_id)).fetchone(): return "Team not found",404
        if not name: flash("Enter a team name.")
        elif c.execute("SELECT 1 FROM teams WHERE game_id=? AND id<>? AND lower(name)=lower(?)", (game_id,team_id,name)).fetchone(): flash("That team name already exists in this game.")
        else: c.execute("UPDATE teams SET name=? WHERE id=? AND game_id=?", (name,team_id,game_id))
    return redirect(url_for("team_setup",game_id=game_id,focus_team=team_id))

@app.post("/game/<int:game_id>/team/<int:team_id>/delete")
def delete_team(game_id,team_id):
    with db() as c:
        t=c.execute("SELECT * FROM teams WHERE id=? AND game_id=?",(team_id,game_id)).fetchone()
        if not t: return "Team not found",404
        if t["total"] or c.execute("SELECT 1 FROM team_responses WHERE team_id=? UNION ALL SELECT 1 FROM scores WHERE team_id=?",(team_id,team_id)).fetchone():
            flash("Cannot delete a team with scores or saved responses. You can rename it instead.")
        else: c.execute("DELETE FROM teams WHERE id=? AND game_id=?",(team_id,game_id))
    return redirect(url_for("team_setup",game_id=game_id))

@app.route("/game/<int:game_id>/round", methods=["POST"])
def new_round(game_id):
    qid=request.form.get("question_id")
    custom=request.form.get("custom_question","").strip()
    fmt=request.form.get("format","all")
    scoring=request.form.get("scoring","survey")
    with db() as c:
        c.execute("UPDATE games SET tv_view='answers' WHERE id=?",(game_id,))
        saved_limit=c.execute("SELECT answer_limit FROM games WHERE id=?",(game_id,)).fetchone()[0]
        limit=parse_limit(request.form.get("answer_limit", "").strip() or str(saved_limit))
        prev=c.execute("SELECT COALESCE(MAX(round_number),0) n FROM rounds WHERE game_id=?",(game_id,)).fetchone()["n"]
        if qid:
            q=c.execute("SELECT * FROM questions WHERE id=?",(qid,)).fetchone()
            if not q: return redirect(url_for("host",game_id=game_id))
            qtext=q["question"]
            ans=c.execute("SELECT * FROM answers WHERE question_id=? ORDER BY points DESC,sort_order,id",(qid,)).fetchall()
            if limit: ans=ans[:limit]
        elif custom:
            qtext=custom
            qid=c.execute("INSERT INTO questions(question,category,answer_limit) VALUES(?,?,6)",(custom,"Custom")).lastrowid
            ans=[]
            limit=parse_limit(request.form.get("answer_limit"))
        else:
            return redirect(url_for("host",game_id=game_id))
        c.execute("UPDATE rounds SET status='closed' WHERE game_id=? AND status='active'",(game_id,))
<<<<<<< HEAD
        maximum=parse_limit(request.form.get("max_answers", "1") or "1")
        c.execute("UPDATE games SET max_answers=?,answer_limit=? WHERE id=?",(maximum,limit,game_id))
=======
        maximum=parse_limit(request.form.get("max_answers"))
        c.execute("UPDATE games SET max_answers=? WHERE id=?",(maximum,game_id))
>>>>>>> 61f00cfa9be3dae567f8cd6961d4716dd43329a7
        cur=c.execute("INSERT INTO rounds(game_id,question_id,round_number,question_text,scoring,format,max_answers,tv_answer_limit) VALUES(?,?,?,?,?,?,?,?)",
                      (game_id,qid or None,prev+1,qtext,scoring,fmt,maximum,limit))
        rid=cur.lastrowid
        for a in ans:
            c.execute("INSERT INTO round_answers(round_id,answer_text,points,sort_order) VALUES(?,?,?,?)",
                      (rid,a["answer"],a["points"],a["sort_order"]))
    return redirect(url_for("host",game_id=game_id))

@app.route("/round/<int:round_id>/reveal/<int:answer_id>", methods=["POST"])
def reveal(round_id,answer_id):
    with db() as c:
        if answer_id not in {a["id"] for a in tv_ranked_answers(c, round_id)}:
            return redirect((request.referrer or url_for("index")).split("#", 1)[0] + "#reveal-controls")
        c.execute("UPDATE round_answers SET revealed=CASE revealed WHEN 0 THEN 1 ELSE 0 END WHERE id=? AND round_id=?",(answer_id,round_id))
    return redirect((request.referrer or url_for("index")).split("#", 1)[0] + "#reveal-controls")

@app.route("/round/<int:round_id>/reveal-all", methods=["POST"])
def reveal_all(round_id):
    with db() as c:
        c.executemany("UPDATE round_answers SET revealed=1 WHERE id=? AND round_id=?", [(a["id"], round_id) for a in tv_ranked_answers(c, round_id)])
    return redirect((request.referrer or url_for("index")).split("#", 1)[0] + "#reveal-controls")

@app.route("/round/<int:round_id>/hide-all", methods=["POST"])
def hide_all(round_id):
    with db() as c:
        c.executemany("UPDATE round_answers SET revealed=0 WHERE id=? AND round_id=?", [(a["id"], round_id) for a in tv_ranked_answers(c, round_id)])
    return redirect((request.referrer or url_for("index")).split("#", 1)[0] + "#reveal-controls")

@app.route("/round/<int:round_id>/add-answer", methods=["POST"])
def add_round_answer(round_id):
    answer=" ".join(request.form.get("answer", "").split())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT * FROM rounds WHERE id=? AND status='active'",(round_id,)).fetchone()
        if not r: return "Round not active",400
        if answer:
            qid=r["question_id"]
            if not qid:
<<<<<<< HEAD
                qid=c.execute("INSERT INTO questions(question,category,answer_limit) VALUES(?,?,6)",(r["question_text"],"Custom")).lastrowid
=======
                qid=c.execute("INSERT INTO questions(question,category) VALUES(?,?)",(r["question_text"],"Custom")).lastrowid
>>>>>>> 61f00cfa9be3dae567f8cd6961d4716dd43329a7
                c.execute("UPDATE rounds SET question_id=? WHERE id=?",(qid,round_id))
            key=answer_key(answer)
            alias=c.execute("SELECT target_key FROM answer_aliases WHERE question_id=? AND alias_key=?",(qid,key)).fetchone()
            if alias: key=alias["target_key"]
            choices=c.execute("SELECT * FROM answers WHERE question_id=?",(qid,)).fetchall()
            match = next((a for a in choices if answer_key(a["answer"])==key), None)
            if not match:
                c.execute("INSERT INTO answers(question_id,answer,points,sort_order) VALUES(?,?,0,?)",(qid,answer,len(choices)))
                flash("Answer added. Drag teams onto it to record responses.")
            else: flash("Answer already available in the scoring section.")
            ensure_board_answer(c, round_id, match["answer"] if match else answer)
            refresh_dynamic_points(c,r,answer_key(match["answer"] if match else answer))
        else: flash("Enter an answer first.")
    return redirect(url_for("host",game_id=r["game_id"])+"#assign-controls")

def answer_key(value):
    return " ".join(value.split()).casefold()

@app.route("/round/<int:round_id>/max-answers", methods=["POST"])
def set_max_answers(round_id):
<<<<<<< HEAD
    maximum=parse_limit(request.form.get("max_answers", "1") or "1")
=======
    maximum=parse_limit(request.form.get("max_answers"))
>>>>>>> 61f00cfa9be3dae567f8cd6961d4716dd43329a7
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT * FROM rounds WHERE id=? AND status='active'",(round_id,)).fetchone()
        if not r: return "Round not active",400
        c.execute("UPDATE rounds SET max_answers=? WHERE id=?",(maximum,round_id))
        c.execute("UPDATE games SET max_answers=? WHERE id=?",(maximum,r["game_id"]))
    return redirect(url_for("host",game_id=r["game_id"]))

@app.route("/round/<int:round_id>/submit-answer", methods=["POST"])
def submit_answer(round_id):
    team_id=request.form.get("team_id",type=int)
    moving=request.form.get("response_id",type=int)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT * FROM rounds WHERE id=? AND status='active'",(round_id,)).fetchone()
        if not r: return "Round not active",400
        dest=url_for("host",game_id=r["game_id"],team=team_id)
        t=c.execute("SELECT * FROM teams WHERE id=? AND game_id=?",(team_id,r["game_id"])).fetchone()
        if not t: return "Invalid team",400
        count=c.execute("SELECT COUNT(*) FROM team_responses WHERE round_id=? AND team_id=?",(round_id,team_id)).fetchone()[0]
        old=c.execute("SELECT * FROM team_responses WHERE id=? AND round_id=? AND team_id=?",(moving,round_id,team_id)).fetchone() if moving else None
        if moving and not old: return "Invalid response",400
        if not old and r["max_answers"] and count>=r["max_answers"]:
            flash("Maximum answers reached for this team.")
            return redirect(dest)
        qid=r["question_id"]
        if not qid:
            qid=c.execute("INSERT INTO questions(question,category,answer_limit) VALUES(?,?,6)",(r["question_text"],"Custom")).lastrowid
            c.execute("UPDATE rounds SET question_id=? WHERE id=?",(qid,round_id))
        choices=c.execute("SELECT * FROM answers WHERE question_id=? ORDER BY points DESC,id",(qid,)).fetchall()
        aid=request.form.get("answer_id",type=int)
        raw=" ".join(request.form.get("answer","").split())
        if aid:
            match=next((a for a in choices if a["id"]==aid),None)
            if not match: return "Invalid answer",400
            raw=match["answer"]
        if not raw: return "Answer required",400
        key=answer_key(raw)
        alias=c.execute("SELECT target_key FROM answer_aliases WHERE question_id=? AND alias_key=?",(qid,key)).fetchone()
        if alias: key=alias["target_key"]
        match=next((a for a in choices if answer_key(a["answer"])==key),None)
        if old and old["answer_key"]==key: return redirect(dest)
        if c.execute("SELECT 1 FROM team_responses WHERE round_id=? AND team_id=? AND answer_key=?",(round_id,team_id,key)).fetchone():
            flash("That team already submitted this answer.")
            return redirect(dest)
        if old: undo_response(c,r,old)
        board=c.execute("SELECT * FROM round_answers WHERE round_id=?",(round_id,)).fetchall()
        slot=next((a for a in board if answer_key(a["answer_text"])==key),None)
        pts=0
        label=match["answer"] if match else raw
        ensure_board_answer(c, round_id, label)
        c.execute("INSERT INTO team_responses(round_id,team_id,question_id,answer_text,answer_key,points) VALUES(?,?,?,?,?,?)",(round_id,team_id,qid,label,key,pts))
        if match: c.execute("UPDATE answers SET points=points+1 WHERE id=?",(match["id"],))
        else: c.execute("INSERT INTO answers(question_id,answer,points,sort_order) VALUES(?,?,1,?)",(qid,label,len(choices)))
        if pts:
            c.execute("INSERT INTO scores(game_id,round_id,team_id,points,note) VALUES(?,?,?,?,?)",(r["game_id"],round_id,team_id,pts,"Survey answer: "+label))
            c.execute("UPDATE teams SET total=total+? WHERE id=?",(pts,team_id))
            if r["format"]=="traditional": c.execute("UPDATE round_answers SET awarded=1 WHERE id=?",(slot["id"],))
        refresh_dynamic_points(c,r,key)
        pts=c.execute("SELECT points FROM team_responses WHERE round_id=? AND team_id=? AND answer_key=?",(round_id,team_id,key)).fetchone()[0]
        flash(f"{t['name']}: {label} — {pts} points. Response saved.")
    return redirect(dest)

def undo_response(c,r,old):
    key=old["answer_key"]
    alias=c.execute("SELECT target_key FROM answer_aliases WHERE question_id=? AND alias_key=?",(old["question_id"],key)).fetchone()
    if alias: key=alias["target_key"]
    choices=c.execute("SELECT * FROM answers WHERE question_id=?",(old["question_id"],)).fetchall()
    match=next((a for a in choices if answer_key(a["answer"])==key),None)
    if match: c.execute("UPDATE answers SET points=MAX(0,points-1) WHERE id=?",(match["id"],))
    pts=old["points"]
    if pts:
        c.execute("UPDATE teams SET total=total-? WHERE id=?",(pts,old["team_id"]))
        c.execute("INSERT INTO scores(game_id,round_id,team_id,points,note) VALUES(?,?,?,?,?)",(r["game_id"],r["id"],old["team_id"],-pts,"Removed answer: "+old["answer_text"]))
        if r["format"]=="traditional":
            for slot in c.execute("SELECT * FROM round_answers WHERE round_id=?",(r["id"],)).fetchall():
                if answer_key(slot["answer_text"])==old["answer_key"]:
                    c.execute("UPDATE round_answers SET awarded=0 WHERE id=?",(slot["id"],))
    c.execute("DELETE FROM team_responses WHERE id=?",(old["id"],))
    refresh_dynamic_points(c,r,old["answer_key"])

@app.post("/round/<int:round_id>/remove-response")
def remove_response(round_id):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT * FROM rounds WHERE id=? AND status='active'",(round_id,)).fetchone()
        if not r: return "Round not active",400
        old=c.execute("SELECT * FROM team_responses WHERE id=? AND round_id=?",(request.form.get("response_id",type=int),round_id)).fetchone()
        if old: undo_response(c,r,old)
    return redirect(url_for("host",game_id=r["game_id"]))

@app.route("/round/<int:round_id>/strike", methods=["POST"])
def add_strike(round_id):
    with db() as c: c.execute("UPDATE rounds SET strikes=MIN(strikes+1,3) WHERE id=? AND status='active'",(round_id,))
    return redirect(request.referrer or url_for("index"))

@app.route("/round/<int:round_id>/reset-strikes", methods=["POST"])
def reset_strikes(round_id):
    with db() as c: c.execute("UPDATE rounds SET strikes=0 WHERE id=? AND status='active'",(round_id,))
    return redirect(request.referrer or url_for("index"))

@app.route("/round/<int:round_id>/steal", methods=["POST"])
def award_steal(round_id):
    team_id=int(request.form.get("team_id"))
    with db() as c:
        r=c.execute("SELECT * FROM rounds WHERE id=? AND status='active'",(round_id,)).fetchone()
        t=c.execute("SELECT id FROM teams WHERE id=? AND game_id=?",(team_id,r["game_id"])).fetchone() if r else None
        if r and t:
            pot=c.execute("SELECT COALESCE(SUM(points),0) total FROM round_answers WHERE round_id=?",(round_id,)).fetchone()["total"]
            c.execute("INSERT INTO scores(game_id,round_id,team_id,points,note) VALUES(?,?,?,?,?)",(r["game_id"],round_id,team_id,pot,"Steal - round pot"))
            c.execute("UPDATE teams SET total=total+? WHERE id=?",(pot,team_id))
            c.execute("UPDATE rounds SET status='closed' WHERE id=?",(round_id,))
            c.execute("UPDATE games SET tv_view='standings' WHERE id=?",(r["game_id"],))
    return redirect(url_for("host",game_id=r["game_id"] if r else 0))

@app.route("/game/<int:game_id>/award", methods=["POST"])
def award(game_id):
    team_id=int(request.form.get("team_id"))
    points=int(request.form.get("points",0))
    note=request.form.get("note","Host award").strip()
    with db() as c:
        r=c.execute("SELECT * FROM rounds WHERE game_id=? AND status='active' ORDER BY round_number DESC LIMIT 1",(game_id,)).fetchone()
        if r:
            c.execute("INSERT INTO scores(game_id,round_id,team_id,points,note) VALUES(?,?,?,?,?)",(game_id,r["id"],team_id,points,note))
            c.execute("UPDATE teams SET total=total+? WHERE id=? AND game_id=?",(points,team_id,game_id))
    return redirect(url_for("host",game_id=game_id))

@app.route("/game/<int:game_id>/score/<int:team_id>/adjust", methods=["POST"])
def adjust_score(game_id,team_id):
    points=int(request.form.get("points",0))
    with db() as c: c.execute("UPDATE teams SET total=total+? WHERE id=? AND game_id=?",(points,team_id,game_id))
    return redirect(url_for("host",game_id=game_id))

@app.route("/round/<int:round_id>/close", methods=["POST"])
def close_round(round_id):
    with db() as c:
        c.execute("UPDATE rounds SET status='closed' WHERE id=?",(round_id,))
        c.execute("UPDATE games SET tv_view='standings' WHERE id=(SELECT game_id FROM rounds WHERE id=?)",(round_id,))
    return redirect(request.referrer or url_for("index"))

@app.route("/game/<int:game_id>/close", methods=["POST"])
def close_game(game_id):
    with db() as c: c.execute("UPDATE games SET status='closed' WHERE id=?",(game_id,))
    return redirect(url_for("index"))

@app.route("/game/<int:game_id>/tv-view", methods=["POST"])
def tv_view(game_id):
    view=request.form.get("view")
    if view not in ("answers", "standings"):
        return "Invalid display view",400
    with db() as c:
        c.execute("UPDATE games SET tv_view=? WHERE id=?",(view,game_id))
    return redirect(url_for("host",game_id=game_id))

@app.post("/game/<int:game_id>/reveal-style")
def reveal_style(game_id):
    style=request.form.get("style")
    if style not in ("subway", "rolling"):
        return "Invalid reveal style",400
    with db() as c:
        c.execute("UPDATE games SET reveal_style=? WHERE id=?",(style,game_id))
    return redirect(url_for("host",game_id=game_id))

@app.route("/game/<int:game_id>/tv")
def tv(game_id):
    with db() as c:
        game=c.execute("SELECT * FROM games WHERE id=?",(game_id,)).fetchone()
        teams=c.execute("SELECT * FROM teams WHERE game_id=? ORDER BY total DESC,name",(game_id,)).fetchall()
        r=c.execute("SELECT * FROM rounds WHERE game_id=? AND status='active' ORDER BY round_number DESC LIMIT 1",(game_id,)).fetchone()
        answers=tv_ranked_answers(c, r["id"]) if r else []
    if not game: return "Game not found",404
    return render_template("tv.html",game=game,teams=teams,active_round=r,answers=answers)

@app.route("/api/game/<int:game_id>")
def api_game(game_id):
    with db() as c:
        game=c.execute("SELECT * FROM games WHERE id=?",(game_id,)).fetchone()
        teams=c.execute("SELECT name,total FROM teams WHERE game_id=? ORDER BY total DESC,name",(game_id,)).fetchall()
        r=c.execute("SELECT * FROM rounds WHERE game_id=? AND status='active' ORDER BY round_number DESC LIMIT 1",(game_id,)).fetchone()
        answers=[{k:a[k] for k in ("id","answer_text","points","revealed")} for a in tv_ranked_answers(c, r["id"])] if r else []
    return jsonify({"game":dict(game) if game else None,"teams":[dict(x) for x in teams],
                    "round":dict(r) if r else None,"answers":[dict(x) for x in answers]})

@app.route("/history")
def history_page():
    with db() as c:
        games=c.execute("SELECT * FROM games ORDER BY id DESC").fetchall()
        details={g["id"]:c.execute("SELECT name,total FROM teams WHERE game_id=? ORDER BY total DESC,name",(g["id"],)).fetchall() for g in games}
    return render_template("history.html",games=games,details=details)

@app.route("/database")
def database():
    with db() as c:
        questions=c.execute("SELECT q.*,COUNT(a.id) answer_count FROM questions q LEFT JOIN answers a ON a.question_id=q.id GROUP BY q.id ORDER BY q.display_order,q.id").fetchall()
    return render_template("database.html",questions=questions)

@app.route("/question/save", methods=["POST"])
def save_question():
    qid=request.form.get("id")
    category=request.form.get("category","").strip()
    question=request.form.get("question","").strip()
    notes=request.form.get("notes","").strip()
    limit=parse_limit(request.form.get("answer_limit", "6") or "6")
    answers=[(a.strip(),int(p or 0)) for a,p in zip(request.form.getlist("answer[]"),request.form.getlist("points[]")) if a.strip()]
    if not question:
        flash("Question text is required.")
        return redirect(url_for("database"))
    with db() as c:
        if qid:
            c.execute("UPDATE questions SET category=?,question=?,notes=?,answer_limit=? WHERE id=?",(category,question,notes,limit,qid))
            c.execute("DELETE FROM answers WHERE question_id=?",(qid,))
            target=int(qid)
        else:
            target=c.execute("INSERT INTO questions(category,question,notes,answer_limit) VALUES(?,?,?,?)",(category,question,notes,limit)).lastrowid
        for i,(a,p) in enumerate(answers):
            c.execute("INSERT INTO answers(question_id,answer,points,sort_order) VALUES(?,?,?,?)",(target,a,p,i))
    return redirect(url_for("database"))

@app.route("/question/<int:qid>/edit")
def edit_question(qid):
    with db() as c:
        q=c.execute("SELECT * FROM questions WHERE id=?",(qid,)).fetchone()
        answers=c.execute("SELECT * FROM answers WHERE question_id=? ORDER BY points DESC,sort_order,id",(qid,)).fetchall()
    return render_template("question_edit.html",q=q,answers=answers)

@app.route("/question/<int:qid>/delete", methods=["POST"])
def delete_question(qid):
    with db() as c: c.execute("DELETE FROM questions WHERE id=?",(qid,))
    return redirect(url_for("database"))

@app.route("/import", methods=["POST"])
def import_excel():
    f=request.files.get("file")
    if not f: return redirect(url_for("database"))
    wb=load_workbook(f, data_only=True)
    ws=wb.active
    # Expected columns: Category, Question, Answer, Points. One row per answer.
    rows=list(ws.iter_rows(min_row=2, values_only=True))
    grouped={}
    for row in rows:
        if not row or len(row)<2 or not row[1]: continue
        cat=str(row[0] or "").strip()
        q=str(row[1]).strip()
        a=str(row[2] or "").strip() if len(row)>2 else ""
        p=int(row[3] or 0) if len(row)>3 else 0
        grouped.setdefault((cat,q),[]).append((a,p))
    with db() as c:
        for (cat,q),ans in grouped.items():
            qid=c.execute("INSERT INTO questions(category,question,answer_limit) VALUES(?,?,6)",(cat,q)).lastrowid
            for i,(a,p) in enumerate(ans):
                if a: c.execute("INSERT INTO answers(question_id,answer,points,sort_order) VALUES(?,?,?,?)",(qid,a,p,i))
    flash(f"Imported {len(grouped)} questions.")
    return redirect(url_for("database"))

@app.route("/export")
def export_excel():
    wb=Workbook()
    ws=wb.active
    ws.title="Survey Questions"
    ws.append(["Category","Question","Answer","Points"])
    with db() as c:
        rows=c.execute("SELECT q.category,q.question,a.answer,a.points FROM questions q LEFT JOIN answers a ON a.question_id=q.id ORDER BY q.id,a.points DESC,a.sort_order,a.id").fetchall()
    for r in rows: ws.append([r["category"],r["question"],r["answer"],r["points"]])
    out=io.BytesIO()
    wb.save(out); out.seek(0)
    return send_file(out,as_attachment=True,download_name="survey_questions.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@app.route("/sample")
def sample_excel():
    wb=Workbook(); ws=wb.active; ws.title="Survey Questions"
    ws.append(["Category","Question","Answer","Points"])
    ws.append(["At the bar","Name something people order at a bar","Beer",40])
    ws.append(["At the bar","Name something people order at a bar","Margarita",25])
    ws.append(["At the bar","Name something people order at a bar","Wine",20])
    ws.append(["At the bar","Name something people order at a bar","Soda",15])
    out=io.BytesIO(); wb.save(out); out.seek(0)
    return send_file(out,as_attachment=True,download_name="survey_import_template.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/game/<int:game_id>/teams")
def team_setup(game_id):
    with db() as c:
        game=c.execute("SELECT * FROM games WHERE id=?",(game_id,)).fetchone()
        teams=c.execute("SELECT * FROM teams WHERE game_id=? ORDER BY id",(game_id,)).fetchall()
    if not game: return "Game not found",404
    return render_template("teams.html",game=game,teams=teams,
                           focus_team=request.args.get("focus_team",type=int))

@app.post("/question/order")
def question_order():
    ids=request.get_json().get("ids",[])
    with db() as c:
        for i,qid in enumerate(ids): c.execute("UPDATE questions SET display_order=? WHERE id=?",(i+1,int(qid)))
    return jsonify(ok=True)

def response_rows(c):
    return c.execute("""SELECT tr.*, t.name team_name, g.name game_name, r.question_text, r.round_number
        FROM team_responses tr JOIN teams t ON t.id=tr.team_id JOIN rounds r ON r.id=tr.round_id
        JOIN games g ON g.id=r.game_id ORDER BY tr.id DESC""").fetchall()

@app.get("/responses")
def response_history():
    with db() as c:
        rows=response_rows(c)
        questions=c.execute("SELECT * FROM questions ORDER BY display_order,id").fetchall()
        answers=c.execute("SELECT * FROM answers ORDER BY points DESC,id").fetchall()
    return render_template("responses.html",rows=rows,questions=questions,answers=answers)

@app.post("/responses/merge")
def merge_answers():
    source=request.form.get("source",type=int); target=request.form.get("target",type=int)
    with db() as c:
        a=c.execute("SELECT * FROM answers WHERE id=?",(source,)).fetchone()
        b=c.execute("SELECT * FROM answers WHERE id=?",(target,)).fetchone()
        if not a or not b or source==target or a["question_id"]!=b["question_id"]:
            flash("Choose two different answers to the same question.")
        else:
            # Keep historical submissions and awarded scores unchanged.
            c.execute("UPDATE answers SET points=points+? WHERE id=?",(a["points"],target))
            c.execute("DELETE FROM answers WHERE id=?",(source,))
            c.execute("INSERT OR REPLACE INTO answer_aliases(question_id,alias_key,target_key) VALUES(?,?,?)",(a["question_id"],answer_key(a["answer"]),answer_key(b["answer"])))
            c.execute("UPDATE answer_aliases SET target_key=? WHERE question_id=? AND target_key=?",(answer_key(b["answer"]),a["question_id"],answer_key(a["answer"])))
            flash("Answers merged; original response history preserved.")
    return redirect(url_for("response_history"))

@app.get("/responses/export")
def export_responses():
    wb=Workbook(); ws=wb.active; ws.title="Team responses"
    ws.append(["Game","Round","Question","Team","Answer","Points awarded","Timestamp"])
    with db() as c:
        for r in response_rows(c): ws.append([r[k] for k in ("game_name","round_number","question_text","team_name","answer_text","points","created_at")])
    out=io.BytesIO(); wb.save(out); out.seek(0)
    return send_file(out,as_attachment=True,download_name="team_responses.xlsx")

init_db()
# Recover responses already recorded by earlier versions in active rounds.
with db() as c:
    c.execute("BEGIN IMMEDIATE")
    c.execute("UPDATE round_answers SET dynamic_points=1 WHERE points=0 AND round_id IN (SELECT id FROM rounds WHERE status='active')")
    for response in c.execute("SELECT tr.round_id,tr.answer_text FROM team_responses tr JOIN rounds r ON r.id=tr.round_id WHERE r.status='active' ORDER BY tr.id").fetchall():
        ensure_board_answer(c,response["round_id"],response["answer_text"])
    for r in c.execute("SELECT * FROM rounds WHERE status='active'").fetchall():
        for slot in c.execute("SELECT * FROM round_answers WHERE round_id=? ",(r["id"],)).fetchall():
            refresh_dynamic_points(c,r,answer_key(slot["answer_text"]))

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
