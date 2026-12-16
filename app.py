from flask import Flask, render_template, request, redirect, url_for, jsonify, send_file, flash
import sqlite3, os, json, io, csv
from datetime import datetime
from openpyxl import Workbook, load_workbook

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "family_feud.db")
app = Flask(__name__)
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
        for table, column, definition in [("questions", "answer_limit", "INTEGER NOT NULL DEFAULT 0"), ("games", "tv_view", "TEXT NOT NULL DEFAULT 'answers'"), ("rounds", "strikes", "INTEGER NOT NULL DEFAULT 0"), ("round_answers", "awarded", "INTEGER NOT NULL DEFAULT 0")]:
            try: c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            except sqlite3.OperationalError: pass
init_db()

def parse_limit(value):
    try: return max(0, int(value or 0))
    except (ValueError, TypeError): return 0

def current_game():
    with db() as c:
        return c.execute("SELECT * FROM games WHERE status='active' ORDER BY id DESC LIMIT 1").fetchone()

@app.route("/")
def index():
    game = current_game()
    with db() as c:
        questions = c.execute("SELECT q.*, COUNT(a.id) answer_count FROM questions q LEFT JOIN answers a ON a.question_id=q.id GROUP BY q.id ORDER BY q.category,q.id DESC").fetchall()
        games = c.execute("SELECT * FROM games ORDER BY id DESC LIMIT 15").fetchall()
    return render_template("index.html", game=game, questions=questions, games=games)

@app.route("/game/new", methods=["POST"])
def new_game():
    name = request.form.get("name","Bar Trivia Night").strip() or "Bar Trivia Night"
    fmt = request.form.get("format","all")
    scoring = request.form.get("scoring","survey")
    with db() as c:
        c.execute("UPDATE games SET status='closed' WHERE status='active'")
        cur = c.execute("INSERT INTO games(name,format,scoring) VALUES(?,?,?)",(name,fmt,scoring))
        gid = cur.lastrowid
    return redirect(url_for("host", game_id=gid))

@app.route("/game/<int:game_id>")
def host(game_id):
    with db() as c:
        game = c.execute("SELECT * FROM games WHERE id=?",(game_id,)).fetchone()
        teams = c.execute("SELECT * FROM teams WHERE game_id=? ORDER BY total DESC,name",(game_id,)).fetchall()
        rounds = c.execute("SELECT * FROM rounds WHERE game_id=? ORDER BY round_number DESC",(game_id,)).fetchall()
        questions = c.execute("SELECT * FROM questions ORDER BY category,question").fetchall()
        active_round = c.execute("SELECT * FROM rounds WHERE game_id=? AND status='active' ORDER BY round_number DESC LIMIT 1",(game_id,)).fetchone()
        answers = []
        choices = []
        responses = []
        if active_round:
            answers = c.execute("SELECT * FROM round_answers WHERE round_id=? ORDER BY points DESC,sort_order,id",(active_round["id"],)).fetchall()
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
    name=request.form.get("name","").strip()
    if name:
        try:
            with db() as c: c.execute("INSERT INTO teams(game_id,name) VALUES(?,?)",(game_id,name))
        except sqlite3.IntegrityError:
            flash("That team name already exists in this game.")
    return redirect(url_for("host",game_id=game_id))

@app.route("/game/<int:game_id>/team/<int:team_id>/delete", methods=["POST"])
def delete_team(game_id,team_id):
    with db() as c: c.execute("DELETE FROM teams WHERE id=? AND game_id=?",(team_id,game_id))
    return redirect(url_for("host",game_id=game_id))

@app.route("/game/<int:game_id>/round", methods=["POST"])
def new_round(game_id):
    qid=request.form.get("question_id")
    custom=request.form.get("custom_question","").strip()
    fmt=request.form.get("format","all")
    scoring=request.form.get("scoring","survey")
    with db() as c:
        c.execute("UPDATE games SET tv_view='answers' WHERE id=?",(game_id,))
        prev=c.execute("SELECT COALESCE(MAX(round_number),0) n FROM rounds WHERE game_id=?",(game_id,)).fetchone()["n"]
        if qid:
            q=c.execute("SELECT * FROM questions WHERE id=?",(qid,)).fetchone()
            if not q: return redirect(url_for("host",game_id=game_id))
            qtext=q["question"]
            ans=c.execute("SELECT * FROM answers WHERE question_id=? ORDER BY points DESC,sort_order,id",(qid,)).fetchall()
            override=request.form.get("answer_limit", "").strip()
            limit=parse_limit(override) if override else q["answer_limit"]
            if limit: ans=ans[:limit]
        elif custom:
            qtext=custom
            qid=c.execute("INSERT INTO questions(question,category) VALUES(?,?)",(custom,"Custom")).lastrowid
            ans=[]
        else:
            return redirect(url_for("host",game_id=game_id))
        cur=c.execute("INSERT INTO rounds(game_id,question_id,round_number,question_text,scoring,format) VALUES(?,?,?,?,?,?)",
                      (game_id,qid or None,prev+1,qtext,scoring,fmt))
        rid=cur.lastrowid
        for a in ans:
            c.execute("INSERT INTO round_answers(round_id,answer_text,points,sort_order) VALUES(?,?,?,?)",
                      (rid,a["answer"],a["points"],a["sort_order"]))
    return redirect(url_for("host",game_id=game_id))

@app.route("/round/<int:round_id>/reveal/<int:answer_id>", methods=["POST"])
def reveal(round_id,answer_id):
    with db() as c:
        c.execute("UPDATE round_answers SET revealed=CASE revealed WHEN 0 THEN 1 ELSE 0 END WHERE id=? AND round_id=?",(answer_id,round_id))
    return redirect(request.referrer or url_for("index"))

