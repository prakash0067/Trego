from flask import Blueprint, jsonify, render_template, request, redirect, url_for, flash, session
from config import get_db_connection
from werkzeug.security import generate_password_hash
import os
import uuid
from datetime import datetime, timedelta
from werkzeug.utils import secure_filename
import requests
import random
from math import radians, sin, cos, sqrt, atan2

customer_bp = Blueprint("customer", __name__, url_prefix="/customer")

UPLOAD_FOLDER = "static/profile_pics"  # folder to store profile pictures
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@customer_bp.route("/profile", methods=["GET", "POST"])
def customer_profile():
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
        cursor.execute("SELECT active_status FROM customers WHERE id=%s", (user_id,))
        user_status = cursor.fetchone()
        active_status = user_status['active_status'] if user_status else None

        # Update profile picture
        if file and allowed_file(file.filename):
            filename = f"{uuid.uuid4().hex}_{secure_filename(file.filename)}"
            filepath = os.path.join(os.getcwd(), UPLOAD_FOLDER, filename)
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            file.save(filepath)
            cursor.execute("UPDATE customers SET profile_pic=%s WHERE id=%s", (filename, user_id))
            session['profile_pic'] = filename

        # Build update query dynamically
        update_fields = []
        update_values = []

        if full_name:
            update_fields.append("name=%s")
            update_values.append(full_name)

        if password:
            hashed_pw = generate_password_hash(password)
            update_fields.append("password_hash=%s")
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
            update_values.append(1)  # customer becomes active after completing profile

        # Execute update if there are fields to update
        if update_fields:
            update_values.append(user_id)
            query = f"UPDATE customers SET {', '.join(update_fields)} WHERE id=%s"
            cursor.execute(query, tuple(update_values))

        db.commit()
        flash("Profile updated successfully!", "success")
        return redirect(url_for("customer.customer_profile"))

    # GET method – fetch current user info
    cursor.execute("""
    SELECT name, email, profile_pic, state, city, pincode, phone_number, address, active_status 
    FROM customers 
    WHERE id=%s""", (user_id,))
    user = cursor.fetchone()

    cursor.close()
    db.close()

    return render_template("customer/profile.html", user=user, active_page="profile")


# send package or add courier

# Dispatcher agent list page
@customer_bp.route("/send_package")
def send_package():
    return render_template("customer/send_package.html", active_page="send_package")

def calculate_distance(lat1, lon1, lat2, lon2):
    # Haversine formula
    R = 6371.0  # Earth radius in km
    lat1, lon1, lat2, lon2 = map(radians, [float(lat1), float(lon1), float(lat2), float(lon2)])

    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat / 2)**2 + cos(lat1) * cos(lat2) * sin(dlon / 2)**2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return R * c   # distance in km


def get_customer_details(customer_id):
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM customers WHERE id = %s", (customer_id,))
    customer = cursor.fetchone()
    cursor.close()
    db.close()
    return customer


CITY_ALIASES = {
    "bengaluru": "bangalore",
    "bombay": "mumbai",
    "delhincr": "delhi",
    # add more as needed
}

def normalize_city(name):
    if not name:
        return ""
    return name.lower().replace(" ", "").replace("-", "")

def standardize_city(name):
    norm = normalize_city(name)
    return CITY_ALIASES.get(norm, norm)


def get_city_from_coordinates(lat, lon):
    try:
        url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}"
        response = requests.get(url, headers={"User-Agent": "courier-app"})
        data = response.json()
        city = data.get("address", {}).get("city") or data.get("address", {}).get("town") or data.get("address", {}).get("village")
        state = data.get("address", {}).get("state")
        return city, state
    except Exception as e:
        print("Reverse geocode error:", e)
        return None, None


# ---------------------------------
# generate unique id (tracking id)
# ---------------------------------

def generate_tracking_id(cursor):
    """Generate a unique tracking ID in format ST123456IN."""
    while True:
        number = random.randint(100000, 999999)  # 6-digit random number
        tracking_id = f"ST{number}IN"

        # Check if it already exists in DB
        cursor.execute("SELECT id FROM orders WHERE tracking_id = %s", (tracking_id,))
        existing = cursor.fetchone()

        if not existing:  # Unique ID found
            return tracking_id


