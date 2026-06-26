"""
Main Flask Application - AI-Based Smart Home Issue Diagnosis and Booking System
Full-featured with authentication, customer/worker/admin flows, reviews, and more.
"""
import os
import random
import sqlite3
import sys
sys.path.append(os.path.dirname(__file__))
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    jsonify, session, flash, abort
)
from werkzeug.security import generate_password_hash, check_password_hash
from markupsafe import escape

import predict as ai

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev_secret_key_change_in_production")
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max upload
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.db")

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ---------------------------------------------------------------------------
# Database Helper
# ---------------------------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def close_db(conn):
    if conn:
        conn.close()

# ---------------------------------------------------------------------------
# Auth Decorators
# ---------------------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def customer_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id") or session.get("user_role") != "customer":
            flash("Customer access required.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def worker_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id") or session.get("user_role") != "worker":
            flash("Worker access required.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("user_id") or session.get("user_role") != "admin":
            flash("Admin access required.", "error")
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
MOCK_DISTANCES = [0.8, 1.2, 1.5, 2.1, 2.4, 3.0, 3.5, 4.2, 5.0, 5.8, 6.1, 7.3, 8.0, 9.2, 10.5]

def score_worker(worker, predicted_category):
    """Weighted score: rating × 0.4 + experience_score × 0.3 + category_match × 0.3"""
    rating_score = float(worker["rating"]) / 5.0
    exp_score = min(float(worker["experience_years"]) / 20.0, 1.0)
    category_match = 1.0 if worker["category"] == predicted_category else 0.0
    return rating_score * 0.4 + exp_score * 0.3 + category_match * 0.3


def add_notification(conn, user_id, title, message, notif_type="info", link=""):
    conn.execute(
        "INSERT INTO notifications (user_id, title, message, type, link) VALUES (?,?,?,?,?)",
        (user_id, title, message, notif_type, link),
    )


def sanitize_input(text):
    """Basic input sanitization."""
    if text is None:
        return ""
    return str(escape(text.strip()))


# ---------------------------------------------------------------------------
# Context Processor — inject user data into all templates
# ---------------------------------------------------------------------------
@app.context_processor
def inject_user():
    user = None
    unread_count = 0
    if session.get("user_id"):
        conn = get_db()
        try:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
            unread_count = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                (session["user_id"],)
            ).fetchone()[0]
        finally:
            close_db(conn)
    return {"current_user": user, "unread_notifications": unread_count}


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def page_not_found(e):
    return render_template("404.html"), 404


@app.errorhandler(500)
def internal_error(e):
    return render_template("500.html"), 500


# ===========================================================================
# PUBLIC ROUTES
# ===========================================================================

