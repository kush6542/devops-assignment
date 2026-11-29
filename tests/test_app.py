"""Pytest suite for ACEest Fitness & Gym Flask API."""

import os
import tempfile
import pytest
import app as my_app


@pytest.fixture
def client():
    """Provide a Flask test client backed by a fresh temporary SQLite DB."""
    db_file, db_path = tempfile.mkstemp()
    my_app.DB_NAME = db_path
    my_app.init_db()

    my_app.app.config["TESTING"] = True
    with my_app.app.test_client() as test_client:
        yield test_client

    os.close(db_file)
    if os.path.exists(db_path):
        os.unlink(db_path)


def test_home_route(client):
    res = client.get("/")
    assert res.status_code == 200
    assert res.get_json()["status"] == "healthy"
    assert res.headers.get("X-App-Version") == my_app.APP_VERSION


def test_get_programs(client):
    res = client.get("/programs")
    assert res.status_code == 200
    progs = res.get_json()["programs"]
    assert "Fat Loss (FL)" in progs
    assert "Muscle Gain (MG)" in progs


def test_calc_calories_success(client):
    data = {"weight": 70, "program": "Fat Loss (FL)"}
    res = client.post("/calculate-calories", json=data)
    assert res.status_code == 200
    assert res.get_json()["daily_calories"] == 1540


def test_calc_calories_bad_program(client):
    data = {"weight": 70, "program": "Zumba"}
    res = client.post("/calculate-calories", json=data)
    assert res.status_code == 400


def test_save_and_fetch_client(client):
    payload = {
        "name": "Rohan",
        "age": 24,
        "height": 175,
        "weight": 75,
        "program": "Muscle Gain (MG)",
    }
    res = client.post("/clients", json=payload)
    assert res.status_code == 201

    res2 = client.get("/clients/Rohan")
    assert res2.status_code == 200
    body = res2.get_json()
    assert body["name"] == "Rohan"
    assert body["height"] == 175.0
    assert body["calories"] == 75 * 35


def test_list_clients(client):
    client.post("/clients", json={"name": "Zara", "program": "Fat Loss (FL)"})
    client.post("/clients", json={"name": "Aman", "program": "Beginner (BG)"})
    res = client.get("/clients")
    assert res.status_code == 200
    data = res.get_json()
    assert data["count"] == 2
    assert [c["name"] for c in data["clients"]] == ["Aman", "Zara"]


def test_client_not_found(client):
    res = client.get("/clients/RandomGuy")
    assert res.status_code == 404


def test_log_and_get_adherence(client):
    payload = {"client_name": "Rohan", "week": "Week 1", "adherence": 80}
    res = client.post("/progress", json=payload)
    assert res.status_code == 201

    res_get = client.get("/progress/Rohan")
    assert res_get.status_code == 200
    assert len(res_get.get_json()["progress"]) == 1
    assert res_get.get_json()["progress"][0]["adherence"] == 80


def test_invalid_adherence_val(client):
    payload = {"client_name": "Rohan", "week": "Week 1", "adherence": 150}
    res = client.post("/progress", json=payload)
    assert res.status_code == 400


def test_home_reports_version(client):
    res = client.get("/")
    assert res.get_json()["app"] == "ACEest Fitness Management"
    assert "version" in res.get_json()


def test_programs_have_workout_and_diet(client):
    progs = client.get("/programs").get_json()["programs"]
    assert "Beginner (BG)" in progs
    for details in progs.values():
        assert details["factor"] > 0
        assert details["workout"]
        assert details["diet"]


@pytest.mark.parametrize(
    "program, factor",
    [
        ("Fat Loss (FL)", 22),
        ("Muscle Gain (MG)", 35),
        ("Beginner (BG)", 26),
    ],
)
def test_calc_calories_each_program(client, program, factor):
    res = client.post("/calculate-calories", json={"weight": 80, "program": program})
    assert res.status_code == 200
    assert res.get_json()["daily_calories"] == 80 * factor


def test_calc_calories_accepts_numeric_string(client):
    res = client.post("/calculate-calories", json={"weight": "60.5", "program": "Beginner (BG)"})
    assert res.status_code == 200
    assert res.get_json()["daily_calories"] == int(60.5 * 26)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"program": "Fat Loss (FL)"},
        {"weight": 70},
        {"weight": "abc", "program": "Fat Loss (FL)"},
        {"weight": 0, "program": "Fat Loss (FL)"},
        {"weight": -5, "program": "Fat Loss (FL)"},
    ],
)
def test_calc_calories_invalid_input(client, payload):
    res = client.post("/calculate-calories", json=payload)
    assert res.status_code == 400
    assert "error" in res.get_json()


