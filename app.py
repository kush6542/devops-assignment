"""ACEest Fitness & Gym - Flask REST API (v2.0.0)."""

import os
import sqlite3
from flask import Flask, jsonify, request

app = Flask(__name__)
DB_NAME = os.getenv("ACEEST_DB", "aceest_fitness.db")
APP_VERSION = os.getenv("APP_VERSION", "2.0.0")

PROGRAM_FACTORS = {
    "Fat Loss (FL)": {
        "factor": 22,
        "workout": "Mon: Squat 5x5, Tue: Assault Bike 20min, Wed: Bench, Thu: Deadlift, Fri: Cardio",
        "diet": "Egg whites, grilled chicken, brown rice, fish curry (~2000 kcal)",
    },
    "Muscle Gain (MG)": {
        "factor": 35,
        "workout": "Mon: Squat 5x5, Tue: Bench 5x5, Wed: Deadlift 4x6, Thu: Front Squat, Fri: Press",
        "diet": "Eggs, PB oats, chicken biryani, mutton curry (~3200 kcal)",
    },
    "Beginner (BG)": {
        "factor": 26,
        "workout": "Circuit: Air Squats, Ring Rows, Push-ups for form mastery",
        "diet": "Balanced meals (Idli, Dosa, Dal, Rice) with 120g protein",
    },
}

BMI_CATEGORIES = (
    (18.5, "Underweight", "Potential nutrient deficiency, low energy."),
    (25.0, "Normal", "Low risk if active and strong."),
    (30.0, "Overweight", "Moderate risk; focus on adherence and progressive activity."),
)


def get_db():
    """Open a SQLite connection with row dictionary access."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(cursor, table, column, definition):
    """Add a column to an existing SQLite table if it does not exist yet."""
    cursor.execute(f"PRAGMA table_info({table})")
    existing = {row["name"] for row in cursor.fetchall()}
    if column not in existing:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    """Create and migrate required SQLite tables."""
    conn = get_db()
    c = conn.cursor()
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS clients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            age INTEGER,
            height REAL,
            weight REAL,
            program TEXT NOT NULL,
            calories INTEGER
        )
        """
    )
    _ensure_column(c, "clients", "height", "REAL")

    c.execute(
        """
        CREATE TABLE IF NOT EXISTS progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_name TEXT NOT NULL,
            week TEXT NOT NULL,
            adherence INTEGER NOT NULL
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS workouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_name TEXT NOT NULL,
            date TEXT NOT NULL,
            workout_type TEXT NOT NULL,
            duration_min INTEGER NOT NULL,
            notes TEXT DEFAULT ''
        )
        """
    )
    c.execute(
        """
        CREATE TABLE IF NOT EXISTS metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_name TEXT NOT NULL,
            date TEXT NOT NULL,
            weight REAL,
            waist REAL,
            bodyfat REAL
        )
        """
    )
    conn.commit()
    conn.close()


def _parse_positive_float(value, field_name):
    """Parse a required positive float or return (None, error_message)."""
    try:
        parsed = float(value)
    except (ValueError, TypeError):
        return None, f"{field_name} must be a number"
    if parsed <= 0:
        return None, f"{field_name} must be positive"
    return parsed, None


def _classify_bmi(bmi):
    """Return (category, risk_note) matching ACEest baseline thresholds."""
    for threshold, category, risk in BMI_CATEGORIES:
        if bmi < threshold:
            return category, risk
    return "Obese", "Higher risk; prioritize fat loss, consistency, and supervision."


init_db()


@app.after_request
def attach_version_header(response):
    """Attach service version header for deployment verification."""
    response.headers["X-App-Version"] = APP_VERSION
    return response


@app.route("/", methods=["GET"])
def home():
    """Basic health and version metadata endpoint."""
    return jsonify({
        "status": "healthy",
        "app": "ACEest Fitness Management",
        "version": APP_VERSION,
    }), 200


@app.route("/programs", methods=["GET"])
def get_programs():
    """Return supported fitness programs and calorie factors."""
    return jsonify({"programs": PROGRAM_FACTORS}), 200


