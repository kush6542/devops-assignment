"""ACEest Fitness & Gym - Flask REST API (v3.0.0)."""

import os
import sqlite3
from flask import Flask, jsonify, request

app = Flask(__name__)
DB_NAME = os.getenv("ACEEST_DB", "aceest_fitness.db")
APP_VERSION = os.getenv("APP_VERSION", "3.0.0")
APP_VARIANT = os.getenv("APP_VARIANT", "stable")

PROGRAM_FAT_LOSS = "Fat Loss (FL)"
PROGRAM_MUSCLE_GAIN = "Muscle Gain (MG)"
PROGRAM_BEGINNER = "Beginner (BG)"
ERR_CLIENT_NOT_FOUND = "client not found"

PROGRAM_FACTORS = {
    PROGRAM_FAT_LOSS: {
        "factor": 22,
        "workout": "Mon: Squat 5x5, Tue: Assault Bike 20min, Wed: Bench, Thu: Deadlift, Fri: Cardio",
        "diet": "Egg whites, grilled chicken, brown rice, fish curry (~2000 kcal)",
    },
    PROGRAM_MUSCLE_GAIN: {
        "factor": 35,
        "workout": "Mon: Squat 5x5, Tue: Bench 5x5, Wed: Deadlift 4x6, Thu: Front Squat, Fri: Press",
        "diet": "Eggs, PB oats, chicken biryani, mutton curry (~3200 kcal)",
    },
    PROGRAM_BEGINNER: {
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

VALID_MEMBERSHIP_STATUSES = {"Active", "Paused", "Expired"}

GOAL_PROGRAM_MAP = {
    "fat_loss": PROGRAM_FAT_LOSS,
    "muscle_gain": PROGRAM_MUSCLE_GAIN,
    "beginner": PROGRAM_BEGINNER,
}


def get_db():
    """Open a SQLite connection with row dictionary access."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def _fetch_client_row(cursor, name):
    """Fetch a single client row by name."""
    cursor.execute("SELECT * FROM clients WHERE name = ?", (name,))
    return cursor.fetchone()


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
            calories INTEGER,
            target_weight REAL,
            target_adherence INTEGER,
            membership_status TEXT DEFAULT 'Active',
            membership_end TEXT
        )
        """
    )
    for col, col_def in (
        ("height", "REAL"),
        ("target_weight", "REAL"),
        ("target_adherence", "INTEGER"),
        ("membership_status", "TEXT DEFAULT 'Active'"),
        ("membership_end", "TEXT"),
    ):
        _ensure_column(c, "clients", col, col_def)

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


def _parse_optional_positive_float(body, key, err_msg=None):
    """Parse an optional positive float from request body."""
    val = body.get(key)
    if val is None:
        return None, None
    parsed, err = _parse_positive_float(val, key)
    if err:
        return None, err_msg or err
    return parsed, None


def _classify_bmi(bmi):
    """Return (category, risk_note) matching ACEest baseline thresholds."""
    for threshold, category, risk in BMI_CATEGORIES:
        if bmi < threshold:
            return category, risk
    return "Obese", "Higher risk; prioritize fat loss, consistency, and supervision."


def _compute_bmi(height_cm, weight_kg):
    """Compute BMI dict when both height and weight are positive."""
    if not height_cm or not weight_kg or height_cm <= 0 or weight_kg <= 0:
        return None
    bmi = round(weight_kg / ((height_cm / 100.0) ** 2), 1)
    category, risk_note = _classify_bmi(bmi)
    return {"bmi": bmi, "category": category, "risk_note": risk_note}


init_db()


@app.after_request
def attach_version_headers(response):
    """Attach service version and variant headers for deployment verification."""
    response.headers["X-App-Version"] = APP_VERSION
    response.headers["X-App-Variant"] = APP_VARIANT
    return response


@app.route("/", methods=["GET"])
def home():
    """Basic health and version metadata endpoint."""
    return jsonify({
        "status": "healthy",
        "app": "ACEest Fitness Management",
        "version": APP_VERSION,
        "variant": APP_VARIANT,
    }), 200


@app.route("/health", methods=["GET"])
def health_check():
    """Readiness/liveness probe validating database connectivity."""
    try:
        conn = get_db()
        conn.execute("SELECT 1")
        conn.close()
    except sqlite3.Error as exc:
        return jsonify({"status": "unhealthy", "error": str(exc), "version": APP_VERSION}), 503
    return jsonify({
        "status": "healthy",
        "database": "connected",
        "version": APP_VERSION,
        "variant": APP_VARIANT,
    }), 200


@app.route("/version", methods=["GET"])
def get_version():
    """Return explicit service version and deployment variant."""
    return jsonify({
        "app": "ACEest Fitness Management",
        "version": APP_VERSION,
        "variant": APP_VARIANT,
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

    bmi_info = _compute_bmi(h_cm, w_kg)
    return jsonify({"height_cm": h_cm, "weight": w_kg, **bmi_info}), 200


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
    program = body.get("program")
    membership_status = body.get("membership_status", "Active")
    membership_end = body.get("membership_end")
    target_adherence = body.get("target_adherence")

    if not name or not program:
        return jsonify({"error": "name and program cannot be empty"}), 400
    if program not in PROGRAM_FACTORS:
        return jsonify({"error": "invalid program name"}), 400
    if membership_status not in VALID_MEMBERSHIP_STATUSES:
        return jsonify({"error": "invalid membership_status"}), 400

    h_val, err = _parse_optional_positive_float(body, "height")
    if err:
        return jsonify({"error": err}), 400
    w_val, err = _parse_optional_positive_float(body, "weight", "weight is invalid")
    if err:
        return jsonify({"error": err}), 400
    tw_val, err = _parse_optional_positive_float(body, "target_weight")
    if err:
        return jsonify({"error": err}), 400

    cal = int(w_val * PROGRAM_FACTORS[program]["factor"]) if w_val is not None else None

    conn = get_db()
    c = conn.cursor()
    try:
        c.execute(
            """
            INSERT INTO clients (
                name, age, height, weight, program, calories,
                target_weight, target_adherence, membership_status, membership_end
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                age=excluded.age,
                height=COALESCE(excluded.height, clients.height),
                weight=excluded.weight,
                program=excluded.program,
                calories=excluded.calories,
                target_weight=COALESCE(excluded.target_weight, clients.target_weight),
                target_adherence=COALESCE(excluded.target_adherence, clients.target_adherence),
                membership_status=excluded.membership_status,
                membership_end=COALESCE(excluded.membership_end, clients.membership_end)
            """,
            (name, age, h_val, w_val, program, cal, tw_val, target_adherence, membership_status, membership_end),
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
            "target_weight": tw_val,
            "target_adherence": target_adherence,
            "membership_status": membership_status,
            "membership_end": membership_end,
        },
    }), 201


@app.route("/clients/<string:name>", methods=["GET"])
def get_client_by_name(name):
    """Fetch a single client profile by name."""
    conn = get_db()
    c = conn.cursor()
    row = _fetch_client_row(c, name)
    conn.close()

    if not row:
        return jsonify({"error": ERR_CLIENT_NOT_FOUND}), 404
    return jsonify(dict(row)), 200


@app.route("/clients/<string:name>/membership", methods=["GET", "PUT"])
def manage_membership(name):
    """Check or update a client's membership status and renewal date."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT name, membership_status, membership_end FROM clients WHERE name = ?", (name,))
    row = c.fetchone()

    if not row:
        conn.close()
        return jsonify({"error": ERR_CLIENT_NOT_FOUND}), 404

    if request.method == "GET":
        conn.close()
        return jsonify({
            "name": row["name"],
            "membership_status": row["membership_status"] or "Active",
            "membership_end": row["membership_end"],
        }), 200

    body = request.get_json() or {}
    new_status = body.get("membership_status", row["membership_status"] or "Active")
    new_end = body.get("membership_end", row["membership_end"])
    if new_status not in VALID_MEMBERSHIP_STATUSES:
        conn.close()
        return jsonify({"error": "invalid membership_status"}), 400

    c.execute(
        "UPDATE clients SET membership_status = ?, membership_end = ? WHERE name = ?",
        (new_status, new_end, name),
    )
    conn.commit()
    conn.close()
    return jsonify({
        "message": "membership updated",
        "name": name,
        "membership_status": new_status,
        "membership_end": new_end,
    }), 200


@app.route("/clients/<string:name>/summary", methods=["GET"])
def get_client_summary(name):
    """Aggregate client profile, adherence average, workout totals, and BMI."""
    conn = get_db()
    c = conn.cursor()
    client_row = _fetch_client_row(c, name)
    if not client_row:
        conn.close()
        return jsonify({"error": ERR_CLIENT_NOT_FOUND}), 404

    c.execute("SELECT COUNT(*) AS cnt, COALESCE(SUM(duration_min), 0) AS mins FROM workouts WHERE client_name = ?", (name,))
    w_stats = c.fetchone()
    c.execute("SELECT AVG(adherence) AS avg_adh, COUNT(*) AS weeks FROM progress WHERE client_name = ?", (name,))
    p_stats = c.fetchone()
    conn.close()

    client_dict = dict(client_row)
    avg_adh = round(p_stats["avg_adh"], 1) if p_stats["avg_adh"] is not None else None
    bmi_info = _compute_bmi(client_dict.get("height"), client_dict.get("weight"))

    return jsonify({
        "client": client_dict,
        "workouts_logged": w_stats["cnt"],
        "total_workout_minutes": w_stats["mins"],
        "weeks_tracked": p_stats["weeks"],
        "average_adherence": avg_adh,
        "bmi": bmi_info,
    }), 200


@app.route("/clients/<string:name>/recommend", methods=["POST"])
def recommend_program(name):
    """Recommend a fitness program from goal or BMI and optionally apply it."""
    body = request.get_json() or {}
    goal = str(body.get("goal", "")).strip().lower()
    apply_change = bool(body.get("apply", False))

    conn = get_db()
    c = conn.cursor()
    client_row = _fetch_client_row(c, name)
    if not client_row:
        conn.close()
        return jsonify({"error": ERR_CLIENT_NOT_FOUND}), 404

    recommended = GOAL_PROGRAM_MAP.get(goal)
    if not recommended:
        bmi_info = _compute_bmi(client_row["height"], client_row["weight"])
        if bmi_info and bmi_info["bmi"] >= 25.0:
            recommended = PROGRAM_FAT_LOSS
        elif bmi_info and bmi_info["bmi"] < 18.5:
            recommended = PROGRAM_MUSCLE_GAIN
        else:
            recommended = PROGRAM_BEGINNER

    if apply_change:
        weight = client_row["weight"]
        new_cal = int(weight * PROGRAM_FACTORS[recommended]["factor"]) if weight else None
        c.execute(
            "UPDATE clients SET program = ?, calories = ? WHERE name = ?",
            (recommended, new_cal, name),
        )
        conn.commit()
    conn.close()

    return jsonify({
        "name": name,
        "recommended_program": recommended,
        "applied": apply_change,
        "details": PROGRAM_FACTORS[recommended],
    }), 200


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