def test_add_client_without_weight(client):
    res = client.post("/clients", json={"name": "Asha", "program": "Beginner (BG)"})
    assert res.status_code == 201
    assert client.get("/clients/Asha").get_json()["calories"] is None


def test_add_client_updates_existing(client):
    client.post("/clients", json={"name": "Vikram", "weight": 70, "program": "Fat Loss (FL)"})
    res = client.post("/clients", json={"name": "Vikram", "weight": 80, "program": "Muscle Gain (MG)"})
    assert res.status_code == 201
    saved = client.get("/clients/Vikram").get_json()
    assert saved["program"] == "Muscle Gain (MG)"
    assert saved["calories"] == 80 * 35


@pytest.mark.parametrize(
    "payload",
    [
        {"program": "Fat Loss (FL)"},
        {"name": "   ", "program": "Fat Loss (FL)"},
        {"name": "Meena"},
        {"name": "Meena", "program": "Yoga"},
        {"name": "Meena", "program": "Fat Loss (FL)", "weight": "heavy"},
        {"name": "Meena", "program": "Fat Loss (FL)", "height": -10},
    ],
)
def test_add_client_invalid_input(client, payload):
    res = client.post("/clients", json=payload)
    assert res.status_code == 400


@pytest.mark.parametrize("adherence", [0, 100])
def test_log_adherence_boundaries(client, adherence):
    res = client.post("/progress", json={"client_name": "Rohan", "week": "Week 2", "adherence": adherence})
    assert res.status_code == 201
    assert res.get_json()["adherence"] == adherence


@pytest.mark.parametrize(
    "payload",
    [
        {"week": "Week 1", "adherence": 50},
        {"client_name": "Rohan", "adherence": 50},
        {"client_name": "Rohan", "week": "Week 1"},
        {"client_name": "Rohan", "week": "Week 1", "adherence": -1},
        {"client_name": "Rohan", "week": "Week 1", "adherence": "high"},
    ],
)
def test_log_adherence_invalid_input(client, payload):
    res = client.post("/progress", json=payload)
    assert res.status_code == 400


@pytest.mark.parametrize(
    "height_cm, weight, expected_cat",
    [
        (175, 50, "Underweight"),
        (175, 68, "Normal"),
        (175, 85, "Overweight"),
        (175, 100, "Obese"),
    ],
)
def test_bmi_categories(client, height_cm, weight, expected_cat):
    res = client.post("/bmi", json={"height_cm": height_cm, "weight": weight})
    assert res.status_code == 200
    body = res.get_json()
    assert body["category"] == expected_cat
    assert body["risk_note"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"height_cm": 175},
        {"weight": 70},
        {"height_cm": 0, "weight": 70},
        {"height_cm": 175, "weight": "heavy"},
    ],
)
def test_bmi_invalid_input(client, payload):
    res = client.post("/bmi", json=payload)
    assert res.status_code == 400


def test_log_and_fetch_workouts(client):
    payload = {
        "client_name": "Rohan",
        "date": "2026-11-29",
        "workout_type": "Strength",
        "duration_min": 45,
        "notes": "Squats 5x5",
    }
    res = client.post("/workouts", json=payload)
    assert res.status_code == 201
    assert res.get_json()["workout"]["duration_min"] == 45

    res_get = client.get("/workouts/Rohan")
    assert res_get.status_code == 200
    assert len(res_get.get_json()["workouts"]) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"client_name": "Rohan", "date": "2026-11-29"},
        {"client_name": "Rohan", "date": "2026-11-29", "workout_type": "Cardio", "duration_min": 0},
        {"client_name": "Rohan", "date": "2026-11-29", "workout_type": "Cardio", "duration_min": "long"},
    ],
)
def test_workouts_invalid_input(client, payload):
    res = client.post("/workouts", json=payload)
    assert res.status_code == 400


def test_log_and_fetch_metrics_syncs_client_weight(client):
    client.post("/clients", json={"name": "Rohan", "weight": 80, "program": "Fat Loss (FL)"})
    res = client.post(
        "/metrics",
        json={"client_name": "Rohan", "date": "2026-11-29", "weight": 76, "waist": 82, "bodyfat": 18.5},
    )
    assert res.status_code == 201

    client_data = client.get("/clients/Rohan").get_json()
    assert client_data["weight"] == 76.0
    assert client_data["calories"] == 76 * 22

    history = client.get("/metrics/Rohan").get_json()["metrics"]
    assert len(history) == 1
    assert history[0]["waist"] == 82.0


