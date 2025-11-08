import random
from flask import Blueprint, jsonify, render_template, request, redirect, url_for, flash, session
from config import get_db_connection
from werkzeug.security import generate_password_hash
import os
import uuid
from datetime import datetime, timedelta
from werkzeug.utils import secure_filename

delivery_agent_bp = Blueprint("delivery_agent", __name__, url_prefix="/delivery_agent")

UPLOAD_FOLDER = "static/profile_pics"  # folder to store profile pictures
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@delivery_agent_bp.route("/profile", methods=["GET", "POST"])
def agent_profile():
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

        # Fetch current active_status
        cursor.execute("SELECT active_status FROM delivery_agent WHERE id=%s", (user_id,))
        user_status = cursor.fetchone()
        active_status = user_status['active_status'] if user_status else None

        # Update profile picture
        if file and allowed_file(file.filename):
            filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
            filepath = os.path.join(os.getcwd(), UPLOAD_FOLDER, filename)
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            file.save(filepath)
            cursor.execute("UPDATE delivery_agent SET profile_pic=%s WHERE id=%s", (filename, user_id))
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
            update_fields.append("phone_number=%s")
            update_values.append(phone)
        if address:
            update_fields.append("address=%s")
            update_values.append(address)

        # Only update active_status if currently 2
        if active_status == 2:
            update_fields.append("active_status=%s")
            update_values.append(1)  # agent becomes active after completing profile

        # Execute update if there are fields to update
        if update_fields:
            update_values.append(user_id)
            query = f"UPDATE delivery_agent SET {', '.join(update_fields)} WHERE id=%s"
            cursor.execute(query, tuple(update_values))

        db.commit()
        flash("Profile updated successfully!", "success")
        return redirect(url_for("delivery_agent.agent_profile"))

    # GET method – fetch current user info
    cursor.execute("""
    SELECT name, email, profile_pic, state, city, pincode, phone_number, address, active_status, vehicle_type, vehicle_number  
    FROM delivery_agent  
    WHERE id=%s""", (user_id,))
    user = cursor.fetchone()

    cursor.close()
    db.close()
    
    vehicle_options = [
        "2-Wheeler (Bike)",
        "2-Wheeler (Scooter)",
        "3-Wheeler (Auto)",
        "Mini Truck (Tata Ace)",
        "Pickup Truck",
        "Car"
    ]

     # Prepare status message based on active_status
    status_message = user["active_status"]

    return render_template(
        "courier/profile.html",
        user=user,
        active_page="profile",
        vehicle_options=vehicle_options,
        status_message=status_message
    )
    
    
    
# ===================================
# Code to fetch details of order
# Order Details page or track order
# ===================================