@app.route("/round/<int:round_id>/reveal-all", methods=["POST"])
def reveal_all(round_id):
    with db() as c: c.execute("UPDATE round_answers SET revealed=1 WHERE round_id=?",(round_id,))
    return redirect(request.referrer or url_for("index"))

@app.route("/round/<int:round_id>/hide-all", methods=["POST"])
def hide_all(round_id):
    with db() as c: c.execute("UPDATE round_answers SET revealed=0 WHERE round_id=?",(round_id,))
    return redirect(request.referrer or url_for("index"))

@app.route("/round/<int:round_id>/add-answer", methods=["POST"])
def add_round_answer(round_id):
    answer=request.form.get("answer","").strip()
    points=int(request.form.get("points",0) or 0)
    if answer:
        with db() as c:
            n=c.execute("SELECT COUNT(*) n FROM round_answers WHERE round_id=?",(round_id,)).fetchone()["n"]
            c.execute("INSERT INTO round_answers(round_id,answer_text,points,sort_order) VALUES(?,?,?,?)",(round_id,answer,points,n))
    return redirect(request.referrer or url_for("index"))

def answer_key(value):
    return " ".join(value.split()).casefold()

@app.route("/round/<int:round_id>/submit-answer", methods=["POST"])
def submit_answer(round_id):
    team_id=request.form.get("team_id",type=int)
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        r=c.execute("SELECT * FROM rounds WHERE id=? AND status='active'",(round_id,)).fetchone()
        if not r: return "Round not active",400
        dest=url_for("host",game_id=r["game_id"],team=team_id)
        t=c.execute("SELECT * FROM teams WHERE id=? AND game_id=?",(team_id,r["game_id"])).fetchone()
        if not t: return "Invalid team",400
        qid=r["question_id"]
        if not qid:
            qid=c.execute("INSERT INTO questions(question,category) VALUES(?,?)",(r["question_text"],"Custom")).lastrowid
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
        match=next((a for a in choices if answer_key(a["answer"])==key),None)
        if c.execute("SELECT 1 FROM team_responses WHERE round_id=? AND team_id=? AND answer_key=?",(round_id,team_id,key)).fetchone():
            flash("That team already submitted this answer.")
            return redirect(dest)
        board=c.execute("SELECT * FROM round_answers WHERE round_id=?",(round_id,)).fetchall()
        slot=next((a for a in board if answer_key(a["answer_text"])==key),None)
        pts=slot["points"] if slot and r["scoring"] in ("survey","both") else 0
        if r["format"]=="traditional" and slot and slot["awarded"]: pts=0
        label=match["answer"] if match else raw
        c.execute("INSERT INTO team_responses(round_id,team_id,question_id,answer_text,answer_key,points) VALUES(?,?,?,?,?,?)",(round_id,team_id,qid,label,key,pts))
        if match: c.execute("UPDATE answers SET points=points+1 WHERE id=?",(match["id"],))
        else: c.execute("INSERT INTO answers(question_id,answer,points,sort_order) VALUES(?,?,1,?)",(qid,label,len(choices)))
        if pts:
            c.execute("INSERT INTO scores(game_id,round_id,team_id,points,note) VALUES(?,?,?,?,?)",(r["game_id"],round_id,team_id,pts,"Survey answer: "+label))
            c.execute("UPDATE teams SET total=total+? WHERE id=?",(pts,team_id))
            if r["format"]=="traditional": c.execute("UPDATE round_answers SET awarded=1 WHERE id=?",(slot["id"],))
        flash(f"{t['name']}: {label} — {pts} points. Response saved.")
    return redirect(dest)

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

@app.route("/game/<int:game_id>/tv")
def tv(game_id):
    with db() as c:
        game=c.execute("SELECT * FROM games WHERE id=?",(game_id,)).fetchone()
        teams=c.execute("SELECT * FROM teams WHERE game_id=? ORDER BY total DESC,name",(game_id,)).fetchall()
        r=c.execute("SELECT * FROM rounds WHERE game_id=? AND status='active' ORDER BY round_number DESC LIMIT 1",(game_id,)).fetchone()
        answers=c.execute("SELECT * FROM round_answers WHERE round_id=? ORDER BY points DESC,sort_order,id",(r["id"],)).fetchall() if r else []
    if not game: return "Game not found",404
    return render_template("tv.html",game=game,teams=teams,active_round=r,answers=answers)

@app.route("/api/game/<int:game_id>")
def api_game(game_id):
    with db() as c:
        game=c.execute("SELECT * FROM games WHERE id=?",(game_id,)).fetchone()
        teams=c.execute("SELECT name,total FROM teams WHERE game_id=? ORDER BY total DESC,name",(game_id,)).fetchall()
        r=c.execute("SELECT * FROM rounds WHERE game_id=? AND status='active' ORDER BY round_number DESC LIMIT 1",(game_id,)).fetchone()
        answers=c.execute("SELECT answer_text,points,revealed FROM round_answers WHERE round_id=? ORDER BY points DESC,sort_order,id",(r["id"],)).fetchall() if r else []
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
        questions=c.execute("SELECT q.*,COUNT(a.id) answer_count FROM questions q LEFT JOIN answers a ON a.question_id=q.id GROUP BY q.id ORDER BY q.category,q.question").fetchall()
    return render_template("database.html",questions=questions)

@app.route("/question/save", methods=["POST"])
def save_question():
    qid=request.form.get("id")
    category=request.form.get("category","").strip()
    question=request.form.get("question","").strip()
    notes=request.form.get("notes","").strip()
    limit=parse_limit(request.form.get("answer_limit"))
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
            qid=c.execute("INSERT INTO questions(category,question) VALUES(?,?)",(cat,q)).lastrowid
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

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
