import os
from datetime import datetime
from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from models import get_db
from routes import admin_required, login_required

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Username and password are required.", "danger")
            return render_template("login.html")

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username = ? AND is_active = 1", (username,)
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid username or password.", "danger")
            return render_template("login.html")

        session.clear()
        session["user_id"] = user["id"]
        session["username"] = user["username"]
        session["name"] = user["name"]
        session["role"] = user["role"]
        flash(f"Welcome back, {user['name']}!", "success")
        return redirect(url_for("dashboard.index"))

    return render_template("login.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/users", methods=["GET", "POST"])
@admin_required
def users():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "cashier")

        if not name or not username or not password:
            flash("All fields are required to create a user.", "danger")
        elif role not in ("admin", "cashier"):
            flash("Invalid role selected.", "danger")
        else:
            existing = db.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
            if existing:
                flash("Username already exists.", "danger")
            else:
                db.execute(
                    "INSERT INTO users (name, username, password_hash, role) VALUES (?, ?, ?, ?)",
                    (name, username, generate_password_hash(password), role),
                )
                db.commit()
                flash(f"User '{username}' created.", "success")
                return redirect(url_for("auth.users"))

    all_users = db.execute(
        "SELECT id, name, username, role, is_active, created_at FROM users ORDER BY id"
    ).fetchall()
    return render_template("users.html", users=all_users)


@auth_bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id):
    if user_id == session.get("user_id"):
        flash("You cannot deactivate your own account.", "warning")
        return redirect(url_for("auth.users"))

    db = get_db()
    user = db.execute("SELECT id, is_active FROM users WHERE id = ?", (user_id,)).fetchone()
    if user:
        new_status = 0 if user["is_active"] else 1
        db.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_status, user_id))
        db.commit()
        flash("User status updated.", "success")
    return redirect(url_for("auth.users"))


@auth_bp.route("/backup")
@admin_required
def backup_db():
    db_path = current_app.config["DATABASE_PATH"]
    if not os.path.exists(db_path):
        flash("Database file not found.", "danger")
        return redirect(url_for("dashboard.index"))

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        db_path,
        as_attachment=True,
        download_name=f"shop_backup_{stamp}.db",
    )

