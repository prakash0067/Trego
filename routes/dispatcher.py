from flask import Blueprint, jsonify, render_template, request, redirect, url_for, flash, session
from config import get_db_connection
from werkzeug.security import generate_password_hash
import os
import uuid
from datetime import datetime, timedelta
from werkzeug.utils import secure_filename

dispatcher_bp = Blueprint("dispatcher", __name__, url_prefix="/dispatcher")

UPLOAD_FOLDER = "static/profile_pics"  # folder to store profile pictures
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@dispatcher_bp.route("/profile", methods=["GET", "POST"])
def dispatcher_profile():
    user_id = session.get("user_id")
    if not user_id:
        flash("Please login first!", "danger")
        return redirect(url_for("home"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    if request.method == "POST":
        # Get form data
        full_name = request.form.get("name")
        password = request.form.get("password")
        state = request.form.get("state")
        city = request.form.get("city")
        pincode = request.form.get("pincode")
        phone = request.form.get("phone")
        file = request.files.get("profile_pic")
        address = request.form.get("address") 
        
        dp_lat = request.form.get("currentLatitude")
        dp_long = request.form.get("currentLongitude")
    

        # Fetch current active_status
        cursor.execute("SELECT active_status FROM users WHERE id=%s", (user_id,))
        user_status = cursor.fetchone()
        active_status = user_status['active_status'] if user_status else None

        # Update profile picture
        if file and allowed_file(file.filename):
            filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
            filepath = os.path.join(os.getcwd(), UPLOAD_FOLDER, filename)
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            file.save(filepath)
            cursor.execute("UPDATE users SET profile_pic=%s WHERE id=%s", (filename, user_id))
            session['profile_pic'] = filename

        # Build update query dynamically
        update_fields = []
        update_values = []

        if full_name:
            update_fields.append("name=%s")
            update_values.append(full_name)

        if password:
            hashed_pw = generate_password_hash(password)
            update_fields.append("password=%s")
            update_values.append(hashed_pw)

        if state:
            update_fields.append("state=%s")
            update_values.append(state)
        if city:
            update_fields.append("city=%s")
            update_values.append(city)
        if pincode:
            update_fields.append("pincode=%s")
            update_values.append(pincode)
        if phone:
            update_fields.append("phone=%s")
            update_values.append(phone)
        if address:
            update_fields.append("address=%s")
            update_values.append(address)
        if dp_lat:
            update_fields.append("dispatcher_lat=%s")
            update_values.append(dp_lat)
        if dp_long:
            update_fields.append("dispatcher_long=%s")
            update_values.append(dp_long)

        # Only update active_status if currently 2
        if active_status == 2:
            update_fields.append("active_status=%s")
            update_values.append(1)  # dispatcher becomes active after completing profile

        # Execute update if there are fields to update
        if update_fields:
            update_values.append(user_id)
            query = f"UPDATE users SET {', '.join(update_fields)} WHERE id=%s"
            cursor.execute(query, tuple(update_values))

        db.commit()
        flash("Profile updated successfully!", "success")
        return redirect(url_for("dispatcher.dispatcher_profile"))

    # GET method – fetch current user info
    cursor.execute("""
    SELECT name, email, profile_pic, state, city, pincode, phone, address, active_status, dispatcher_lat, dispatcher_long  
    FROM users 
    WHERE id=%s""", (user_id,))
    user = cursor.fetchone()

    cursor.close()
    db.close()

    return render_template("dispatcher/profile.html", user=user, active_page="profile")


# Dispatcher agent list page
@dispatcher_bp.route("/delivery_agent")
def delivery_agent():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT id, name, email, phone_number, profile_pic, active_status FROM delivery_agent ORDER BY id DESC")
    dispatcher_list = cursor.fetchall()
    cursor.close()
    db.close()
    return render_template("dispatcher/delivery_agent.html", dispatchers = dispatcher_list, active_page="delivery_agent")

# Open dispatcher agent add page
# Add dispatcher
@dispatcher_bp.route("/dispatchers_agent/add", methods=["GET", "POST"])
def add_dispatcher_agent():
    if request.method == "POST":
        name = request.form.get("name").strip()
        email = request.form.get("email").lower().strip()
        phone = request.form.get("phone").strip()
        password = "12345678"
        state = request.form.get("state").strip()
        city = request.form.get("city").strip()
        pincode = request.form.get("pincode").strip()

        if not name or not email or not phone or not password or not state or not city or not pincode:
            flash("All fields are required.", "dispatcher_error")
            return redirect(url_for("dispatcher.add_dispatcher_agent"))

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # Check if email already exists
        cursor.execute("SELECT id FROM delivery_agent WHERE email = %s", (email,))
        existing_user = cursor.fetchone()

        if existing_user:
            flash("Email already exists. Please use another email.", "dispatcher_error")
            cursor.close()
            db.close()
            return redirect(url_for("dispatcher.add_dispatcher_agent"))

        # Hash password using bcrypt (same as register page)
        from app import bcrypt  # make sure bcrypt is initialized in app.py
        hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
        assigned_dispatcher_id = session.get("user_id")
        
        cursor.execute(
            "INSERT INTO delivery_agent (name, email, phone_number, password, state, city, pincode, assigned_dispatcher_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (name, email, phone, hashed_pw, state, city, pincode, assigned_dispatcher_id)
        )
        db.commit()
        cursor.close()
        db.close()

        flash("Dispatcher agent: " + name + ", added successfully!", "dispatcher_success")
        return redirect(url_for("dispatcher.delivery_agent"))
    
    return render_template("dispatcher/add_dispatcher_agent.html", active_page="dispatchers_agent")


# Code for dashboard Line Chart
@dispatcher_bp.route("/order_stats")
def order_stats():
    dispatcher_id = session.get("user_id")
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT DATE(o.created_at) as day, COUNT(*) as total
        FROM dispatcher_assignments da
        JOIN orders o ON da.order_id = o.id
        WHERE da.dispatcher_id = %s
        AND o.created_at >= CURDATE() - INTERVAL 4 DAY
        GROUP BY DATE(o.created_at)
        ORDER BY day ASC
    """, (dispatcher_id,))

    rows = cur.fetchall()
    cur.close()
    conn.close()

    today = datetime.now().date()
    last_5_days = [(today - timedelta(days=i)) for i in range(4, -1, -1)]

    # map counts
    day_map = {row[0]: row[1] for row in rows}

    labels, data = [], []
    for d in last_5_days:
        labels.append(d.strftime("%d %b")) 
        data.append(day_map.get(d, 0))

    return jsonify({"labels": labels, "data": data})


# online agents list
@dispatcher_bp.route("/online_agents")
def online_agents():
    if "user_id" not in session:
        return jsonify([])

    dispatcher_id = session["user_id"]

    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT id, name, profile_pic, email
        FROM delivery_agent
        WHERE assigned_dispatcher_id = %s
          AND last_seen >= NOW() - INTERVAL 5 MINUTE
    """, (dispatcher_id,))
    agents = cur.fetchall()
    count = len(agents) if agents else 0
    
    cur.close()
    conn.close()

    return jsonify({"count": count, "agents": agents})


# updating active status
@dispatcher_bp.route("/update_status", methods=["POST"])
def update_status():
    data = request.get_json()
    dispatcher_id = data.get("dispatcher_id")
    new_status = data.get("status")

    conn = get_db_connection()
    cursor = conn.cursor()

    # First check the current status
    cursor.execute("SELECT active_status FROM delivery_agent WHERE id = %s", (dispatcher_id,))
    current_status = cursor.fetchone()

    if not current_status:
        cursor.close()
        conn.close()
        return jsonify({"success": False, "message": "Dispatcher not found"}), 404

    if current_status[0] == 2:  # if status is 2 → do not update
        cursor.close()
        conn.close()
        return jsonify({"success": False, "message": "Status locked, cannot update"}), 400

    # Otherwise update
    cursor.execute(
        "UPDATE delivery_agent SET active_status = %s WHERE id = %s",
        (new_status, dispatcher_id)
    )
    conn.commit()
    cursor.close()
    conn.close()

    return jsonify({"success": True, "new_status": new_status})


# Delete dispatcher agent
@dispatcher_bp.route("/dispatchers_agent/delete/<int:dispatcher_id>", methods=["POST"])
def delete_dispatcher_agent(dispatcher_id):
    db = get_db_connection()
    cursor = db.cursor()
    cursor.execute("DELETE FROM delivery_agent WHERE id=%s", (dispatcher_id,))
    db.commit()
    cursor.close()
    db.close()
    flash("Dispatcher agent deleted successfully!", "success")
    return redirect(url_for("dispatcher.delivery_agent"))
