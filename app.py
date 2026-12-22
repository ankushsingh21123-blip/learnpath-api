"""LearnPath API: Flask + SQLite service that tracks a child's answers per topic
and recommends the next topic and difficulty. Mastery is a smoothed (Beta prior)
accuracy estimate with recency weighting. Synthetic data only."""
import os
import sqlite3
import time
from flask import Flask, jsonify, request, g

TOPICS = ["counting", "addition", "subtraction", "shapes", "phonics", "colors"]
DB_PATH = os.environ.get("DB_PATH", "/tmp/learnpath.sqlite3")
DECAY = 0.9  # older answers count a little less


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or DB_PATH

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DB_PATH"])
            g.db.row_factory = sqlite3.Row
            g.db.executescript(
                """CREATE TABLE IF NOT EXISTS learners(
                     id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, age INTEGER NOT NULL);
                   CREATE TABLE IF NOT EXISTS answers(
                     id INTEGER PRIMARY KEY AUTOINCREMENT, learner_id INTEGER NOT NULL,
                     topic TEXT NOT NULL, correct INTEGER NOT NULL, ts REAL NOT NULL);
                   CREATE INDEX IF NOT EXISTS ix_answers ON answers(learner_id, topic, id);"""
            )
        return g.db

    @app.teardown_appcontext
    def close(_):
        d = g.pop("db", None)
        if d is not None:
            d.close()

    def learner_or_404(lid):
        row = db().execute("SELECT * FROM learners WHERE id=?", (lid,)).fetchone()
        return row

    def mastery(learner_id):
        out = {}
        for t in TOPICS:
            rows = db().execute(
                "SELECT correct FROM answers WHERE learner_id=? AND topic=? ORDER BY id",
                (learner_id, t)).fetchall()
            n = len(rows)
            a = b = 1.0  # Beta(1,1) prior
            for i, r in enumerate(rows):
                w = DECAY ** (n - 1 - i)
                if r["correct"]:
                    a += w
                else:
                    b += w
            out[t] = {"mastery": round(a / (a + b), 3), "answers": n}
        return out

    def level(m, n):
        if n < 3:
            return "easy"
        return "easy" if m < 0.5 else "medium" if m < 0.8 else "hard"

    @app.get("/api/health")
    def health():
        db().execute("SELECT 1")
        return jsonify(status="ok", db="up")

    @app.post("/api/learners")
    def add_learner():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="expected a JSON object"), 400
        name = body["name"].strip() if isinstance(body.get("name"), str) else ""
        age = body.get("age")
        if not name:
            return jsonify(error="name is required"), 400
        if not isinstance(age, int) or isinstance(age, bool) or not 3 <= age <= 12:
            return jsonify(error="age must be an integer from 3 to 12"), 400
        cur = db().execute("INSERT INTO learners(name, age) VALUES(?,?)", (name, age))
        db().commit()
        return jsonify(id=cur.lastrowid, name=name, age=age), 201

    @app.post("/api/learners/<int:lid>/answers")
    def add_answer(lid):
        if not learner_or_404(lid):
            return jsonify(error="learner not found"), 404
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="expected a JSON object"), 400
        topic, correct = body.get("topic"), body.get("correct")
        if topic not in TOPICS:
            return jsonify(error="topic must be one of: " + ", ".join(TOPICS)), 400
        if not isinstance(correct, bool):
            return jsonify(error="correct must be true or false"), 400
        db().execute("INSERT INTO answers(learner_id, topic, correct, ts) VALUES(?,?,?,?)",
                     (lid, topic, int(correct), time.time()))
        db().commit()
        return jsonify(ok=True), 201

    @app.get("/api/learners/<int:lid>/progress")
    def progress(lid):
        if not learner_or_404(lid):
            return jsonify(error="learner not found"), 404
        m = mastery(lid)
        return jsonify(learner=lid, topics=m)

    @app.get("/api/learners/<int:lid>/next")
    def next_topic(lid):
        if not learner_or_404(lid):
            return jsonify(error="learner not found"), 404
        m = mastery(lid)
        # least practised first, then lowest mastery; this explores new topics before drilling
        topic = min(TOPICS, key=lambda t: (m[t]["answers"] >= 3, m[t]["mastery"], m[t]["answers"], TOPICS.index(t)))
        return jsonify(topic=topic, difficulty=level(m[topic]["mastery"], m[topic]["answers"]),
                       mastery=m[topic]["mastery"])

    @app.get("/")
    def index():
        return jsonify(service="LearnPath API", endpoints=[
            "POST /api/learners", "POST /api/learners/<id>/answers",
            "GET /api/learners/<id>/progress", "GET /api/learners/<id>/next", "GET /api/health"])

    return app


# Vercel zero-config entrypoint
app = create_app()