@app.route("/calculate-calories", methods=["POST"])
def calc_calories():
    """Calculate daily calories for a given weight and program."""
    body = request.get_json() or {}
    weight = body.get("weight")
    prog = body.get("program")

    if weight is None or not prog:
        return jsonify({"error": "weight and program are required fields"}), 400
    if prog not in PROGRAM_FACTORS:
        return jsonify({"error": "invalid program selected"}), 400

    w_val, err = _parse_positive_float(weight, "weight")
    if err:
        return jsonify({"error": err}), 400

    daily_cal = int(w_val * PROGRAM_FACTORS[prog]["factor"])
    return jsonify({
        "program": prog,
        "weight": w_val,
        "daily_calories": daily_cal,
    }), 200


@app.route("/bmi", methods=["POST"])
def calculate_bmi():
    """Compute BMI, category, and health risk note from height (cm) and weight (kg)."""
    body = request.get_json() or {}
    height = body.get("height_cm", body.get("height"))
    weight = body.get("weight")

    if height is None or weight is None:
        return jsonify({"error": "height_cm and weight are required"}), 400

    h_cm, err = _parse_positive_float(height, "height_cm")
    if err:
        return jsonify({"error": err}), 400
    w_kg, err = _parse_positive_float(weight, "weight")
    if err:
        return jsonify({"error": err}), 400

    bmi = round(w_kg / ((h_cm / 100.0) ** 2), 1)
    category, risk_note = _classify_bmi(bmi)
    return jsonify({
        "height_cm": h_cm,
        "weight": w_kg,
        "bmi": bmi,
        "category": category,
        "risk_note": risk_note,
    }), 200


@app.route("/clients", methods=["GET"])
def list_clients():
    """List all registered clients ordered by name."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM clients ORDER BY name ASC")
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify({"clients": rows, "count": len(rows)}), 200


@app.route("/clients", methods=["POST"])
def add_client():
    """Create or update a client profile."""
    body = request.get_json() or {}
    name = body.get("name", "").strip()
    age = body.get("age")
    height = body.get("height")
    weight = body.get("weight")
    program = body.get("program")

    if not name or not program:
        return jsonify({"error": "name and program cannot be empty"}), 400
    if program not in PROGRAM_FACTORS:
        return jsonify({"error": "invalid program name"}), 400

    h_val = None
    if height is not None:
        h_val, err = _parse_positive_float(height, "height")
        if err:
            return jsonify({"error": err}), 400

    w_val = None
    cal = None
    if weight is not None:
        w_val, err = _parse_positive_float(weight, "weight")
        if err:
            return jsonify({"error": "weight is invalid"}), 400
        cal = int(w_val * PROGRAM_FACTORS[program]["factor"])

    conn = get_db()
    c = conn.cursor()
    try:
        c.execute(
            """
            INSERT INTO clients (name, age, height, weight, program, calories)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                age=excluded.age,
                height=COALESCE(excluded.height, clients.height),
                weight=excluded.weight,
                program=excluded.program,
                calories=excluded.calories
            """,
            (name, age, h_val, w_val, program, cal),
        )
        conn.commit()
    finally:
        conn.close()

    return jsonify({
        "message": f"client {name} saved successfully",
        "client": {
            "name": name,
            "age": age,
            "height": h_val,
            "weight": w_val,
            "program": program,
            "calories": cal,
        },
    }), 201


@app.route("/clients/<string:name>", methods=["GET"])
def get_client_by_name(name):
    """Fetch a single client profile by name."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM clients WHERE name = ?", (name,))
    row = c.fetchone()
    conn.close()

    if not row:
        return jsonify({"error": "client not found"}), 404
    return jsonify(dict(row)), 200


@app.route("/progress", methods=["POST"])
def log_adherence():
    """Log weekly adherence percentage (0-100) for a client."""
    data = request.get_json() or {}
    client_name = data.get("client_name", "").strip()
    week = data.get("week", "").strip()
    adherence = data.get("adherence")

    if not client_name or not week or adherence is None:
        return jsonify({"error": "missing client_name, week or adherence"}), 400

    try:
        adh_val = int(adherence)
        if adh_val < 0 or adh_val > 100:
            return jsonify({"error": "adherence must be between 0 and 100"}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "adherence must be integer"}), 400

    conn = get_db()
    c = conn.cursor()
    c.execute(
        "INSERT INTO progress (client_name, week, adherence) VALUES (?, ?, ?)",
        (client_name, week, adh_val),
    )
    conn.commit()
    conn.close()

    return jsonify({"message": "progress logged", "adherence": adh_val}), 201