def generate_otp(expiry_minutes=10):
    """
    Generate a 6-digit OTP and expiry timestamp.
    """
    otp = str(random.randint(100000, 999999))
    expiry = datetime.datetime.now() + datetime.timedelta(minutes=expiry_minutes)
    return otp, expiry


# ==========================================
# assigning the dispatcher or delivery agent
# ==========================================

def assign_local_agent(order_id, sender_lat, sender_long, receiver_lat, receiver_long, cursor, db):
    """
    Assign nearest available delivery agent to a local order.
    """
    cursor.execute("""
        SELECT id,
               (6371 * ACOS(
                    COS(RADIANS(%s)) * COS(RADIANS(current_lat)) *
                    COS(RADIANS(current_long) - RADIANS(%s)) +
                    SIN(RADIANS(%s)) * SIN(RADIANS(current_lat))
               )) AS distance
        FROM delivery_agent
        WHERE is_busy = 0 AND online_status = 1 AND current_lat IS NOT NULL AND current_long IS NOT NULL
        ORDER BY distance ASC
        LIMIT 1
    """, (sender_lat, sender_long, sender_lat))
    agent = cursor.fetchone()

    if agent:
        # Generate OTP using helper
        pickup_otp, otp_expiry = generate_otp()
                
        cursor.execute("""
            INSERT INTO order_assignments (order_id, agent_id, drop_lat, drop_long, status, created_at, pickup_otp, otp_expiry)
            VALUES (%s, %s, %s, %s, 'assigned', NOW(), %s, %s)
        """, (order_id, agent["id"], receiver_lat, receiver_long, pickup_otp, otp_expiry), )

        cursor.execute("UPDATE delivery_agent SET is_busy=1 WHERE id=%s", (agent["id"],))

        # Add tracking history
        cursor.execute("""
            INSERT INTO tracking_history (order_id, status, location, updated_at)
            VALUES (%s, 'Assigned', 'Assigned to Delivery Agent', NOW())
        """, (order_id,))
        db.commit()
        return agent["id"]
    return None


def assign_dispatcher(order_id, sender_lat, sender_long, cursor, db):
    """
    Assign nearest dispatcher to an intercity order.
    """
    cursor.execute("""
        SELECT id,
               (6371 * ACOS(
                    COS(RADIANS(%s)) * COS(RADIANS(dispatcher_lat)) *
                    COS(RADIANS(dispatcher_long) - RADIANS(%s)) +
                    SIN(RADIANS(%s)) * SIN(RADIANS(dispatcher_lat))
               )) AS distance
        FROM users
        WHERE role='dispatcher' AND dispatcher_lat IS NOT NULL AND dispatcher_long IS NOT NULL
        ORDER BY distance ASC
        LIMIT 1
    """, (sender_lat, sender_long, sender_lat))
    dispatcher = cursor.fetchone()

    if dispatcher:
        cursor.execute("""
            INSERT INTO dispatcher_assignments (order_id, dispatcher_id, status, created_at)
            VALUES (%s, %s, 'pending', NOW())
        """, (order_id, dispatcher["id"]))

        # Add tracking history
        cursor.execute("""
            INSERT INTO tracking_history (order_id, status, location, updated_at)
            VALUES (%s, 'Assigned', 'Assigned to Dispatcher', NOW())
        """, (order_id,))
        db.commit()
        return dispatcher["id"]
    return None