@delivery_agent_bp.route("/courier/<int:order_id>")
def agent_order_tracking(order_id):
    user_id = session.get("user_id")
    if not user_id:
        flash("Please login first!", "danger")
        return redirect(url_for("home"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        # --- Fetch order + assignment + pricing + agent details ---
        cursor.execute("""
            SELECT 
                o.id AS order_id,
                o.tracking_id,
                o.status AS order_status,
                o.sender_address,
                o.sender_city,
                o.sender_state,
                o.sender_pincode,
                o.receiver_address,
                o.receiver_city,
                o.receiver_state,
                o.receiver_pincode,
                o.pickup_lat,
                o.pickup_long,
                o.drop_lat,
                o.drop_long,
                o.package_details,
                o.payment_mode, 
                o.package_type,
                o.receiver_name,
                o.receiver_phone,
                o.receiver_alt_phone, 
                
                c.name AS customer_name,
                c.phone_number AS customer_phone,
                
                oa.id AS order_assign_id,
                oa.status AS assignment_status,
                oa.pickup_otp,
                oa.otp_expiry,
                
                da.vehicle_type,
                da.vehicle_number, 
                da.name AS courier_name, 
                da.phone_number AS courier_phone, 
                da.current_lat AS agent_current_lat,
                da.current_long AS agent_current_long,
                
                op.delivery_agent_commission,
                op.distance_km, 
                op.weight_kg, 
                op.payment_status  
            FROM orders o
            JOIN order_assignments oa ON oa.order_id = o.id AND oa.agent_id = %s
            JOIN delivery_agent da ON da.id = oa.agent_id
            LEFT JOIN order_pricing op ON op.order_id = o.id
            JOIN customers c ON c.id = o.customer_id
            WHERE o.id = %s
            LIMIT 1
        """, (user_id, order_id))

        order = cursor.fetchone()
        if not order:
            flash("You are not assigned to this order.", "danger")
            return redirect(url_for("home"))

        # --- Tracking history ---
        cursor.execute("""
            SELECT status, location, updated_at
            FROM tracking_history
            WHERE order_id = %s
            ORDER BY updated_at ASC
        """, (order_id,))
        tracking_history = cursor.fetchall()

        # --- Decide map coordinates ---
        if order["assignment_status"] == "picked":
            map_start_lat = order["agent_current_lat"] or order["pickup_lat"]
            map_start_lng = order["agent_current_long"] or order["pickup_long"]
            map_end_lat = order["drop_lat"]
            map_end_lng = order["drop_long"]
        else:
            map_start_lat = order["agent_current_lat"] or order["pickup_lat"]
            map_start_lng = order["agent_current_long"] or order["pickup_long"]
            map_end_lat = order["pickup_lat"]
            map_end_lng = order["pickup_long"]

    finally:
        cursor.close()
        db.close()

    return render_template(
        "courier/order_details.html",
        order=order,
        tracking_history=tracking_history,
        map_start_lat=map_start_lat,
        map_start_lng=map_start_lng,
        map_end_lat=map_end_lat,
        map_end_lng=map_end_lng,
        active_page="home"
    )


# =======================================
# check if any new order is placed or not

@delivery_agent_bp.route("/check_new_orders", methods=["GET"])
def check_new_orders():
    # Assuming delivery agent is logged in and agent_id stored in session
    agent_id = session.get("user_id")
    if not agent_id:
        return jsonify({"success": False, "message": "Agent not logged in"}), 401

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

     # Fetch assigned orders + pricing details
    query = """
        SELECT
            oa.id AS orderAssignId,
            oa.order_id,
            o.tracking_id,
            o.receiver_name,
            o.sender_address,
            o.receiver_address,
            o.status,
            op.distance_km,
            op.delivery_agent_commission AS earning
        FROM order_assignments oa
        JOIN orders o ON oa.order_id = o.id
        JOIN order_pricing op ON oa.order_id = op.order_id
        WHERE oa.agent_id = %s
        AND oa.status = 'assigned'
        ORDER BY o.created_at DESC
    """

    cursor.execute(query, (agent_id,))
    orders = cursor.fetchall()
    
    print(orders)

    cursor.close()
    db.close()

    return jsonify({"success": True, "orders": orders})


# =======================================
# change order assignment status
# =======================================

@delivery_agent_bp.route("/update_order_status", methods=["POST"])
def update_order_status():
    agent_id = session.get("user_id")
    if not agent_id:
        return jsonify({"success": False, "message": "Agent not logged in"}), 401

    data = request.get_json()
    order_assign_id = data.get("orderAssignId")
    new_status = data.get("status")  # expected: "accepted" or "rejected"

    if not order_assign_id or new_status not in ["accepted", "rejected"]:
        return jsonify({"success": False, "message": "Invalid request"}), 400

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        # First update the order_assignments table
        query = """
            UPDATE order_assignments
            SET status = %s
            WHERE id = %s AND agent_id = %s
        """
        cursor.execute(query, (new_status, order_assign_id, agent_id))
        db.commit()

        if cursor.rowcount == 0:
            return jsonify({"success": False, "message": "Order not found or not assigned to you"}), 404

        # If accepted, also update the orders table
        if new_status == "accepted":
            cursor.execute("SELECT order_id FROM order_assignments WHERE id = %s", (order_assign_id,))
            result = cursor.fetchone()
            if result:
                order_id = result["order_id"]
                
                # <-- NEW: Get customer_id and tracking_id from the order
                cursor.execute("SELECT customer_id, tracking_id FROM orders WHERE id = %s", (order_id,))
                order_info = cursor.fetchone()
                customer_id = order_info['customer_id']
                tracking_id = order_info['tracking_id']

                # Update order status
                cursor.execute(
                    "UPDATE orders SET status = %s WHERE id = %s",
                    ("In Transit", order_id)
                )

                # Mark agent as busy
                cursor.execute(
                    "UPDATE delivery_agent SET is_busy = 1 WHERE id = %s",
                    (agent_id,)
                )
                
                # ------ generate otp and send notification -------
                pickup_otp, expiray_date = generate_otp()
                cursor.execute("""
                    UPDATE order_assignments
                    SET pickup_otp = %s, otp_expiry = %s
                    WHERE id = %s
                """, pickup_otp, expiray_date, order_assign_id)
                
                # now sending notification to customer, regarding otp
                # <-- NEW: Construct the message and insert the notification for the CUSTOMER
                notification_message = f"Your package #{tracking_id} is on its way! Please provide the pickup OTP: {pickup_otp} to the agent."
                cursor.execute(
                    """
                    INSERT INTO notifications (customer_id, notification_type, message) 
                    VALUES (%s, 'OTP', %s)
                    """,
                    (customer_id, notification_message)
                )

        db.commit()

        return jsonify({"success": True, "message": f"Order {new_status} successfully"})

    except Exception as e:
        db.rollback()
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        cursor.close()
        db.close()


# ===================================
# current active order details
@delivery_agent_bp.route("/current_order", methods=["GET"])
def current_order():
    agent_id = session.get("user_id")
    if not agent_id:
        return jsonify({"success": False, "message": "Agent not logged in"}), 401

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        query = """
            SELECT
                oa.id AS orderAssignId,
                oa.order_id,
                o.receiver_name,
                o.tracking_id,
                o.sender_address,
                o.receiver_address,
                o.status AS order_status,
                oa.status AS assignment_status,
                o.created_at,
                op.distance_km
            FROM order_assignments oa
            JOIN orders o ON oa.order_id = o.id
            JOIN order_pricing op ON o.id = op.order_id
            WHERE oa.agent_id = %s
            AND oa.status IN ('accepted', 'picked', 'in_transit')
            ORDER BY o.created_at DESC
            LIMIT 1
        """
        cursor.execute(query, (agent_id,))
        active_order = cursor.fetchone()

        if not active_order:
            return jsonify({"success": False, "message": "No active order"}), 200

        # Format created_at -> "12 Aug, 2025 10:30 AM"
        if active_order.get("created_at"):
            active_order["created_at"] = active_order["created_at"].strftime("%d %b, %Y %I:%M %p")

        return jsonify({"success": True, "order": active_order})

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        cursor.close()
        db.close()


# ===================================
# update delivery agent live location
@delivery_agent_bp.route("/update_location", methods=["POST"])
def update_location():
    agent_id = session.get("user_id")
    if not agent_id:
        return jsonify({"success": False, "message": "Agent not logged in"}), 401

    data = request.get_json()
    lat = data.get("lat")
    lng = data.get("lng")

    if not lat or not lng:
        return jsonify({"success": False, "message": "Latitude & Longitude required"}), 400

    db = get_db_connection()
    cursor = db.cursor()

    try:
        query = """
            UPDATE delivery_agent
            SET current_lat = %s, current_long = %s, last_seen = NOW()
            WHERE id = %s
        """
        cursor.execute(query, (lat, lng, agent_id))
        db.commit()

        return jsonify({"success": True, "message": "Location updated successfully"})

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        cursor.close()
        db.close()


# ===================
# update order status
# ===================

@delivery_agent_bp.route("/change_order_status", methods=["POST"])
def change_order_status():
    data = request.get_json()
    tracking_id = data.get("tracking_id")
    status = data.get("status")

    db = get_db_connection()
    cursor = db.cursor()

    try:
        cursor.execute("UPDATE orders SET order_status = %s WHERE tracking_id = %s", (status, tracking_id))
        db.commit()
        return jsonify({"success": True})
    except Exception as e:
        db.rollback()
        return jsonify({"success": False, "error": str(e)})
    finally:
        cursor.close()
        db.close()


def generate_otp(expiry_minutes=60):
    """
    Generate a 6-digit OTP and expiry timestamp.
    """
    otp = str(random.randint(100000, 999999))
    expiry = datetime.datetime.now() + datetime.timedelta(minutes=expiry_minutes)
    return otp, expiry

# =============================
# verifying otp
# =============================
@delivery_agent_bp.route("/verify_pickup_otp", methods=["POST"])
def verify_pickup_otp():
    data = request.get_json()
    order_assign_id = data.get("order_assign_id")
    order_id = data.get("order_id")
    entered_otp = data.get("otp")
    
    print("Entered OTP: ",entered_otp)

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT pickup_otp, otp_expiry FROM order_assignments 
        WHERE id = %s
    """, (order_assign_id,))
    record = cursor.fetchone()

    if not record:
        return jsonify({"success": False, "message": "Order not found."}), 404

    # Check if OTP is expired
    if record["otp_expiry"] < datetime.now():
        return jsonify({"success": False, "message": "OTP has expired."})

    # Check if OTP is correct
    if record["pickup_otp"] != entered_otp:
        return jsonify({"success": False, "message": "Invalid OTP."})

    # OTP is valid and not expired → mark as picked up
    cursor.execute("""
        UPDATE order_assignments 
        SET status='picked', pickup_otp=NULL, otp_expiry=NULL
        WHERE id=%s
    """, (order_assign_id,))

    cursor.execute("""
        INSERT INTO tracking_history (order_id, status, location, updated_at)
        VALUES (%s, 'Picked Up', 'Package picked by agent', NOW())
    """, (order_id,))
    
    # --------- now adding drop otp -----------
    drop_otp, expiray_date = generate_otp()
    cursor.execute("""
        UPDATE order_assignments
        SET pickup_otp = %s, otp_expiry = %s
        WHERE id = %s
    """, drop_otp, expiray_date, order_assign_id)
    
    # ------- notification ----------------
    # 1. Get customer_id and tracking_id for the notification message
    cursor.execute("SELECT customer_id, tracking_id FROM orders WHERE id = %s", (order_id,))
    order_info = cursor.fetchone()
    customer_id = order_info['customer_id']
    tracking_id = order_info['tracking_id']
    
    # 2. Create the notification message for the CUSTOMER
    notification_message = f"Your package #{tracking_id} has been picked up! The drop-off OTP is {drop_otp}. Please share this with the receiver."
    cursor.execute(
        """
        INSERT INTO notifications (customer_id, notification_type, message) 
        VALUES (%s, 'OTP', %s)
        """,
        (customer_id, notification_message)
    )

    db.commit()
    return jsonify({"success": True})


# =============================
# Verifying Drop OTP
# =============================
@delivery_agent_bp.route("/verify_drop_otp", methods=["POST"])
def verify_drop_otp():
    data = request.get_json()
    order_assign_id = data.get("order_assign_id")
    order_id = data.get("order_id")
    entered_otp = data.get("otp")
    agent_id = session.get("user_id")

    print("Entered Drop OTP: ", entered_otp)

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    # Fetch drop OTP and expiry
    cursor.execute("""
        SELECT pickup_otp, otp_expiry 
        FROM order_assignments 
        WHERE id = %s
    """, (order_assign_id,))
    record = cursor.fetchone()

    if not record:
        return jsonify({"success": False, "message": "Order not found."}), 404

    # Check if OTP is expired
    if record["otp_expiry"] < datetime.now():
        return jsonify({"success": False, "message": "OTP has expired."})

    # Check if OTP is correct
    if record["pickup_otp"] != entered_otp:
        return jsonify({"success": False, "message": "Invalid OTP."})

    # OTP is valid and not expired → mark as delivered
    cursor.execute("""
        UPDATE order_assignments 
        SET status='delivered', pickup_otp=NULL, otp_expiry=NULL
        WHERE id=%s
    """, (order_assign_id,))

    # Add to tracking history
    cursor.execute("""
        INSERT INTO tracking_history (order_id, status, location, updated_at)
        VALUES (%s, 'Delivered', 'Package delivered to customer', NOW())
    """, (order_id,))
    
    # updating order status in order table
    cursor.execute("""
        UPDATE order_assignments 
        SET status='Delivered' 
        WHERE id=%s
    """, (order_id,))
    
    # again updating is_busy status
    cursor.execute("""
        UPDATE delivery_agent 
        SET is_busy = 0  
        WHERE id=%s
    """, (agent_id,))

    db.commit()
    return jsonify({"success": True})


# ==============================
# Delivery agen online/offline
# ==============================
@delivery_agent_bp.route('/toggle_status', methods=['POST'])
def toggle_status():
    agent_id = session.get("user_id")
    if not agent_id:
        return jsonify({'success': False, 'message': 'Authentication error'}), 401

    try:
        # Get the new status from the incoming JSON request
        new_status = request.json.get('status')
        status_value = 1 if new_status == 'online' else 0

        db = get_db_connection()
        cursor = db.cursor()
        
        # Update the database
        cursor.execute(
            "UPDATE delivery_agent SET online_status = %s WHERE id = %s",
            (status_value, agent_id)
        )
        db.commit()
        
        # Update the status in the session for consistency
        session['online_status'] = status_value

        cursor.close()
        db.close()
        
        return jsonify({'success': True, 'new_status': new_status})
    except Exception as e:
        print(f"Error toggling status: {e}")
        return jsonify({'success': False, 'message': 'An internal error occurred'}), 500
    
    
# ====================================
# update vehicle info
# ====================================
# In your delivery_agent.py file

@delivery_agent_bp.route('/update_vehicle', methods=['POST'])
def update_vehicle():
    agent_id = session.get("user_id")
    if not agent_id:
        return jsonify({'success': False, 'message': 'Authentication error'}), 401
        
    try:
        vehicle_type = request.form.get('vehicleType')
        vehicle_number = request.form.get('vehicleNumber', '').strip().upper()

        # --- Server-side validation ---
        if not vehicle_type:
            return jsonify({'success': False, 'message': 'Please select a vehicle type.'}), 400
        if not vehicle_number:
            return jsonify({'success': False, 'message': 'Vehicle number cannot be empty.'}), 400
        # Optional: Add a regex for vehicle number format if needed

        db = get_db_connection()
        cursor = db.cursor()
        
        cursor.execute(
            "UPDATE delivery_agent SET vehicle_type = %s, vehicle_number = %s WHERE id = %s",
            (vehicle_type, vehicle_number, agent_id)
        )
        db.commit()
        
        cursor.close()
        db.close()
        
        return jsonify({'success': True, 'message': 'Vehicle details updated successfully!'})
    except Exception as e:
        print(f"Error updating vehicle: {e}")
        return jsonify({'success': False, 'message': 'An internal error occurred.'}), 500
    
# ==============================
# earnings related page
# ==============================

# MAIN PAGE ROUTE
@delivery_agent_bp.route("/earnings")
def earnings_page():
    """Renders the main earnings page, defaulting to today's data."""
    # We'll fetch today's data initially. The AJAX endpoint will handle other periods.
    # This logic is duplicated in the AJAX endpoint for the 'today' case.
    agent_id = session.get("user_id")
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    
    # Get stats for today
    stats_query = """
        SELECT COUNT(*) AS total_trips, COALESCE(SUM(op.delivery_agent_commission), 0) AS total_earnings
        FROM order_assignments oa
        JOIN order_pricing op ON oa.order_id = op.order_id
        WHERE oa.agent_id = %s AND oa.status = 'delivered' AND DATE(oa.updated_at) = CURDATE()
    """
    cursor.execute(stats_query, (agent_id,))
    stats = cursor.fetchone()

    # Get transactions for today
    transactions_query = """
        SELECT o.tracking_id, oa.updated_at, op.delivery_agent_commission
        FROM order_assignments oa
        JOIN orders o ON oa.order_id = o.id
        JOIN order_pricing op ON oa.order_id = op.order_id
        WHERE oa.agent_id = %s AND oa.status = 'delivered' AND DATE(oa.updated_at) = CURDATE()
        ORDER BY oa.updated_at DESC
    """
    cursor.execute(transactions_query, (agent_id,))
    transactions = cursor.fetchall()
    
    cursor.close()
    db.close()

    return render_template(
        "courier/earnings.html",
        stats=stats,
        transactions=transactions,
        active_page="earnings"
    )


# AJAX DATA ROUTE
@delivery_agent_bp.route("/earnings/data")
def earnings_data():
    """Fetches earnings stats and transactions for a given period (today, week, month)."""
    agent_id = session.get("user_id")
    period = request.args.get('period', 'today') # Default to 'today'

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    # Base WHERE clauses for different periods
    if period == 'week':
        where_clause = "YEARWEEK(oa.updated_at) = YEARWEEK(CURDATE())"
    elif period == 'month':
        where_clause = "YEAR(oa.updated_at) = YEAR(CURDATE()) AND MONTH(oa.updated_at) = MONTH(CURDATE())"
    else: # Default to today
        where_clause = "DATE(oa.updated_at) = CURDATE()"

    # Get stats for the period
    stats_query = f"""
        SELECT COUNT(*) AS total_trips, COALESCE(SUM(op.delivery_agent_commission), 0) AS total_earnings
        FROM order_assignments oa
        JOIN order_pricing op ON oa.order_id = op.order_id
        WHERE oa.agent_id = %s AND oa.status = 'delivered' AND {where_clause}
    """
    cursor.execute(stats_query, (agent_id,))
    stats = cursor.fetchone()

    # Get transactions for the period
    transactions_query = f"""
        SELECT o.tracking_id, oa.updated_at, op.delivery_agent_commission
        FROM order_assignments oa
        JOIN orders o ON oa.order_id = o.id
        JOIN order_pricing op ON oa.order_id = op.order_id
        WHERE oa.agent_id = %s AND oa.status = 'delivered' AND {where_clause}
        ORDER BY oa.updated_at DESC
    """
    cursor.execute(transactions_query, (agent_id,))
    transactions = cursor.fetchall()
    
    cursor.close()
    db.close()

    # Render the HTML snippets and return as JSON
    stats_html = render_template("courier/_earnings_stats.html", stats=stats)
    transactions_html = render_template("courier/_transaction_list.html", transactions=transactions)

    return jsonify(stats_html=stats_html, transactions_html=transactions_html)