print("RUNNING FILE:", __file__)
from flask import Flask, render_template, request, redirect, session, flash
import sqlite3, os
from functools import wraps
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = "super_secret_key"
app.permanent_session_lifetime = timedelta(hours=5)

TEACHER_SECRET = "teacher2026"

UPLOAD_FOLDER = "static/uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


# ---------------- DB ----------------
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT,
        role TEXT
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS assignments(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        description TEXT,
        deadline TEXT,
        created_at TEXT,
        is_open INTEGER DEFAULT 1,
        allow_late INTEGER DEFAULT 0,
        full_score INTEGER DEFAULT 10,
        link TEXT,
        file TEXT,
        image TEXT
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS tasks(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        assignment_id INTEGER,
        student_name TEXT,
        work TEXT,
        file_path TEXT,
        link TEXT,
        score INTEGER,
        is_late INTEGER DEFAULT 0
    )
    """)

    conn.commit()
    conn.close()


init_db()


# ---------------- Auth ----------------
def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):

            if not session.get("username"):
                return redirect("/")

            if role and session.get("role") != role:
                return redirect("/")

            return f(*args, **kwargs)

        return wrapper
    return decorator


# ---------------- Login ----------------
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username=? AND password=?",
            (request.form["username"], request.form["password"])
        ).fetchone()
        conn.close()

        if not user:
            flash("ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง")
            return redirect("/")

        session.permanent = True
        session["username"] = user["username"]
        session["role"] = user["role"]

        return redirect(f"/{user['role']}")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# ---------------- Register ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        conn = get_db()

        if request.form["role"] == "teacher" and request.form.get("teacher_code") != TEACHER_SECRET:
            flash("รหัสสมัครครูไม่ถูกต้อง")
            return redirect("/register")

        try:
            conn.execute(
                "INSERT INTO users (username,password,role) VALUES (?,?,?)",
                (request.form["username"],
                 request.form["password"],
                 request.form["role"])
            )
            conn.commit()
        except:
            flash("Username ถูกใช้แล้ว")
            return redirect("/register")

        conn.close()
        flash("สมัครสมาชิกสำเร็จ")
        return redirect("/")

    return render_template("register.html")


# ---------------- Teacher Dashboard ----------------
from datetime import datetime
@app.route("/teacher", methods=["GET", "POST"])
@login_required("teacher")
def teacher():

    conn = get_db()

    if request.method == "POST":

        if request.form.get("task_id"):
            conn.execute(
                "UPDATE tasks SET score=? WHERE id=?",
                (request.form.get("score"),
                 request.form.get("task_id"))
            )
            conn.commit()

        elif request.form.get("delete_id"):
            delete_id = request.form.get("delete_id")

            conn.execute("DELETE FROM tasks WHERE assignment_id=?", (delete_id,))
            conn.execute("DELETE FROM assignments WHERE id=?", (delete_id,))
            conn.commit()

        elif request.form.get("toggle_id"):
            assignment_id = request.form.get("toggle_id")
            current = conn.execute(
                "SELECT is_open FROM assignments WHERE id=?",
                (assignment_id,)
            ).fetchone()

            if current:
                new_status = 0 if current["is_open"] == 1 else 1
                conn.execute(
                    "UPDATE assignments SET is_open=? WHERE id=?",
                    (new_status, assignment_id)
                )
                conn.commit()

        elif request.form.get("toggle_late_id"):
            assignment_id = request.form.get("toggle_late_id")

            current = conn.execute(
             "SELECT allow_late FROM assignments WHERE id=?",
             (assignment_id,)
                 ).fetchone()

            if current:
                new_status = 0 if current["allow_late"] == 1 else 1
                conn.execute(
                "UPDATE assignments SET allow_late=? WHERE id=?",
                (new_status, assignment_id)
        )       
        conn.commit()

    elif request.form.get("title"):

            title = request.form.get("title")
            description = request.form.get("description")

            deadline_str = request.form.get("deadline")

            if not deadline_str:
                flash("กรุณาเลือกกำหนดส่ง")
                return redirect("/teacher")

            deadline_dt = datetime.strptime(deadline_str, "%Y-%m-%dT%H:%M")

            # เวลาปัจจุบัน + 1 นาที และตัดวินาทีทิ้ง
            current_time = (
                datetime.now() + timedelta(minutes=1)
            ).replace(second=0, microsecond=0)

            if deadline_dt < current_time:
                flash("กรุณาตั้งเวลามากกว่าปัจจุบันอย่างน้อย 1 นาที")
                return redirect("/teacher")

            link = request.form.get("link")
            file_name = None
            image_name = None

            allow_late = 1 if request.form.get("allow_late") else 0

            file = request.files.get("file")
            if file and file.filename:
                file_name = file.filename
                file.save(os.path.join(app.config["UPLOAD_FOLDER"], file_name))

            image = request.files.get("image")
            if image and image.filename:
                image_name = image.filename
                image.save(os.path.join(app.config["UPLOAD_FOLDER"], image_name))

            conn.execute("""
                INSERT INTO assignments
                (title,description,deadline,created_at,
                 is_open,allow_late,full_score,link,file,image)
                VALUES (?,?,?,?,1,?,?,?,?,?)
            """, (
                request.form.get("title"),
                request.form.get("description"),
                request.form.get("deadline"),
                datetime.now().strftime("%Y-%m-%dT%H:%M"),
                allow_late,
                request.form.get("full_score"),
                link,
                file_name,
                image_name
            ))
            conn.commit()

    assignments_raw = conn.execute(
        "SELECT * FROM assignments ORDER BY id DESC"
    ).fetchall()

    assignments = []
    now = datetime.now()

    for a in assignments_raw:
        deadline_dt = datetime.strptime(a["deadline"], "%Y-%m-%dT%H:%M")
        assignments.append({
            **dict(a),
            "is_expired": now > deadline_dt
        })

    tasks = conn.execute("""
        SELECT tasks.*, assignments.title, assignments.full_score
        FROM tasks
        JOIN assignments ON tasks.assignment_id = assignments.id
        ORDER BY tasks.id DESC
    """).fetchall()

    all_students = conn.execute(
        "SELECT username FROM users WHERE role='student'"
    ).fetchall()

    not_submitted = {}

    for a in assignments:
        submitted = conn.execute("""
            SELECT student_name FROM tasks
            WHERE assignment_id=?
        """, (a["id"],)).fetchall()

        submitted_names = [s["student_name"] for s in submitted]

        not_submit_list = [
            s["username"] for s in all_students
            if s["username"] not in submitted_names
        ]

        not_submitted[a["id"]] = not_submit_list

    conn.close()

    now = datetime.now().strftime("%Y-%m-%dT%H:%M")

    return render_template(
    "dashboard_teacher.html",
    assignments=assignments,
    tasks=tasks,
    not_submitted=not_submitted,
    now=now
    )

# ---------------- Teacher Grade Task ----------------
@app.route("/grade/<int:task_id>", methods=["GET", "POST"])
@login_required("teacher")
def grade(task_id):

    conn = get_db()

    if request.method == "POST":
        score = request.form["score"]
        comment = request.form["comment"]

        conn.execute("""
            UPDATE tasks
            SET score=?, comment=?
            WHERE id=?
        """, (score, comment, task_id))

        conn.commit()
        conn.close()

        flash("บันทึกคะแนนเรียบร้อยแล้ว")
        return redirect("/teacher/tasks")

    task = conn.execute("""
        SELECT tasks.*, assignments.title, assignments.full_score
        FROM tasks
        JOIN assignments ON tasks.assignment_id = assignments.id
        WHERE tasks.id=?
    """, (task_id,)).fetchone()

    conn.close()

    return render_template("task_grade.html", task=task)

# ---------------- Teacher View Submitted Tasks ----------------
@app.route("/teacher/tasks")
@login_required("teacher")
def teacher_tasks():

    conn = get_db()

    tasks = conn.execute("""
        SELECT tasks.*, assignments.title, assignments.full_score
        FROM tasks
        JOIN assignments ON tasks.assignment_id = assignments.id
        ORDER BY tasks.id DESC
    """).fetchall()

    conn.close()

    return render_template("teacher_tasks.html", tasks=tasks)

# ---------------- Student Dashboard ----------------
@app.route("/student")
@login_required("student")
def student():

    conn = get_db()

    assignments_raw = conn.execute(
        "SELECT * FROM assignments ORDER BY id DESC"
    ).fetchall()

    assignments = []
    now = datetime.now()

    for a in assignments_raw:
        deadline_dt = datetime.strptime(a["deadline"], "%Y-%m-%dT%H:%M")
        is_expired = now > deadline_dt

        is_available = (
            a["is_open"] == 1 and
            (not is_expired or a["allow_late"] == 1)
        )

        assignments.append({
            **dict(a),
            "is_expired": is_expired,
            "is_available": is_available
        })

    submitted = conn.execute("""
        SELECT assignment_id FROM tasks
        WHERE student_name=?
    """, (session["username"],)).fetchall()

    submitted_ids = [row["assignment_id"] for row in submitted]

    my_scores = conn.execute("""
        SELECT tasks.*, assignments.title, assignments.full_score
        FROM tasks
        JOIN assignments ON tasks.assignment_id = assignments.id
        WHERE tasks.student_name=?
        ORDER BY tasks.id DESC
    """, (session["username"],)).fetchall()

    conn.close()

    return render_template(
        "dashboard_student.html",
        assignments=assignments,
        submitted_ids=submitted_ids,
        my_scores=my_scores
    )


# ---------------- Submit ----------------
@app.route("/submit/<int:assignment_id>", methods=["GET", "POST"])
@login_required("student")
def submit(assignment_id):

    conn = get_db()

    assignment = conn.execute(
        "SELECT * FROM assignments WHERE id=?",
        (assignment_id,)
    ).fetchone()

    if not assignment:
        conn.close()
        return redirect("/student")

    if assignment["is_open"] == 0:
        conn.close()
        flash("ครูปิดรับงานแล้ว")
        return redirect("/student")

    deadline_dt = datetime.strptime(
        assignment["deadline"], "%Y-%m-%dT%H:%M"
    )

    is_late = 0
    if datetime.now() > deadline_dt:
        if assignment["allow_late"] == 1:
            is_late = 1
        else:
            conn.close()
            flash("หมดเวลาส่งงานแล้ว")
            return redirect("/student")

    existing = conn.execute("""
        SELECT id FROM tasks
        WHERE assignment_id=? AND student_name=?
    """, (assignment_id, session["username"])).fetchone()

    if existing:
        conn.close()
        flash("คุณส่งงานนี้แล้ว")
        return redirect("/student")

    if request.method == "POST":

        file = request.files.get("file")
        file_path = None

        if file and file.filename:
            file_path = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
            file.save(file_path)

        conn.execute("""
        INSERT INTO tasks
        (assignment_id,student_name,work,file_path,link,is_late)
        VALUES (?,?,?,?,?,?)
        """, (
            assignment_id,
            session["username"],
            request.form["work"],
            file_path,
            request.form.get("link"),
            is_late
        ))

        conn.commit()
        conn.close()

        flash("ส่งงานสำเร็จ")
        return redirect("/student")

    conn.close()
    return render_template("task_submit.html", assignment=assignment)


if __name__ == "__main__":
    app.run(debug=True)