# ===============================================
# save order code to insrt data into orders table
@customer_bp.route("/save_order", methods=["POST"])
def save_order():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"success": False, "message": "Please login first!"}), 401

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    
    try:
        # Get form data
        receiver_name = request.form.get("receiver_name")
        receiver_phone = request.form.get("receiver_phone")
        receiver_alt_phone = request.form.get("receiver_alt_phone")
        drop_address = request.form.get("receiver_address")
        receiver_pincode = request.form.get("receiver_pincode")
        receiver_state = request.form.get("receiver_state")
        receiver_city = request.form.get("receiver_city")
        sender_address = request.form.get("sender_pickup")
        
        weight = float(request.form.get("weight", 0))
        package_type = request.form.get("package_type")
        package_desc = request.form.get("package_details")
        
        sender_log = request.form.get("sender_lon")
        sender_lat = request.form.get("sender_lat")
        receiver_log = request.form.get("receiver_lon")
        receiver_lat = request.form.get("receiver_lat")
        
        # --- Distance ---
        distance_km = float(calculate_distance(sender_lat, sender_log, receiver_lat, receiver_log))

        # --- Get Pricing Rules ---
        cursor.execute("SELECT * FROM system_pricing_settings LIMIT 1")
        pricing = cursor.fetchone()
        if not pricing:
            return jsonify({"success": False, "message": "Pricing rules not set"}), 500

        base_fare = float(pricing["base_fare"])
        per_km = float(pricing["per_km_price"])
        per_kg = float(pricing["per_kg_price"])
        fragile_charge = float(pricing["fragile_goods_fee"])
        cod_charges = float(pricing["cod_fee"])
        tax_percent = float(pricing["tax_percent"])
        dispatcher_commission_perc = float(pricing["dispatcher_commission_percent"])
        delivery_agent_commission_perc = float(pricing["delivery_agent_commission_percent"])
        
        delivery_agent_base_com = float(pricing["delivery_agent_base_commission"])
        dispatcher_base_com = float(pricing["dispatcher_base_commission"])
        
         # --- Base Price ---
        cost = base_fare + (distance_km * per_km) + (weight * per_kg)

        # --- Extra Charges ---
        if package_type.lower() == "fragile":
            cost += fragile_charge

        # COD (let’s assume a field in form: cod_payment=yes/no)
        cod_payment = request.form.get("payment_mode", "no")
        if cod_payment.lower() == "cash":
            cost += cod_charges
            cod_payment = "COD"
        else:
            cod_payment = "UPI"

        # --- Check if Dispatcher Needed ---
        dispatcher_needed = False
        # Fetch customer profile
        customer = get_customer_details(user_id)
        profile_city = customer["city"].lower()
        profile_state = customer["state"].lower()
        sender_contact = customer["phone_number"]
        sender_city = customer["city"]
        sender_state = customer["state"]
        sender_pincode = customer["pincode"]

        # Reverse geocode pickup location
        pickup_city, pickup_state = get_city_from_coordinates(sender_lat, sender_log)

        # Use pickup_city if available, else fallback to profile city
        effective_pickup_city = (pickup_city or profile_city).lower()
        effective_pickup_state = (pickup_state or profile_state).lower()

        # Compare with drop city/state
        pickup_city_std = standardize_city(effective_pickup_city)
        drop_city_std = standardize_city(receiver_city)
        order_route_type = "local"

        if pickup_city_std != drop_city_std or effective_pickup_state.lower() != receiver_state.lower():
            dispatcher_needed = True
        else:
            dispatcher_needed = False

        # Commissions
        if dispatcher_needed:
            dispatcher_commission = (cost * dispatcher_commission_perc) / 100
            dispatcher_commission += dispatcher_base_com
            delivery_agent_commission = (cost * delivery_agent_commission_perc * 2) / 100  # 2 agents needed
            delivery_agent_commission += delivery_agent_base_com
            order_route_type = "intercity"
        else:
            dispatcher_commission = 0
            delivery_agent_commission = (cost * delivery_agent_commission_perc) / 100
            delivery_agent_commission += delivery_agent_base_com

        # --- Final Price with Tax ---
        subtotal = cost + dispatcher_commission + delivery_agent_commission
        tax = (subtotal * tax_percent) / 100
        total_price = subtotal + tax
        
        # generating tracking id
        tracking_id = generate_tracking_id(cursor)
        
        # --- 4. Insert into orders ---
        cursor.execute("""
            INSERT INTO orders (
                tracking_id, customer_id, receiver_name, receiver_address, receiver_pincode, receiver_city, receiver_state, drop_lat, drop_long, 
                sender_address, sender_pincode, sender_city, sender_state, pickup_lat, pickup_long, sender_phone, receiver_phone, receiver_alt_phone,
                package_details, package_type, weight, payment_mode, route_type, status, created_at 
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'Pending',NOW())
        """, (
            tracking_id, user_id, receiver_name, drop_address, receiver_pincode, receiver_city, receiver_state,
            receiver_lat, receiver_log, sender_address, sender_pincode, sender_city, sender_state, sender_lat, sender_log,sender_contact, receiver_phone, receiver_alt_phone,
            package_desc, package_type, weight, cod_payment, order_route_type
        ))
        order_id = cursor.lastrowid

        # --- 5. Insert into order_pricing ---
        cursor.execute("""
            INSERT INTO order_pricing (
                order_id, distance_km, weight_kg, 
                base_price, distance_price, weight_price, 
                fragile_fee, cod_fee, tax_amount, 
                dispatcher_commission, delivery_agent_commission, 
                total_price, payment_status, created_at
            ) VALUES (
                %s,%s,%s,
                %s,%s,%s,
                %s,%s,%s,
                %s,%s,
                %s,'Pending',NOW()
            )
        """, (
            order_id, distance_km, weight,
            base_fare, distance_km * per_km, weight * per_kg,
            fragile_charge, cod_charges, tax,
            dispatcher_commission, delivery_agent_commission,
            total_price
        ))
        
        db.commit()
        
        # order is placed, now assign an agent or dispatcher
        # Assign agent or dispatcher
        if order_route_type == "local":
            assigned_agent = assign_local_agent(order_id, sender_lat, sender_log, receiver_lat, receiver_log, cursor, db)
            if assigned_agent:
                print(f"✅ Order {order_id} assigned to agent {assigned_agent}")
            else:
                print("⚠️ No available delivery agents")

        else:  # intercity
            assigned_dispatcher = assign_dispatcher(order_id, sender_lat, sender_log, cursor, db)
            if assigned_dispatcher:
                print(f"✅ Order {order_id} assigned to dispatcher {assigned_dispatcher}")
            else:
                print("⚠️ No dispatcher available")
                


       
        return jsonify({
            "success": True,
            "tracking_id": tracking_id,
            "order_id": order_id,
            "total_price": total_price
        })

    except Exception as e:
        db.rollback()
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": str(e)}), 500