@app.route("/progress/<string:client_name>", methods=["GET"])
def get_progress(client_name):
    """Retrieve weekly adherence records for a client."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM progress WHERE client_name = ? ORDER BY id ASC", (client_name,))
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify({"client_name": client_name, "progress": rows}), 200


@app.route("/workouts", methods=["POST"])
def log_workout():
    """Log a training session for a client."""
    data = request.get_json() or {}
    client_name = data.get("client_name", "").strip()
    w_date = data.get("date", "").strip()
    w_type = data.get("workout_type", "").strip()
    duration = data.get("duration_min")
    notes = str(data.get("notes", "")).strip()

    if not client_name or not w_date or not w_type or duration is None:
        return jsonify({"error": "client_name, date, workout_type and duration_min are required"}), 400

    try:
        dur_val = int(duration)
        if dur_val <= 0:
            return jsonify({"error": "duration_min must be positive"}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "duration_min must be an integer"}), 400

    conn = get_db()
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO workouts (client_name, date, workout_type, duration_min, notes)
        VALUES (?, ?, ?, ?, ?)
        """,
        (client_name, w_date, w_type, dur_val, notes),
    )
    workout_id = c.lastrowid
    conn.commit()
    conn.close()

    return jsonify({
        "message": "workout logged",
        "workout": {
            "id": workout_id,
            "client_name": client_name,
            "date": w_date,
            "workout_type": w_type,
            "duration_min": dur_val,
            "notes": notes,
        },
    }), 201


@app.route("/workouts/<string:client_name>", methods=["GET"])
def get_workouts(client_name):
    """Retrieve logged workouts for a client."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM workouts WHERE client_name = ? ORDER BY id DESC", (client_name,))
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify({"client_name": client_name, "workouts": rows}), 200


@app.route("/metrics", methods=["POST"])
def log_metrics():
    """Log body metrics (weight, waist, bodyfat) and sync client weight if present."""
    data = request.get_json() or {}
    client_name = data.get("client_name", "").strip()
    m_date = data.get("date", "").strip()
    weight = data.get("weight")
    waist = data.get("waist")
    bodyfat = data.get("bodyfat")

    if not client_name or not m_date:
        return jsonify({"error": "client_name and date are required"}), 400

    w_val = None
    if weight is not None:
        w_val, err = _parse_positive_float(weight, "weight")
        if err:
            return jsonify({"error": err}), 400

    conn = get_db()
    c = conn.cursor()
    c.execute(
        """
        INSERT INTO metrics (client_name, date, weight, waist, bodyfat)
        VALUES (?, ?, ?, ?, ?)
        """,
        (client_name, m_date, w_val, waist, bodyfat),
    )
    if w_val is not None:
        c.execute("SELECT program FROM clients WHERE name = ?", (client_name,))
        row = c.fetchone()
        if row and row["program"] in PROGRAM_FACTORS:
            new_cal = int(w_val * PROGRAM_FACTORS[row["program"]]["factor"])
            c.execute(
                "UPDATE clients SET weight = ?, calories = ? WHERE name = ?",
                (w_val, new_cal, client_name),
            )
    conn.commit()
    conn.close()

    return jsonify({
        "message": "metrics logged",
        "metrics": {
            "client_name": client_name,
            "date": m_date,
            "weight": w_val,
            "waist": waist,
            "bodyfat": bodyfat,
        },
    }), 201


@app.route("/metrics/<string:client_name>", methods=["GET"])
def get_metrics(client_name):
    """Retrieve body metrics history for a client."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM metrics WHERE client_name = ? ORDER BY id DESC", (client_name,))
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify({"client_name": client_name, "metrics": rows}), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
