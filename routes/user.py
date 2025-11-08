from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash
from config import get_db_connection
import os
from werkzeug.utils import secure_filename
import uuid

profile_bp = Blueprint("profile", __name__, url_prefix="/profile")

UPLOAD_FOLDER = "static/profile_pics"  # folder to store profile pictures
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@profile_bp.route("/", methods=["GET", "POST"])
def profile():
    user_id = session.get("user_id")
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    if request.method == "POST":
        full_name = request.form.get("name")
        password = request.form.get("password")
        file = request.files.get("profile_pic")

        # Update profile picture
        if file and allowed_file(file.filename):
            filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
            filepath = os.path.join(os.getcwd(), UPLOAD_FOLDER, filename)
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            file.save(filepath)
            cursor.execute("UPDATE users SET profile_pic=%s WHERE id=%s", (filename, user_id))
            session['profile_pic'] = filename 

        if full_name:
            cursor.execute("UPDATE users SET name=%s WHERE id=%s", (full_name, user_id))

        if password:
            hashed_pw = generate_password_hash(password)
            cursor.execute("UPDATE users SET password=%s WHERE id=%s", (hashed_pw, user_id))

        db.commit()
        flash("Profile updated successfully!", "success")
        return redirect(url_for("profile.profile"))

    # GET method – fetch current user info
    cursor.execute("SELECT name, email, profile_pic FROM users WHERE id=%s", (user_id,))
    user = cursor.fetchone()

    cursor.close()
    db.close()

    return render_template("admin/profile.html", user=user, active_page="profile")
