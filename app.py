"""
Doctor-Only Appointment Management API
Flask + SQLite (stdlib) + JWT Auth
Compatible with ElevenLabs Voice Agent tool calling
No external ORM required — uses Python's built-in sqlite3
"""

import os
import jwt
import sqlite3
import datetime
from functools import wraps
from flask import Flask, request, jsonify, render_template, g
from dateutil import parser as dateparser

# ─── App Config ──────────────────────────────────────────────────────────────

app = Flask(__name__)
SECRET_KEY = os.environ.get("SECRET_KEY", "doctor-demo-secret-2024")
DATABASE   = os.path.join(os.path.dirname(__file__), "appointments.db")

# ─── DB Helpers ───────────────────────────────────────────────────────────────

def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_db(exception):
    db = getattr(g, "_database", None)
    if db:
        db.close()

def query(sql, args=(), one=False, commit=False):
    db = get_db()
    cur = db.execute(sql, args)
    if commit:
        db.commit()
        return cur.lastrowid
    rv = cur.fetchall()
    return (rv[0] if rv else None) if one else rv

# ─── Schema & Seed ────────────────────────────────────────────────────────────

SCHEMA = """
CREATE TABLE IF NOT EXISTS doctors (
    doctor_id   TEXT PRIMARY KEY,
    pin         TEXT NOT NULL,
    doctor_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS appointments (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id    TEXT NOT NULL,
    patient_name TEXT NOT NULL,
    patient_id   TEXT NOT NULL,
    start_time   TEXT NOT NULL,
    end_time     TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'CONFIRMED',
    visit_type   TEXT NOT NULL DEFAULT 'NEW',
    notes        TEXT,
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id)
);
"""

def init_db():
    conn = sqlite3.connect(DATABASE)
    conn.executescript(SCHEMA)
    if not conn.execute("SELECT 1 FROM doctors WHERE doctor_id='DR001'").fetchone():
        conn.execute("INSERT INTO doctors VALUES (?,?,?)", ("DR001","1234","Dr. Meena"))

        today    = datetime.date.today()
        tomorrow = today + datetime.timedelta(days=1)

        def iso(date, hour, minute=0):
            return datetime.datetime(date.year, date.month, date.day, hour, minute).isoformat()

        samples = [
            ("DR001","Arjun Sharma","P001", iso(today,9),    iso(today,9,30),   "CONFIRMED","NEW",      "Routine checkup"),
            ("DR001","Priya Nair",  "P002", iso(today,10),   iso(today,10,30),  "CONFIRMED","FOLLOW_UP","BP follow-up"),
            ("DR001","Ravi Kumar",  "P003", iso(today,11),   iso(today,11,30),  "CONFIRMED","NEW",      "Fever for 3 days"),
            ("DR001","Sneha Patel", "P004", iso(today,14),   iso(today,14,30),  "CONFIRMED","FOLLOW_UP","Post-surgery review"),
            ("DR001","Kiran Reddy", "P005", iso(today,15),   iso(today,15,30),  "CANCELLED","NEW",      "Patient cancelled"),
            ("DR001","Meera Iyer",  "P006", iso(tomorrow,9), iso(tomorrow,9,30),"CONFIRMED","NEW",      "Annual physical"),
            ("DR001","Anand Joshi", "P007", iso(tomorrow,11),iso(tomorrow,11,30),"CONFIRMED","FOLLOW_UP","Diabetes review"),
            ("DR001","Divya Menon", "P008", iso(tomorrow,14),iso(tomorrow,14,30),"CONFIRMED","NEW",     "Skin rash evaluation"),
        ]
        conn.executemany(
            "INSERT INTO appointments (doctor_id,patient_name,patient_id,start_time,end_time,status,visit_type,notes) VALUES (?,?,?,?,?,?,?,?)",
            samples
        )
        conn.commit()
        print("DB seeded: 1 doctor, 8 appointments.")
    conn.close()

# ─── CORS ─────────────────────────────────────────────────────────────────────

@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"]  = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

@app.route("/api/<path:path>", methods=["OPTIONS"])
def options_handler(path):
    return "", 204

# ─── Helpers ─────────────────────────────────────────────────────────────────

def appt_dict(row):
    if row is None:
        return None
    return dict(id=row["id"], doctor_id=row["doctor_id"],
                patient_name=row["patient_name"], patient_id=row["patient_id"],
                start_time=row["start_time"], end_time=row["end_time"],
                status=row["status"], visit_type=row["visit_type"],
                notes=row["notes"] or "")