@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------------------
# Auth Routes
# ---------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("auth/register.html")

    name = sanitize_input(request.form.get("name", ""))
    email = request.form.get("email", "").strip().lower()
    phone = sanitize_input(request.form.get("phone", ""))
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")
    role = request.form.get("role", "customer")
    category = request.form.get("category", "")
    experience = request.form.get("experience", "1")
    location = sanitize_input(request.form.get("location", ""))

    # Validation
    if not all([name, email, phone, password]):
        flash("All fields are required.", "error")
        return render_template("auth/register.html")

    if len(password) < 6:
        flash("Password must be at least 6 characters.", "error")
        return render_template("auth/register.html")

    if password != confirm_password:
        flash("Passwords do not match.", "error")
        return render_template("auth/register.html")

    if role not in ("customer", "worker"):
        flash("Invalid role.", "error")
        return render_template("auth/register.html")

    conn = get_db()
    try:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            flash("An account with this email already exists.", "error")
            return render_template("auth/register.html")

        cursor = conn.execute(
            "INSERT INTO users (name, email, phone, password_hash, role, avatar_initial) VALUES (?,?,?,?,?,?)",
            (name, email, phone, generate_password_hash(password), role, name[0].upper()),
        )
        user_id = cursor.lastrowid

        if role == "worker":
            if not category or not location:
                flash("Workers must select a category and provide location.", "error")
                conn.rollback()
                return render_template("auth/register.html")
            conn.execute(
                """INSERT INTO workers (user_id, name, category, experience_years, rating, location, phone, bio)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (user_id, name, category, int(experience), 4.0, location, phone, ""),
            )

        add_notification(conn, user_id, "Welcome!", f"Welcome to SmartHomeAI, {name}! Your account is ready.", "success")
        conn.commit()
    except Exception as e:
        conn.rollback()
        flash(f"Registration failed: {str(e)}", "error")
        return render_template("auth/register.html")
    finally:
        close_db(conn)

    flash("Registration successful! Please log in.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("auth/login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        flash("Email and password are required.", "error")
        return render_template("auth/login.html")

    conn = get_db()
    try:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        close_db(conn)

    if not user or not check_password_hash(user["password_hash"], password):
        flash("Invalid email or password.", "error")
        return render_template("auth/login.html")

    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    session["user_role"] = user["role"]
    session["user_email"] = user["email"]

    if user["role"] == "admin":
        return redirect(url_for("admin_dashboard"))
    elif user["role"] == "worker":
        return redirect(url_for("worker_dashboard"))
    else:
        return redirect(url_for("customer_dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# ===========================================================================
# DIAGNOSIS ROUTE (works for both guests and logged-in users)
# ===========================================================================

@app.route("/diagnose", methods=["GET", "POST"])
def diagnose():
    if request.method == "GET":
        return render_template("diagnose.html")

    issue_text = request.form.get("issue_description", "").strip()
    if not issue_text or len(issue_text) < 10:
        flash("Please describe your issue in at least 10 characters.", "error")
        return render_template("diagnose.html", error=True)

    try:
        result = ai.predict(issue_text)
    except Exception as e:
        flash(f"Prediction error: {str(e)}", "error")
        return render_template("diagnose.html", error=True)

    # Log prediction to DB
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO predictions (user_id, issue_text, category, severity, estimated_cost, confidence)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (session.get("user_id"), issue_text, result["category"], result["severity"],
             result["estimated_cost"], result["confidence"])
        )
        conn.commit()
    finally:
        close_db(conn)

    # Store result in session to pass to worker listing
    session["last_prediction"] = {
        "issue_text": issue_text,
        "category": result["category"],
        "severity": result["severity"],
        "estimated_cost": result["estimated_cost"],
        "confidence": result["confidence"],
    }

    return render_template("diagnose.html", result=result, issue_text=issue_text)


# ===========================================================================
# WORKERS ROUTE
# ===========================================================================

@app.route("/workers")
def workers():
    prediction = session.get("last_prediction")
    category = request.args.get("category") or (prediction.get("category") if prediction else None)

    if not category:
        return redirect(url_for("diagnose"))

    search = request.args.get("search", "").strip()
    sort_by = request.args.get("sort", "score")
    min_rating = float(request.args.get("min_rating", "0"))

    conn = get_db()
    try:
        all_workers = conn.execute(
            "SELECT * FROM workers WHERE available = 1"
        ).fetchall()
    finally:
        close_db(conn)

    # Score and sort workers
    scored = []
    for i, w in enumerate(all_workers):
        if search and search.lower() not in w["name"].lower() and search.lower() not in w["category"].lower():
            continue
        if w["rating"] < min_rating:
            continue
        score = score_worker(w, category)
        distance = MOCK_DISTANCES[i % len(MOCK_DISTANCES)]
        scored.append({"worker": dict(w), "score": score, "distance": distance})

    if sort_by == "rating":
        scored.sort(key=lambda x: -x["worker"]["rating"])
    elif sort_by == "experience":
        scored.sort(key=lambda x: -x["worker"]["experience_years"])
    elif sort_by == "distance":
        scored.sort(key=lambda x: x["distance"])
    else:
        scored.sort(key=lambda x: -x["score"])
        matching = [s for s in scored if s["worker"]["category"] == category]
        others = [s for s in scored if s["worker"]["category"] != category]
        scored = matching + others

    return render_template(
        "workers.html",
        workers=scored,
        category=category,
        prediction=prediction,
        search=search,
        sort_by=sort_by,
        min_rating=min_rating,
    )


# ===========================================================================
# BOOKING ROUTES
# ===========================================================================

@app.route("/book", methods=["POST"])
def book():
    worker_id = request.form.get("worker_id")
    worker_name = request.form.get("worker_name")
    prediction = session.get("last_prediction")
    scheduled_date = request.form.get("scheduled_date", "")
    scheduled_time = request.form.get("scheduled_time", "")
    customer_address = sanitize_input(request.form.get("customer_address", ""))
    notes = sanitize_input(request.form.get("notes", ""))

    if not prediction or not worker_id:
        flash("Session expired. Please diagnose your issue again.", "error")
        return redirect(url_for("diagnose"))

    conn = get_db()
    try:
        # Duplicate booking prevention
        existing = conn.execute(
            """SELECT id FROM bookings WHERE customer_id = ? AND worker_id = ? AND status = 'Requested'
               AND issue_description = ?""",
            (session.get("user_id"), int(worker_id), prediction["issue_text"])
        ).fetchone()

        if existing:
            flash("You already have a pending booking for this issue with this worker.", "error")
            return redirect(url_for("booking_confirmation", booking_id=existing["id"]))

        cursor = conn.execute(
            """INSERT INTO bookings
               (customer_id, issue_description, predicted_category, severity, estimated_cost,
                worker_id, worker_name, status, scheduled_date, scheduled_time, customer_address, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'Requested', ?, ?, ?, ?)""",
            (
                session.get("user_id"),
                prediction["issue_text"],
                prediction["category"],
                prediction["severity"],
                prediction["estimated_cost"],
                int(worker_id),
                worker_name,
                scheduled_date,
                scheduled_time,
                customer_address,
                notes,
            )
        )
        booking_id = cursor.lastrowid

        # Notify worker
        worker = conn.execute("SELECT user_id FROM workers WHERE id = ?", (int(worker_id),)).fetchone()
        if worker and worker["user_id"]:
            add_notification(
                conn, worker["user_id"],
                "New Booking Request!",
                f"You have a new {prediction['category']} service request. Severity: {prediction['severity']}.",
                "info",
                f"/worker/bookings"
            )

        conn.commit()
    finally:
        close_db(conn)

    return redirect(url_for("booking_confirmation", booking_id=booking_id))


@app.route("/booking-confirmation/<int:booking_id>")
def booking_confirmation(booking_id):
    conn = get_db()
    try:
        booking = conn.execute(
            "SELECT * FROM bookings WHERE id = ?", (booking_id,)
        ).fetchone()
    finally:
        close_db(conn)

    if not booking:
        flash("Booking not found.", "error")
        return redirect(url_for("index"))

    return render_template("booking_confirmation.html", booking=dict(booking))


@app.route("/booking/<int:booking_id>/track")
def booking_tracking(booking_id):
    conn = get_db()
    try:
        booking = conn.execute(
            "SELECT * FROM bookings WHERE id = ?", (booking_id,)
        ).fetchone()
        worker = None
        if booking:
            worker = conn.execute(
                "SELECT * FROM workers WHERE id = ?", (booking["worker_id"],)
            ).fetchone()
    finally:
        close_db(conn)

    if not booking:
        flash("Booking not found.", "error")
        return redirect(url_for("index"))

    return render_template("booking_tracking.html", booking=dict(booking), worker=dict(worker) if worker else None)


@app.route("/payment/<int:booking_id>", methods=["GET", "POST"])
def payment(booking_id):
    conn = get_db()
    try:
        booking = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    finally:
        close_db(conn)

    if not booking:
        flash("Booking not found.", "error")
        return redirect(url_for("index"))

    if request.method == "POST":
        conn = get_db()
        try:
            conn.execute("UPDATE bookings SET payment_status = 'Paid' WHERE id = ?", (booking_id,))

            # Update worker earnings
            conn.execute(
                "UPDATE workers SET total_earnings = total_earnings + ? WHERE id = ?",
                (booking["estimated_cost"] * 83, booking["worker_id"])
            )
            conn.commit()
        finally:
            close_db(conn)

        flash("Payment successful!", "success")
        return redirect(url_for("booking_confirmation", booking_id=booking_id))

    return render_template("payment.html", booking=dict(booking))


# ===========================================================================
# REVIEW ROUTES
# ===========================================================================

@app.route("/review/<int:booking_id>", methods=["GET", "POST"])
@login_required
def review_booking(booking_id):
    conn = get_db()
    try:
        booking = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        if not booking:
            flash("Booking not found.", "error")
            return redirect(url_for("index"))

        existing_review = conn.execute(
            "SELECT * FROM reviews WHERE booking_id = ?", (booking_id,)
        ).fetchone()

        if request.method == "POST":
            if existing_review:
                flash("You have already reviewed this booking.", "error")
                return redirect(url_for("booking_confirmation", booking_id=booking_id))

            rating = int(request.form.get("rating", 5))
            comment = sanitize_input(request.form.get("comment", ""))

            if rating < 1 or rating > 5:
                flash("Rating must be between 1 and 5.", "error")
                return render_template("customer/review.html", booking=dict(booking))

            conn.execute(
                "INSERT INTO reviews (booking_id, customer_id, worker_id, rating, comment) VALUES (?,?,?,?,?)",
                (booking_id, session["user_id"], booking["worker_id"], rating, comment),
            )

            # Update worker average rating
            avg = conn.execute(
                "SELECT AVG(rating) as avg_rating, COUNT(*) as cnt FROM reviews WHERE worker_id = ?",
                (booking["worker_id"],)
            ).fetchone()
            conn.execute(
                "UPDATE workers SET rating = ?, total_reviews = ? WHERE id = ?",
                (round(avg["avg_rating"], 1), avg["cnt"], booking["worker_id"])
            )

            # Notify worker
            worker = conn.execute("SELECT user_id FROM workers WHERE id = ?", (booking["worker_id"],)).fetchone()
            if worker and worker["user_id"]:
                add_notification(conn, worker["user_id"], "New Review!", f"You received a {rating}-star review.", "success")

            conn.commit()
            flash("Review submitted successfully!", "success")
            return redirect(url_for("booking_confirmation", booking_id=booking_id))

    finally:
        close_db(conn)

    return render_template("customer/review.html", booking=dict(booking), existing_review=dict(existing_review) if existing_review else None)


# ===========================================================================
# CUSTOMER ROUTES
# ===========================================================================

@app.route("/customer/dashboard")
@customer_required
def customer_dashboard():
    conn = get_db()
    try:
        bookings = conn.execute(
            "SELECT * FROM bookings WHERE customer_id = ? ORDER BY created_at DESC LIMIT 5",
            (session["user_id"],)
        ).fetchall()
        total_bookings = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE customer_id = ?", (session["user_id"],)
        ).fetchone()[0]
        completed = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE customer_id = ? AND status = 'Completed'",
            (session["user_id"],)
        ).fetchone()[0]
        pending = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE customer_id = ? AND status IN ('Requested', 'Accepted', 'In Progress')",
            (session["user_id"],)
        ).fetchone()[0]
        total_spent = conn.execute(
            "SELECT COALESCE(SUM(estimated_cost * 83), 0) FROM bookings WHERE customer_id = ? AND payment_status = 'Paid'",
            (session["user_id"],)
        ).fetchone()[0]
        predictions_count = conn.execute(
            "SELECT COUNT(*) FROM predictions WHERE user_id = ?", (session["user_id"],)
        ).fetchone()[0]
    finally:
        close_db(conn)

    return render_template("customer/dashboard.html",
        bookings=[dict(b) for b in bookings],
        total_bookings=total_bookings,
        completed=completed,
        pending=pending,
        total_spent=total_spent,
        predictions_count=predictions_count,
    )


@app.route("/customer/bookings")
@customer_required
def customer_bookings():
    status_filter = request.args.get("status", "all")
    conn = get_db()
    try:
        if status_filter != "all":
            bookings = conn.execute(
                "SELECT * FROM bookings WHERE customer_id = ? AND status = ? ORDER BY created_at DESC",
                (session["user_id"], status_filter)
            ).fetchall()
        else:
            bookings = conn.execute(
                "SELECT * FROM bookings WHERE customer_id = ? ORDER BY created_at DESC",
                (session["user_id"],)
            ).fetchall()
    finally:
        close_db(conn)

    return render_template("customer/booking_history.html",
        bookings=[dict(b) for b in bookings],
        status_filter=status_filter,
    )


@app.route("/customer/favorites")
@customer_required
def customer_favorites():
    conn = get_db()
    try:
        favorites = conn.execute(
            """SELECT w.*, f.id as fav_id FROM favorites f
               JOIN workers w ON f.worker_id = w.id
               WHERE f.customer_id = ?
               ORDER BY f.created_at DESC""",
            (session["user_id"],)
        ).fetchall()
    finally:
        close_db(conn)

    return render_template("customer/favorites.html", favorites=[dict(f) for f in favorites])


@app.route("/customer/toggle-favorite/<int:worker_id>", methods=["POST"])
@customer_required
def toggle_favorite(worker_id):
    conn = get_db()
    try:
        existing = conn.execute(
            "SELECT id FROM favorites WHERE customer_id = ? AND worker_id = ?",
            (session["user_id"], worker_id)
        ).fetchone()

        if existing:
            conn.execute("DELETE FROM favorites WHERE id = ?", (existing["id"],))
            conn.commit()
            return jsonify({"favorited": False})
        else:
            conn.execute(
                "INSERT INTO favorites (customer_id, worker_id) VALUES (?,?)",
                (session["user_id"], worker_id)
            )
            conn.commit()
            return jsonify({"favorited": True})
    finally:
        close_db(conn)


# ===========================================================================
# WORKER ROUTES
# ===========================================================================

@app.route("/worker/dashboard")
@worker_required
def worker_dashboard():
    conn = get_db()
    try:
        worker = conn.execute("SELECT * FROM workers WHERE user_id = ?", (session["user_id"],)).fetchone()
        if not worker:
            flash("Worker profile not found.", "error")
            return redirect(url_for("index"))

        bookings = conn.execute(
            "SELECT * FROM bookings WHERE worker_id = ? ORDER BY created_at DESC LIMIT 5",
            (worker["id"],)
        ).fetchall()
        total_bookings = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE worker_id = ?", (worker["id"],)
        ).fetchone()[0]
        completed = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE worker_id = ? AND status = 'Completed'",
            (worker["id"],)
        ).fetchone()[0]
        pending = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE worker_id = ? AND status = 'Requested'",
            (worker["id"],)
        ).fetchone()[0]
        in_progress = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE worker_id = ? AND status = 'In Progress'",
            (worker["id"],)
        ).fetchone()[0]
        reviews = conn.execute(
            """SELECT r.*, u.name as customer_name FROM reviews r
               JOIN users u ON r.customer_id = u.id
               WHERE r.worker_id = ? ORDER BY r.created_at DESC LIMIT 5""",
            (worker["id"],)
        ).fetchall()
    finally:
        close_db(conn)

    return render_template("worker/dashboard.html",
        worker=dict(worker),
        bookings=[dict(b) for b in bookings],
        total_bookings=total_bookings,
        completed=completed,
        pending=pending,
        in_progress=in_progress,
        reviews=[dict(r) for r in reviews],
    )


@app.route("/worker/bookings")
@worker_required
def worker_bookings():
    status_filter = request.args.get("status", "all")
    conn = get_db()
    try:
        worker = conn.execute("SELECT * FROM workers WHERE user_id = ?", (session["user_id"],)).fetchone()
        if not worker:
            flash("Worker profile not found.", "error")
            return redirect(url_for("index"))

        if status_filter != "all":
            bookings = conn.execute(
                "SELECT * FROM bookings WHERE worker_id = ? AND status = ? ORDER BY created_at DESC",
                (worker["id"], status_filter)
            ).fetchall()
        else:
            bookings = conn.execute(
                "SELECT * FROM bookings WHERE worker_id = ? ORDER BY created_at DESC",
                (worker["id"],)
            ).fetchall()
    finally:
        close_db(conn)

    return render_template("worker/bookings.html",
        worker=dict(worker),
        bookings=[dict(b) for b in bookings],
        status_filter=status_filter,
    )


@app.route("/worker/update-booking", methods=["POST"])
@worker_required
def worker_update_booking():
    booking_id = request.form.get("booking_id")
    action = request.form.get("action")

    status_map = {
        "accept": "Accepted",
        "reject": "Cancelled",
        "start": "In Progress",
        "complete": "Completed",
    }

    new_status = status_map.get(action)
    if not new_status:
        return jsonify({"success": False, "error": "Invalid action"}), 400

    conn = get_db()
    try:
        worker = conn.execute("SELECT * FROM workers WHERE user_id = ?", (session["user_id"],)).fetchone()
        booking = conn.execute("SELECT * FROM bookings WHERE id = ? AND worker_id = ?", (booking_id, worker["id"])).fetchone()

        if not booking:
            return jsonify({"success": False, "error": "Booking not found"}), 404

        update_fields = "status = ?, updated_at = CURRENT_TIMESTAMP"
        params = [new_status]

        if new_status == "Completed":
            update_fields += ", completed_at = CURRENT_TIMESTAMP"
            conn.execute(
                "UPDATE workers SET jobs_completed = jobs_completed + 1 WHERE id = ?",
                (worker["id"],)
            )

        params.extend([booking_id])
        conn.execute(f"UPDATE bookings SET {update_fields} WHERE id = ?", params)

        # Notify customer
        if booking["customer_id"]:
            messages = {
                "Accepted": "Your booking has been accepted by the worker!",
                "Cancelled": "Your booking was declined. Please try another worker.",
                "In Progress": "The worker has started working on your service request!",
                "Completed": "Your service has been completed! Please leave a review.",
            }
            add_notification(
                conn, booking["customer_id"],
                f"Booking #{booking_id} Update",
                messages.get(new_status, "Your booking status has been updated."),
                "success" if new_status in ("Accepted", "Completed") else "info",
                f"/booking/{booking_id}/track"
            )

        conn.commit()
    finally:
        close_db(conn)

    return jsonify({"success": True, "status": new_status})


@app.route("/worker/toggle-availability", methods=["POST"])
@worker_required
def worker_toggle_availability():
    conn = get_db()
    try:
        worker = conn.execute("SELECT * FROM workers WHERE user_id = ?", (session["user_id"],)).fetchone()
        new_status = 0 if worker["available"] else 1
        conn.execute("UPDATE workers SET available = ? WHERE id = ?", (new_status, worker["id"]))
        conn.commit()
    finally:
        close_db(conn)
    return jsonify({"available": bool(new_status)})


@app.route("/worker/profile/<int:worker_id>")
def worker_profile(worker_id):
    conn = get_db()
    try:
        worker = conn.execute("SELECT * FROM workers WHERE id = ?", (worker_id,)).fetchone()
        if not worker:
            abort(404)
        reviews = conn.execute(
            """SELECT r.*, u.name as customer_name FROM reviews r
               JOIN users u ON r.customer_id = u.id
               WHERE r.worker_id = ? ORDER BY r.created_at DESC LIMIT 10""",
            (worker_id,)
        ).fetchall()
        is_favorite = False
        if session.get("user_id"):
            fav = conn.execute(
                "SELECT id FROM favorites WHERE customer_id = ? AND worker_id = ?",
                (session["user_id"], worker_id)
            ).fetchone()
            is_favorite = fav is not None
    finally:
        close_db(conn)

    return render_template("worker/profile.html",
        worker=dict(worker),
        reviews=[dict(r) for r in reviews],
        is_favorite=is_favorite,
    )


# ===========================================================================
# NOTIFICATION ROUTES
# ===========================================================================

@app.route("/notifications")
@login_required
def notifications():
    conn = get_db()
    try:
        notifs = conn.execute(
            "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
            (session["user_id"],)
        ).fetchall()
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (session["user_id"],))
        conn.commit()
    finally:
        close_db(conn)
    return render_template("notifications.html", notifications=[dict(n) for n in notifs])


@app.route("/api/notifications/count")
@login_required
def notification_count():
    conn = get_db()
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
            (session["user_id"],)
        ).fetchone()[0]
    finally:
        close_db(conn)
    return jsonify({"count": count})


# ===========================================================================
# ADMIN ROUTES
# ===========================================================================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db()
        try:
            user = conn.execute("SELECT * FROM users WHERE email = ? AND role = 'admin'", (email,)).fetchone()
        finally:
            close_db(conn)

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["user_role"] = "admin"
            session["user_email"] = user["email"]
            return redirect(url_for("admin_dashboard"))

        flash("Invalid credentials.", "error")
    return render_template("admin/login.html")


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_dashboard():
    conn = get_db()
    try:
        total_predictions = conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
        total_bookings = conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]
        total_customers = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'customer'").fetchone()[0]
        total_workers = conn.execute("SELECT COUNT(*) FROM workers").fetchone()[0]

        cat_rows = conn.execute(
            "SELECT category, COUNT(*) as cnt FROM predictions GROUP BY category"
        ).fetchall()
        cat_dist = {r["category"]: r["cnt"] for r in cat_rows}

        sev_rows = conn.execute(
            "SELECT severity, COUNT(*) as cnt FROM predictions GROUP BY severity"
        ).fetchall()
        sev_dist = {r["severity"]: r["cnt"] for r in sev_rows}

        recent_bookings = conn.execute(
            "SELECT * FROM bookings ORDER BY created_at DESC LIMIT 5"
        ).fetchall()

        status_rows = conn.execute(
            "SELECT status, COUNT(*) as cnt FROM bookings GROUP BY status"
        ).fetchall()
        status_dist = {r["status"]: r["cnt"] for r in status_rows}

        total_revenue = conn.execute(
            "SELECT COALESCE(SUM(estimated_cost * 83), 0) FROM bookings WHERE payment_status = 'Paid'"
        ).fetchone()[0]

        avg_rating = conn.execute("SELECT COALESCE(AVG(rating), 0) FROM reviews").fetchone()[0]

    finally:
        close_db(conn)

    return render_template(
        "admin/dashboard.html",
        total_predictions=total_predictions,
        total_bookings=total_bookings,
        total_customers=total_customers,
        total_workers=total_workers,
        cat_dist=cat_dist,
        sev_dist=sev_dist,
        recent_bookings=[dict(b) for b in recent_bookings],
        status_dist=status_dist,
        total_revenue=total_revenue,
        avg_rating=round(avg_rating, 1),
    )


@app.route("/admin/bookings")
@admin_required
def admin_bookings():
    conn = get_db()
    try:
        bookings = conn.execute(
            "SELECT * FROM bookings ORDER BY created_at DESC"
        ).fetchall()
    finally:
        close_db(conn)

    return render_template("admin/bookings.html", bookings=[dict(b) for b in bookings])


@app.route("/admin/update-status", methods=["POST"])
@admin_required
def admin_update_status():
    booking_id = request.form.get("booking_id")
    new_status = request.form.get("status")
    valid_statuses = ["Requested", "Accepted", "In Progress", "Completed", "Cancelled"]

    if new_status not in valid_statuses:
        return jsonify({"success": False, "error": "Invalid status"}), 400

    conn = get_db()
    try:
        conn.execute(
            "UPDATE bookings SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (new_status, booking_id)
        )
        conn.commit()
    finally:
        close_db(conn)

    return jsonify({"success": True, "status": new_status})


@app.route("/admin/workers")
@admin_required
def admin_workers():
    conn = get_db()
    try:
        workers_list = conn.execute("SELECT * FROM workers ORDER BY name").fetchall()
    finally:
        close_db(conn)
    return render_template("admin/workers.html", workers=[dict(w) for w in workers_list])


@app.route("/admin/customers")
@admin_required
def admin_customers():
    conn = get_db()
    try:
        customers = conn.execute("SELECT * FROM users WHERE role = 'customer' ORDER BY created_at DESC").fetchall()
    finally:
        close_db(conn)
    return render_template("admin/customers.html", customers=[dict(c) for c in customers])


@app.route("/admin/reviews")
@admin_required
def admin_reviews():
    conn = get_db()
    try:
        reviews = conn.execute(
            """SELECT r.*, u.name as customer_name, w.name as worker_name
               FROM reviews r
               JOIN users u ON r.customer_id = u.id
               JOIN workers w ON r.worker_id = w.id
               ORDER BY r.created_at DESC"""
        ).fetchall()
    finally:
        close_db(conn)
    return render_template("admin/reviews.html", reviews=[dict(r) for r in reviews])


@app.route("/admin/analytics")
@admin_required
def admin_analytics():
    conn = get_db()
    try:
        # Category booking counts
        cat_bookings = conn.execute(
            "SELECT predicted_category, COUNT(*) as cnt FROM bookings GROUP BY predicted_category"
        ).fetchall()
        # Severity booking counts
        sev_bookings = conn.execute(
            "SELECT severity, COUNT(*) as cnt FROM bookings GROUP BY severity"
        ).fetchall()
        # Monthly booking trends (last 6 months)
        monthly = conn.execute(
            """SELECT strftime('%Y-%m', created_at) as month, COUNT(*) as cnt
               FROM bookings GROUP BY month ORDER BY month DESC LIMIT 6"""
        ).fetchall()
        # Top workers
        top_workers = conn.execute(
            """SELECT w.name, w.rating, w.jobs_completed, w.total_reviews, w.category
               FROM workers w ORDER BY w.rating DESC, w.jobs_completed DESC LIMIT 5"""
        ).fetchall()
        # Customer satisfaction
        avg_rating = conn.execute("SELECT COALESCE(AVG(rating), 0) FROM reviews").fetchone()[0]
        rating_dist = conn.execute(
            "SELECT rating, COUNT(*) as cnt FROM reviews GROUP BY rating ORDER BY rating"
        ).fetchall()
    finally:
        close_db(conn)

    return render_template("admin/analytics.html",
        cat_bookings=[dict(r) for r in cat_bookings],
        sev_bookings=[dict(r) for r in sev_bookings],
        monthly=[dict(r) for r in monthly],
        top_workers=[dict(w) for w in top_workers],
        avg_rating=round(avg_rating, 1),
        rating_dist=[dict(r) for r in rating_dist],
    )


# ===========================================================================
# STATIC PAGES
# ===========================================================================

@app.route("/about")
def about():
    return render_template("pages/about.html")

@app.route("/contact")
def contact():
    return render_template("pages/contact.html")

@app.route("/faq")
def faq():
    return render_template("pages/faq.html")

@app.route("/privacy")
def privacy():
    return render_template("pages/privacy.html")

@app.route("/terms")
def terms():
    return render_template("pages/terms.html")

@app.route("/help")
def help_page():
    return render_template("pages/help.html")


# ===========================================================================
# API Endpoints
# ===========================================================================

@app.route("/api/predict", methods=["POST"])
def api_predict():
    data = request.get_json()
    text = data.get("text", "").strip() if data else ""
    if not text:
        return jsonify({"error": "No text provided"}), 400
    try:
        result = ai.predict(text)
        return jsonify(result)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/search-workers")
def api_search_workers():
    query = request.args.get("q", "").strip()
    category = request.args.get("category", "")

    conn = get_db()
    try:
        if category:
            workers_list = conn.execute(
                "SELECT * FROM workers WHERE available = 1 AND category = ? AND name LIKE ?",
                (category, f"%{query}%")
            ).fetchall()
        else:
            workers_list = conn.execute(
                "SELECT * FROM workers WHERE available = 1 AND (name LIKE ? OR category LIKE ?)",
                (f"%{query}%", f"%{query}%")
            ).fetchall()
    finally:
        close_db(conn)

    return jsonify([dict(w) for w in workers_list])


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # Ensure DB exists
    if not os.path.exists(DB_PATH):
        print("[INFO] Database not found. Initializing...")
        import init_db
        init_db.init_db()

    app.run(debug=True, port=5000)