# =========================================
# code for preview, means for order summary
# =========================================
@customer_bp.route("/preview_order", methods=["POST"])
def preview_order():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"success": False, "message": "Please login first!"}), 401

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        # Get form data
        receiver_name = request.form.get("receiver_name")
        receiver_phone = request.form.get("receiver_phone")
        receiver_alt_phone = request.form.get("receiver_alt_phone")
        drop_address = request.form.get("receiver_address")
        receiver_pincode = request.form.get("receiver_pincode")
        receiver_state = request.form.get("receiver_state")
        receiver_city = request.form.get("receiver_city")
        sender_address = request.form.get("sender_pickup")
        
        weight = float(request.form.get("weight", 0))
        package_type = request.form.get("package_type")
        package_desc = request.form.get("package_details")
        
        sender_log = request.form.get("sender_lon")
        sender_lat = request.form.get("sender_lat")
        receiver_log = request.form.get("receiver_lon")
        receiver_lat = request.form.get("receiver_lat")
        
        # --- Distance ---
        distance_km = float(calculate_distance(sender_lat, sender_log, receiver_lat, receiver_log))

        # --- Get Pricing Rules ---
        cursor.execute("SELECT * FROM system_pricing_settings LIMIT 1")
        pricing = cursor.fetchone()
        if not pricing:
            return jsonify({"success": False, "message": "Pricing rules not set"}), 500

        base_fare = float(pricing["base_fare"])
        per_km = float(pricing["per_km_price"])
        per_kg = float(pricing["per_kg_price"])
        fragile_charge = float(pricing["fragile_goods_fee"])
        cod_charges = float(pricing["cod_fee"])
        tax_percent = float(pricing["tax_percent"])
        dispatcher_commission_perc = float(pricing["dispatcher_commission_percent"])
        delivery_agent_commission_perc = float(pricing["delivery_agent_commission_percent"])
        
        delivery_agent_base_com = float(pricing["delivery_agent_base_commission"])
        dispatcher_base_com = float(pricing["dispatcher_base_commission"])
        
         # --- Base Price ---
        cost = base_fare + (distance_km * per_km) + (weight * per_kg)

        # --- Extra Charges ---
        if package_type.lower() == "fragile":
            cost += fragile_charge

        # COD (let’s assume a field in form: cod_payment=yes/no)
        cod_payment = request.form.get("payment_mode", "no")
        if cod_payment.lower() == "cash":
            cost += cod_charges

        # --- Check if Dispatcher Needed ---
        dispatcher_needed = False
        # Fetch customer profile
        customer = get_customer_details(user_id)
        profile_city = customer["city"].lower()
        profile_state = customer["state"].lower()
        sender_name = customer["name"]
        sender_contact = customer["phone_number"]

        # Reverse geocode pickup location
        pickup_city, pickup_state = get_city_from_coordinates(sender_lat, sender_log)

        # Use pickup_city if available, else fallback to profile city
        effective_pickup_city = (pickup_city or profile_city).lower()
        effective_pickup_state = (pickup_state or profile_state).lower()

        # Compare with drop city/state
        pickup_city_std = standardize_city(effective_pickup_city)
        drop_city_std   = standardize_city(receiver_city)

        if pickup_city_std != drop_city_std or effective_pickup_state.lower() != receiver_state.lower():
            dispatcher_needed = True
        else:
            dispatcher_needed = False

        # Commissions
        if dispatcher_needed:
            dispatcher_commission = (cost * dispatcher_commission_perc) / 100
            dispatcher_commission += dispatcher_base_com
            delivery_agent_commission = (cost * delivery_agent_commission_perc * 2) / 100  # 2 agents needed
            delivery_agent_commission += delivery_agent_base_com
        else:
            dispatcher_commission = 0
            delivery_agent_commission = (cost * delivery_agent_commission_perc) / 100
            delivery_agent_commission += delivery_agent_base_com
            

        # --- Final Price with Tax ---
        subtotal = cost + dispatcher_commission + delivery_agent_commission
        tax = (subtotal * tax_percent) / 100
        total_price = subtotal + tax
        other_charges = fragile_charge + cod_charges + dispatcher_commission + delivery_agent_commission
        
        print(request.form)

        # --- Return final response ---
        return jsonify({
            "success": True,
            "bill": {
                # Price / charges
                "base_fare": base_fare,
                "distance_charge": round(distance_km * per_km, 2),
                "weight_charge": round(weight * per_kg, 2),
                "other_charge": round(other_charges, 2),
                "tax": round(tax, 2),
                "total_price": round(total_price, 2),
                "tax_percent": round(tax_percent ,2),

                # Commission details
                "dispatcher_commission": round(dispatcher_commission, 2),
                "delivery_agent_commission": round(delivery_agent_commission, 2),

                # Pickup details
                "pickup_name": sender_name,
                "pickup_address": sender_address,
                "pickup_contact": sender_contact,

                # Drop details
                "drop_name": receiver_name,
                "drop_address": drop_address,
                "drop_city_state": f"{receiver_city.title()}, {receiver_state.title()}",
                "drop_contact": receiver_phone,
                "drop_alt_contact": receiver_alt_phone,

                # Order details
                "order_type": package_type,
                "weight": weight,
                "distance": round(distance_km, 2),
                "fragile": True if package_type.lower() == "fragile" else False,
                "payment_method": cod_payment.title(),
                "order_desc": package_desc
            }
        }), 200


    except Exception as e:
        db.rollback()
        cursor.close()
        db.close()
        return jsonify({"success": False, "message": str(e)}), 500