@pytest.mark.parametrize(
    "payload",
    [
        {"date": "2026-11-29"},
        {"client_name": "Rohan"},
        {"client_name": "Rohan", "date": "2026-11-29", "weight": -5},
    ],
)
def test_metrics_invalid_input(client, payload):
    res = client.post("/metrics", json=payload)
    assert res.status_code == 400


def test_health_and_version_endpoints(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.get_json()["database"] == "connected"

    ver = client.get("/version")
    assert ver.status_code == 200
    assert ver.get_json()["version"] == my_app.APP_VERSION
    assert ver.headers.get("X-App-Variant") == my_app.APP_VARIANT


def test_membership_get_and_update(client):
    client.post(
        "/clients",
        json={
            "name": "Kiran",
            "program": "Beginner (BG)",
            "membership_status": "Active",
            "membership_end": "2027-01-01",
        },
    )
    res = client.get("/clients/Kiran/membership")
    assert res.status_code == 200
    assert res.get_json()["membership_status"] == "Active"

    upd = client.put(
        "/clients/Kiran/membership",
        json={"membership_status": "Paused", "membership_end": "2027-02-01"},
    )
    assert upd.status_code == 200
    assert upd.get_json()["membership_status"] == "Paused"
    assert upd.get_json()["membership_end"] == "2027-02-01"


def test_membership_validation_and_not_found(client):
    assert client.get("/clients/Ghost/membership").status_code == 404
    client.post("/clients", json={"name": "Kiran", "program": "Beginner (BG)"})
    assert client.put("/clients/Kiran/membership", json={"membership_status": "VIP"}).status_code == 400
    bad_status = {"name": "Kiran", "program": "Beginner (BG)", "membership_status": "VIP"}
    assert client.post("/clients", json=bad_status).status_code == 400
    assert client.post("/clients", json={"name": "Kiran", "program": "Beginner (BG)", "target_weight": -1}).status_code == 400


def test_client_summary_aggregation(client):
    client.post(
        "/clients",
        json={
            "name": "Neha",
            "height": 165,
            "weight": 62,
            "program": "Fat Loss (FL)",
            "target_weight": 58,
            "target_adherence": 90,
        },
    )
    client.post(
        "/workouts",
        json={"client_name": "Neha", "date": "2026-11-28", "workout_type": "HIIT", "duration_min": 30},
    )
    client.post(
        "/workouts",
        json={"client_name": "Neha", "date": "2026-11-29", "workout_type": "Strength", "duration_min": 45},
    )
    client.post("/progress", json={"client_name": "Neha", "week": "Week 1", "adherence": 80})
    client.post("/progress", json={"client_name": "Neha", "week": "Week 2", "adherence": 90})

    res = client.get("/clients/Neha/summary")
    assert res.status_code == 200
    body = res.get_json()
    assert body["workouts_logged"] == 2
    assert body["total_workout_minutes"] == 75
    assert body["weeks_tracked"] == 2
    assert body["average_adherence"] == 85.0
    assert body["bmi"]["category"] == "Normal"


def test_client_summary_not_found(client):
    assert client.get("/clients/Nobody/summary").status_code == 404


def test_recommend_program_by_goal_and_bmi(client):
    client.post("/clients", json={"name": "Dev", "height": 170, "weight": 85, "program": "Beginner (BG)"})
    rec_bmi = client.post("/clients/Dev/recommend", json={"apply": True})
    assert rec_bmi.status_code == 200
    assert rec_bmi.get_json()["recommended_program"] == "Fat Loss (FL)"
    assert client.get("/clients/Dev").get_json()["program"] == "Fat Loss (FL)"

    rec_goal = client.post("/clients/Dev/recommend", json={"goal": "muscle_gain", "apply": False})
    assert rec_goal.status_code == 200
    assert rec_goal.get_json()["recommended_program"] == "Muscle Gain (MG)"
    assert client.get("/clients/Dev").get_json()["program"] == "Fat Loss (FL)"


def test_recommend_program_not_found_and_underweight(client):
    assert client.post("/clients/Missing/recommend", json={}).status_code == 404
    client.post("/clients", json={"name": "Thin", "height": 180, "weight": 52, "program": "Beginner (BG)"})
    res = client.post("/clients/Thin/recommend", json={})
    assert res.get_json()["recommended_program"] == "Muscle Gain (MG)"
