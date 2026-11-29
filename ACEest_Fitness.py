"""Entrypoint alias for ACEest Fitness & Gym Flask application."""

from app import app, init_db  # noqa: F401

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