def create_token(doctor_id):
    payload = {"doctor_id": doctor_id,
               "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=12)}
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")

def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return jsonify({"error": "Missing or invalid Authorization header"}), 401
        try:
            payload = jwt.decode(auth.split(" ",1)[1], SECRET_KEY, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token"}), 401
        return f(payload["doctor_id"], *args, **kwargs)
    return decorated

def has_overlap(doctor_id, start_iso, end_iso, exclude_id=None):
    sql  = "SELECT 1 FROM appointments WHERE doctor_id=? AND status NOT IN ('CANCELLED','NO_SHOW') AND start_time < ? AND end_time > ?"
    args = [doctor_id, end_iso, start_iso]
    if exclude_id:
        sql += " AND id != ?"
        args.append(exclude_id)
    return get_db().execute(sql, args).fetchone() is not None

def time_label(iso_str):
    try:
        return dateparser.parse(iso_str).strftime("%I:%M %p")
    except Exception:
        return iso_str

# ─── Pages ────────────────────────────────────────────────────────────────────

@app.route("/")
@app.route("/login")
def login_page():
    return render_template("login.html")

@app.route("/dashboard")
def dashboard_page():
    return render_template("dashboard.html")

# ─── Auth ─────────────────────────────────────────────────────────────────────

@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data      = request.get_json(silent=True) or {}
    doctor_id = data.get("doctor_id","").strip()
    pin       = data.get("pin","").strip()
    if not doctor_id or not pin:
        return jsonify({"error": "doctor_id and pin are required"}), 400
    row = query("SELECT * FROM doctors WHERE doctor_id=?", (doctor_id,), one=True)
    if not row or row["pin"] != pin:
        return jsonify({"error": "Invalid doctor_id or PIN"}), 401
    return jsonify({"token": create_token(doctor_id),
                    "doctor_name": row["doctor_name"],
                    "doctor_id": row["doctor_id"]}), 200

# ─── Appointments ─────────────────────────────────────────────────────────────

@app.route("/api/appointments/today", methods=["GET"])
@require_auth
def api_today(doctor_id):
    today = datetime.date.today().isoformat()
    rows  = query("SELECT * FROM appointments WHERE doctor_id=? AND start_time LIKE ? ORDER BY start_time",
                  (doctor_id, f"{today}%"))
    return jsonify({"date": today, "appointments": [appt_dict(r) for r in rows]}), 200

@app.route("/api/appointments/search", methods=["GET"])
@require_auth
def api_search(doctor_id):
    name = request.args.get("patient_name","").strip()
    time = request.args.get("time","").strip()
    sql  = "SELECT * FROM appointments WHERE doctor_id=?"
    args = [doctor_id]
    if name:
        sql += " AND patient_name LIKE ?"; args.append(f"%{name}%")
    if time:
        sql += " AND start_time LIKE ?";   args.append(f"%{time}%")
    rows = query(sql + " ORDER BY start_time", args)
    return jsonify({"results": [appt_dict(r) for r in rows]}), 200

@app.route("/api/appointments/cancel", methods=["POST"])
@require_auth
def api_cancel(doctor_id):
    data   = request.get_json(silent=True) or {}
    aid    = data.get("appointment_id")
    reason = data.get("reason","")
    if not aid:
        return jsonify({"error": "appointment_id is required"}), 400
    row = query("SELECT * FROM appointments WHERE id=?", (aid,), one=True)
    if not row or row["doctor_id"] != doctor_id:
        return jsonify({"error": "Appointment not found"}), 404
    if row["status"] in ("CANCELLED","NO_SHOW"):
        return jsonify({"error": f"Appointment is already {row['status']}"}), 409
    notes = f"Cancelled: {reason}" if reason else row["notes"]
    query("UPDATE appointments SET status='CANCELLED', notes=? WHERE id=?", (notes, aid), commit=True)
    return jsonify({"message": f"Appointment for {row['patient_name']} has been cancelled.",
                    "appointment": appt_dict(query("SELECT * FROM appointments WHERE id=?", (aid,), one=True))}), 200

@app.route("/api/appointments/reschedule", methods=["POST"])
@require_auth
def api_reschedule(doctor_id):
    data = request.get_json(silent=True) or {}
    aid  = data.get("appointment_id")
    ns   = data.get("new_start_time","").strip()
    ne   = data.get("new_end_time","").strip()
    if not all([aid, ns, ne]):
        return jsonify({"error": "appointment_id, new_start_time, new_end_time required"}), 400
    row = query("SELECT * FROM appointments WHERE id=?", (aid,), one=True)
    if not row or row["doctor_id"] != doctor_id:
        return jsonify({"error": "Appointment not found"}), 404
    try:
        dateparser.parse(ns); dateparser.parse(ne)
    except Exception:
        return jsonify({"error": "Invalid datetime format"}), 400
    if has_overlap(doctor_id, ns, ne, exclude_id=aid):
        return jsonify({"error": "Time slot conflicts with an existing appointment"}), 409
    query("UPDATE appointments SET status='RESCHEDULED', start_time=?, end_time=? WHERE id=?", (ns,ne,aid), commit=True)
    return jsonify({"message": f"Appointment for {row['patient_name']} rescheduled to {time_label(ns)}.",
                    "appointment": appt_dict(query("SELECT * FROM appointments WHERE id=?", (aid,), one=True))}), 200

@app.route("/api/appointments/no_show", methods=["POST"])
@require_auth
def api_no_show(doctor_id):
    data = request.get_json(silent=True) or {}
    aid  = data.get("appointment_id")
    if not aid:
        return jsonify({"error": "appointment_id is required"}), 400
    row = query("SELECT * FROM appointments WHERE id=?", (aid,), one=True)
    if not row or row["doctor_id"] != doctor_id:
        return jsonify({"error": "Appointment not found"}), 404
    query("UPDATE appointments SET status='NO_SHOW' WHERE id=?", (aid,), commit=True)
    return jsonify({"message": f"{row['patient_name']} marked as no-show.",
                    "appointment": appt_dict(query("SELECT * FROM appointments WHERE id=?", (aid,), one=True))}), 200

# ─── Slots ────────────────────────────────────────────────────────────────────

@app.route("/api/slots/block", methods=["POST"])
@require_auth
def api_block(doctor_id):
    data   = request.get_json(silent=True) or {}
    start  = data.get("start_time","").strip()
    end    = data.get("end_time","").strip()
    reason = data.get("reason","Blocked")
    if not start or not end:
        return jsonify({"error": "start_time and end_time are required"}), 400
    try:
        dateparser.parse(start); dateparser.parse(end)
    except Exception:
        return jsonify({"error": "Invalid datetime format"}), 400
    if has_overlap(doctor_id, start, end):
        return jsonify({"error": "Slot overlaps with an existing appointment"}), 409
    new_id = query(
        "INSERT INTO appointments (doctor_id,patient_name,patient_id,start_time,end_time,status,visit_type,notes) VALUES (?,?,?,?,?,?,?,?)",
        (doctor_id,"BLOCKED","BLOCKED",start,end,"BLOCKED","NEW",reason), commit=True)
    row = query("SELECT * FROM appointments WHERE id=?", (new_id,), one=True)
    return jsonify({"message": f"Slot blocked from {time_label(start)} to {time_label(end)}.",
                    "appointment": appt_dict(row)}), 201

# ─── Voice (ElevenLabs) ───────────────────────────────────────────────────────

VALID_INTENTS = {"TODAY_SCHEDULE","CANCEL","RESCHEDULE","NO_SHOW","BLOCK","SEARCH"}

@app.route("/api/voice/command", methods=["POST"])
@require_auth
def api_voice(doctor_id):
    data   = request.get_json(silent=True) or {}
    intent = data.get("intent","").upper().strip()
    p      = data.get("parameters", {})

    if intent not in VALID_INTENTS:
        return jsonify({"speech": "I didn't understand that command. Please try again.",
                        "data": {"error": f"Unknown intent '{intent}'"}}), 400

    if intent == "TODAY_SCHEDULE":
        today = datetime.date.today().isoformat()
        rows  = query("SELECT * FROM appointments WHERE doctor_id=? AND start_time LIKE ? AND status='CONFIRMED' ORDER BY start_time",
                      (doctor_id, f"{today}%"))
        if not rows:
            speech = "You have no confirmed appointments today, Doctor."
        else:
            first = rows[0]
            speech = f"You have {len(rows)} confirmed appointment{'s' if len(rows)!=1 else ''} today. First: {first['patient_name']} at {time_label(first['start_time'])}."
        return jsonify({"speech": speech, "data": {"appointments": [appt_dict(r) for r in rows]}}), 200

    if intent == "SEARCH":
        name = p.get("patient_name",""); time = p.get("time","")
        sql  = "SELECT * FROM appointments WHERE doctor_id=?"
        args = [doctor_id]
        if name: sql += " AND patient_name LIKE ?"; args.append(f"%{name}%")
        if time: sql += " AND start_time LIKE ?";   args.append(f"%{time}%")
        rows = query(sql + " ORDER BY start_time", args)
        if not rows:
            speech = "No appointments found matching that search."
        else:
            r = rows[0]
            speech = f"Found {len(rows)} appointment(s). First: {r['patient_name']} at {time_label(r['start_time'])}, status {r['status']}."
        return jsonify({"speech": speech, "data": {"results": [appt_dict(r) for r in rows]}}), 200

    if intent == "CANCEL":
        aid    = p.get("appointment_id")
        reason = p.get("reason","")
        if not aid:
            return jsonify({"speech": "Please specify which appointment to cancel.", "data": {}}), 400
        row = query("SELECT * FROM appointments WHERE id=?", (aid,), one=True)
        if not row or row["doctor_id"] != doctor_id:
            return jsonify({"speech": "I couldn't find that appointment.", "data": {}}), 404
        if row["status"] in ("CANCELLED","NO_SHOW"):
            return jsonify({"speech": f"That appointment is already {row['status'].lower()}.", "data": appt_dict(row)}), 409
        notes = f"Cancelled: {reason}" if reason else row["notes"]
        query("UPDATE appointments SET status='CANCELLED', notes=? WHERE id=?", (notes, aid), commit=True)
        updated = query("SELECT * FROM appointments WHERE id=?", (aid,), one=True)
        return jsonify({"speech": f"Done. {row['patient_name']}'s appointment at {time_label(row['start_time'])} has been cancelled.",
                        "data": appt_dict(updated)}), 200

    if intent == "RESCHEDULE":
        aid = p.get("appointment_id"); ns = p.get("new_start_time",""); ne = p.get("new_end_time","")
        if not all([aid, ns, ne]):
            return jsonify({"speech": "I need the appointment ID, new start time, and end time.", "data": {}}), 400
        row = query("SELECT * FROM appointments WHERE id=?", (aid,), one=True)
        if not row or row["doctor_id"] != doctor_id:
            return jsonify({"speech": "I couldn't find that appointment.", "data": {}}), 404
        if has_overlap(doctor_id, ns, ne, exclude_id=aid):
            return jsonify({"speech": "That slot conflicts with another appointment.", "data": {}}), 409
        query("UPDATE appointments SET status='RESCHEDULED', start_time=?, end_time=? WHERE id=?", (ns,ne,aid), commit=True)
        updated = query("SELECT * FROM appointments WHERE id=?", (aid,), one=True)
        return jsonify({"speech": f"Rescheduled. {row['patient_name']}'s appointment is now at {time_label(ns)}.",
                        "data": appt_dict(updated)}), 200

    if intent == "NO_SHOW":
        aid = p.get("appointment_id")
        if not aid:
            return jsonify({"speech": "Please specify which appointment.", "data": {}}), 400
        row = query("SELECT * FROM appointments WHERE id=?", (aid,), one=True)
        if not row or row["doctor_id"] != doctor_id:
            return jsonify({"speech": "I couldn't find that appointment.", "data": {}}), 404
        query("UPDATE appointments SET status='NO_SHOW' WHERE id=?", (aid,), commit=True)
        updated = query("SELECT * FROM appointments WHERE id=?", (aid,), one=True)
        return jsonify({"speech": f"Noted. {row['patient_name']} has been marked as a no-show.",
                        "data": appt_dict(updated)}), 200

    if intent == "BLOCK":
        start = p.get("start_time",""); end = p.get("end_time",""); reason = p.get("reason","Blocked by doctor")
        if not start or not end:
            return jsonify({"speech": "I need a start and end time to block a slot.", "data": {}}), 400
        if has_overlap(doctor_id, start, end):
            return jsonify({"speech": "That slot overlaps with an existing appointment.", "data": {}}), 409
        new_id = query("INSERT INTO appointments (doctor_id,patient_name,patient_id,start_time,end_time,status,visit_type,notes) VALUES (?,?,?,?,?,?,?,?)",
                       (doctor_id,"BLOCKED","BLOCKED",start,end,"BLOCKED","NEW",reason), commit=True)
        row = query("SELECT * FROM appointments WHERE id=?", (new_id,), one=True)
        return jsonify({"speech": f"Slot blocked from {time_label(start)} to {time_label(end)}.",
                        "data": appt_dict(row)}), 201

    return jsonify({"speech": "Something went wrong.", "data": {}}), 500

# ─── Start ────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