# ========================================
# redirecting customer to track order page

@customer_bp.route("/track_order/<int:order_id>")
def track_order(order_id):
    user_id = session.get("user_id")
    if not user_id:
        flash("Please login first!", "danger")
        return redirect(url_for("home"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    # 1. Fetch order details
    cursor.execute("""
        SELECT o.*, c.name AS customer_name, c.phone_number AS customer_phone,
               c.address AS customer_address, c.city AS customer_city, c.state AS customer_state,
               c.pincode AS customer_pincode
        FROM orders o
        JOIN customers c ON o.customer_id = c.id
        WHERE o.id = %s
    """, (order_id,))
    order = cursor.fetchone()

    if not order:
        flash("Order not found!", "danger")
        return redirect(url_for("customer_dashboard"))

    # 2. Fetch assigned delivery agent (if any)
    cursor.execute("""
        SELECT da.id, da.name, da.phone_number, da.vehicle_type, da.vehicle_number, da.profile_pic
        FROM order_assignments oa
        JOIN delivery_agent da ON oa.agent_id = da.id
        WHERE oa.order_id = %s
        ORDER BY oa.created_at DESC
        LIMIT 1
    """, (order_id,))
    assigned_agent = cursor.fetchone()

    # 3. Fetch pricing details
    cursor.execute("""
        SELECT *
        FROM order_pricing
        WHERE order_id = %s
    """, (order_id,))
    pricing = cursor.fetchone()

    # 4. Fetch tracking history (ordered by latest update)
    cursor.execute("""
        SELECT *
        FROM tracking_history
        WHERE order_id = %s
        ORDER BY updated_at DESC
    """, (order_id,))
    tracking_history = cursor.fetchall()

    cursor.close()
    db.close()

    return render_template(
        "customer/order_track.html",
        active_page="home",
        order=order,
        assigned_agent=assigned_agent,
        pricing=pricing,
        tracking_history=tracking_history
    )



# ===============================
# B) The AJAX Endpoint for Live Agent Location
@customer_bp.route('/api/agent_location/<int:agent_id>')
def get_agent_location(agent_id):
    """API endpoint to get an agent's current coordinates."""
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT current_lat, current_long FROM delivery_agent WHERE id = %s", (agent_id,))
    location = cursor.fetchone()
    cursor.close()
    db.close()
    if location:
        return jsonify(lat=location['current_lat'], lng=location['current_long'])
    return jsonify(error="Location not found"), 404



# =============================
# display notification
# =============================
# 1. ROUTE TO DISPLAY THE FULL NOTIFICATIONS PAGE
@customer_bp.route("/notifications")
def notifications_page():
    agent_id = session.get("user_id")
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    
    # Fetch all notifications for the agent, newest first
    cursor.execute(
        "SELECT * FROM notifications WHERE customer_id = %s ORDER BY created_at DESC",
        (agent_id,)
    )
    all_notifications = cursor.fetchall()

    # Mark all of this agent's notifications as read since they are viewing the page
    cursor.execute("UPDATE notifications SET is_read = 1 WHERE customer_id = %s AND is_read = 0", (agent_id,))
    db.commit()

    cursor.close()
    db.close()

    # Clear the count from the session
    session['unread_notifications'] = 0

    return render_template(
        "customer/notifications.html",
        notifications=all_notifications,
        active_page="home"
    )


# 2. AJAX ROUTE FOR POLLING EVERY 30 SECONDS
@customer_bp.route("/notifications/check")
def check_notifications():
    agent_id = session.get("user_id")
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    
    print("Check Notification Called...!")

    # Fetch the count of UNREAD notifications
    cursor.execute(
        "SELECT COUNT(*) as unread_count FROM notifications WHERE customer_id = %s AND is_read = 0",
        (agent_id,)
    )
    result = cursor.fetchone()
    unread_count = result['unread_count'] if result else 0

    cursor.close()
    db.close()
    
    # Store in session to keep the badge updated across page loads
    session['unread_notifications'] = unread_count

    return jsonify(unread_count=unread_count) 


# ================================
# Delete all notifications
# ================================

# In your delivery_agent.py file

@customer_bp.route('/notifications/clear_all', methods=['POST'])
def clear_all_notifications():
    customer_id = session.get("user_id")
    if not customer_id:
        return jsonify({'success': False, 'message': 'Authentication error'}), 401
    
    try:
        db = get_db_connection()
        cursor = db.cursor()
        
        # Delete all notifications for this specific agent
        cursor.execute("DELETE FROM notifications WHERE customer_id = %s", (customer_id,))
        db.commit()
        
        cursor.close()
        db.close()

        # Also reset the unread count in the session
        session['unread_notifications'] = 0
        
        return jsonify({'success': True, 'message': 'All notifications cleared.'})
    except Exception as e:
        print(f"Error clearing notifications: {e}")
        return jsonify({'success': False, 'message': 'An internal error occurred.'}), 500
    
    
# ==========================
# order history page
# ==========================
# In your customer.py file

@customer_bp.route('/my_shipments')
def my_shipments():
    customer_id = session.get("user_id")
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    # Fetch all orders for this customer, including the price, newest first
    query = """
        SELECT 
            o.id, o.tracking_id, o.receiver_name, o.status, o.created_at,
            op.total_price AS amount
        FROM orders o
        LEFT JOIN order_pricing op ON o.id = op.order_id
        WHERE o.customer_id = %s
        ORDER BY o.created_at DESC;
    """
    cursor.execute(query, (customer_id,))
    orders = cursor.fetchall()

    cursor.close()
    db.close()

    return render_template(
        "customer/history.html",
        orders=orders,
        active_page="history"
    )