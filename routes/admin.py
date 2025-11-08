from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from config import get_db_connection
from datetime import datetime
from werkzeug.security import generate_password_hash
import requests
import math

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

# ==========================
# admin dashboard 
# ==========================
@admin_bp.route("/dashboard")
def dashboard():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        now = datetime.now()
        
        # --- 1. NEW: Get all stats in a single, efficient query ---
        stats_query = """
            SELECT
                (SELECT COUNT(*) FROM customers) AS total_customers,
                (SELECT COUNT(*) FROM delivery_agent) AS total_couriers,
                (SELECT COUNT(*) FROM users WHERE role = 'dispatcher') AS total_dispatchers,
                (SELECT COUNT(*) FROM orders) AS total_orders,
                (SELECT COUNT(*) FROM orders WHERE status = 'In Transit') AS in_transit,
                (SELECT COUNT(*) FROM orders WHERE status = 'Delivered') AS delivered,
                (SELECT COUNT(*) FROM orders WHERE status = 'Pending') AS pending,
                (SELECT COUNT(*) FROM orders WHERE MONTH(created_at) = %s AND YEAR(created_at) = %s) AS total_orders_month,
                (SELECT COALESCE(SUM(total_price), 0) FROM order_pricing WHERE MONTH(created_at) = %s AND YEAR(created_at) = %s) AS revenue;
        """
        cursor.execute(stats_query, (now.month, now.year, now.month, now.year))
        stats = cursor.fetchone() # This single row contains all your stats

        # --- Create the list for the donut chart from the same stats result ---
        user_counts_data = [
            stats['total_customers'],
            stats['total_couriers'],
            stats['total_dispatchers']
        ]

        # --- 2. Get the list of recent orders (this query remains separate) ---
        recent_orders_query = """
            SELECT  o.id, o.tracking_id, c.name AS customer_name, o.status, 
                    o.created_at, o.due_date, op.total_price AS amount
            FROM orders o
            JOIN customers c ON c.id = o.customer_id
            LEFT JOIN order_pricing op ON op.order_id = o.id
            ORDER BY o.created_at DESC
            LIMIT 10;
        """
        cursor.execute(recent_orders_query)
        recent_orders = cursor.fetchall()
        
    finally:
        cursor.close()
        db.close()

    return render_template(
        "admin/dashboard.html",
        total_customers=stats['total_customers'],
        total_orders=stats['total_orders'],
        in_transit=stats['in_transit'],
        delivered=stats['delivered'],
        pending=stats['pending'],
        total_dispatchers=stats['total_dispatchers'],
        total_couriers=stats['total_couriers'],
        revenue=stats['revenue'],
        total_orders_month=stats['total_orders_month'],
        recent_orders=recent_orders,
        user_counts_data=user_counts_data,
        active_page="dashboard"
    )


# Dispatcher list page
@admin_bp.route("/dispatchers")
def dispatchers():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT id, name, email, phone, profile_pic FROM users WHERE role='dispatcher' ORDER BY id DESC")
    dispatcher_list = cursor.fetchall()
    cursor.close()
    db.close()
    return render_template("admin/dispatcher.html", dispatchers=dispatcher_list, active_page="dispatchers")

# Add dispatcher
@admin_bp.route("/dispatchers/add", methods=["GET", "POST"])
def add_dispatcher():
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
            return redirect(url_for("admin.add_dispatcher"))

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # Check if email already exists
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        existing_user = cursor.fetchone()

        if existing_user:
            flash("Email already exists. Please use another email.", "dispatcher_error")
            cursor.close()
            db.close()
            return redirect(url_for("admin.add_dispatcher"))

        # Hash password using bcrypt (same as register page)
        from app import bcrypt  # make sure bcrypt is initialized in app.py
        hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
        
        cursor.execute(
            "INSERT INTO users (name, email, phone, password_hash, state, city, pincode, role) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (name, email, phone, hashed_pw, state, city, pincode, 'dispatcher')
        )
        db.commit()
        cursor.close()
        db.close()

        flash("Dispatcher added successfully!", "dispatcher_success")
        return redirect(url_for("admin.dispatchers"))

    # List of states for dropdown
    states = [
        "Andhra Pradesh","Arunachal Pradesh","Assam","Bihar","Chhattisgarh","Goa","Gujarat","Haryana",
        "Himachal Pradesh","Jharkhand","Karnataka","Kerala","Madhya Pradesh","Maharashtra","Manipur",
        "Meghalaya","Mizoram","Nagaland","Odisha","Punjab","Rajasthan","Sikkim","Tamil Nadu",
        "Telangana","Tripura","Uttar Pradesh","Uttarakhand","West Bengal","Delhi","Jammu and Kashmir",
        "Ladakh","Puducherry"
    ]
    
    return render_template("admin/add_dispatcher.html", active_page="dispatchers", states=states)


# Delete dispatcher
@admin_bp.route("/dispatchers/delete/<int:dispatcher_id>", methods=["POST"])
def delete_dispatcher(dispatcher_id):
    db = get_db_connection()
    cursor = db.cursor()
    cursor.execute("DELETE FROM users WHERE id=%s AND role='dispatcher'", (dispatcher_id,))
    db.commit()
    cursor.close()
    db.close()
    flash("Dispatcher deleted successfully!", "success")
    return redirect(url_for("admin.dispatchers"))


@admin_bp.route("/orders/track")
def order_tracking():
    return render_template("admin/order_tracking.html", active_page="order_tracking")


# AJAX endpoint for live search
@admin_bp.route("/orders/search")
def search_orders():
    query = request.args.get("q", "").strip()
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("""
        SELECT o.id, o.tracking_id, c.name AS customer_name, o.status, o.created_at
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
        WHERE o.tracking_id LIKE %s
        ORDER BY o.created_at DESC
        LIMIT 20
    """, ("%" + query + "%",))
    orders = cursor.fetchall()
    
    cursor.close()
    db.close()
    return jsonify(orders)


# Order History Page
@admin_bp.route("/orders/history/<tracking_id>")
def order_history(tracking_id):
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    
    # Fetch order details
    cursor.execute("""
        SELECT o.*, 
               c.name AS customer_name, 
               c.email, 
               c.phone_number, 
               op.total_price
        FROM orders o
        JOIN customers c ON c.id = o.customer_id
        LEFT JOIN order_pricing op ON op.order_id = o.id
        WHERE o.tracking_id = %s
    """, (tracking_id,))
    order = cursor.fetchone()
    if not order:
        cursor.close()
        db.close()
        return "Order not found", 404

    # Fetch tracking history
    cursor.execute("""
        SELECT th.status, th.updated_at, th.location
        FROM tracking_history th
        WHERE th.order_id = %s
        ORDER BY th.updated_at ASC
    """, (order['id'],))
    history = cursor.fetchall()

    cursor.close()
    db.close()


    # Status images
    status_images = {
        "Pending": "truck.gif",
        "Picked Up": "pickup.gif",
        "In Transit": "intransit.gif",
        "Out for Delivery": "delivery.gif",
        "Delivered": "delivered.gif",
        "Failed Delivery": "failed.gif",
        "Returned": "returned.gif",
        "Cancelled": "cancelled.gif"
    }

    return render_template(
        "admin/order_details.html",
        order=order,
        history=history,
        status_images=status_images,
        active_page="order_tracking"
    )
    
    
# admin settings page
@admin_bp.route("/settings")
def admin_settings():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    # fetch the single row
    cursor.execute("SELECT * FROM system_pricing_settings WHERE id = 1")
    settings = cursor.fetchone()

    cursor.close()
    db.close()

    return render_template(
        "admin/admin_settings.html",
        active_page="setting",
        settings=settings or {}
    )

# Helper function
def validate_decimal(value, min_value=0, max_value=None):
    try:
        val = float(value)
        if val < min_value:
            return False
        if max_value is not None and val > max_value:
            return False
        return True
    except:
        return False


# GENERAL PRICING
@admin_bp.route("/update_general", methods=["POST"])
def update_general():
    base_fare = request.form.get("base_fare")
    per_km_price = request.form.get("per_km_price")
    per_kg_price = request.form.get("per_kg_price")
    delivery_agent_commission = request.form.get("delivery_agent_com")
    dispatcher_commission = request.form.get("dispatcher_agent_com")


    # Validation
    if not all([validate_decimal(x) for x in [base_fare, per_km_price, per_kg_price]]):
        return jsonify(success=False, message="Invalid input. Values must be non-negative numbers.")

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            UPDATE system_pricing_settings
            SET base_fare=%s, per_km_price=%s, per_kg_price=%s, delivery_agent_base_commission=%s, dispatcher_base_commission=%s, updated_at=NOW()
            WHERE id=1
        """, (base_fare, per_km_price, per_kg_price, delivery_agent_commission, dispatcher_commission))

        db.commit()
        cursor.close()
        db.close()

        return jsonify(success=True, message="General pricing updated successfully!")
    except Exception as e:
        return jsonify(success=False, message=str(e))


# COMMISSION
@admin_bp.route("/update_commission", methods=["POST"])
def update_commission():
    agent_commission = request.form.get("agent_commission")
    dispatcher_commission = request.form.get("dispatcher_commission")

    # Validation (percentages should be 0-100)
    if not all([validate_decimal(agent_commission, 0, 100),
                validate_decimal(dispatcher_commission, 0, 100)]):
        return jsonify(success=False, message="Commission values must be between 0 and 100.")

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            UPDATE system_pricing_settings
            SET delivery_agent_commission_percent=%s,
                dispatcher_commission_percent=%s,
                updated_at=NOW()
            WHERE id=1
        """, (agent_commission, dispatcher_commission))

        db.commit()
        cursor.close()
        db.close()

        return jsonify(success=True, message="Commission updated successfully!")
    except Exception as e:
        return jsonify(success=False, message=str(e))


# EXTRA CHARGES
@admin_bp.route("/update_extra", methods=["POST"])
def update_extra():
    fragile_fee = request.form.get("fragile_fee")
    cod_fee = request.form.get("cod_fee")

    # Validation
    if not all([validate_decimal(fragile_fee), validate_decimal(cod_fee)]):
        return jsonify(success=False, message="Extra charges must be non-negative numbers.")

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            UPDATE system_pricing_settings
            SET fragile_goods_fee=%s,
                cod_fee=%s,
                updated_at=NOW()
            WHERE id=1
        """, (fragile_fee, cod_fee))

        db.commit()
        cursor.close()
        db.close()

        return jsonify(success=True, message="Extra charges updated successfully!")
    except Exception as e:
        return jsonify(success=False, message=str(e))


# TAX
@admin_bp.route("/update_tax", methods=["POST"])
def update_tax():
    tax_percent = request.form.get("tax_percent")

    # Validation
    if not validate_decimal(tax_percent, 0, 100):
        return jsonify(success=False, message="Tax percent must be between 0 and 100.")

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            UPDATE system_pricing_settings
            SET tax_percent=%s, updated_at=NOW()
            WHERE id=1
        """, (tax_percent,))

        db.commit()
        cursor.close()
        db.close()

        return jsonify(success=True, message="Tax updated successfully!")
    except Exception as e:
        return jsonify(success=False, message=str(e))



# ===================================
# customer management 
# ===================================

@admin_bp.route("/customers")
def customers():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    data_query = "SELECT id, name, email, phone_number, city, state, active_status, profile_pic FROM customers"
    cursor.execute(data_query)
    customer_list = cursor.fetchall()

    cursor.close()
    db.close()

    return render_template(
        "admin/customers.html",
        customer_list=customer_list,
        active_page="dashboard"
    )
    
# ===============================
# Search Code for Customer's list
# ===============================
@admin_bp.route("/customers/search")
def customers_search():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    search_query = request.args.get('search', '')

    data_query = "SELECT id, name, email, phone_number, city, state, active_status, profile_pic FROM customers"
    params = []

    if search_query:
        # If there's a search query, filter the results
        search_term = f"%{search_query}%"
        data_query += " WHERE name LIKE %s OR email LIKE %s OR phone_number LIKE %s"
        params.extend([search_term, search_term, search_term])
    
    data_query += " ORDER BY name ASC" # Order by name
    
    cursor.execute(data_query, tuple(params))
    customer_list = cursor.fetchall()

    cursor.close()
    db.close()

    # Render ONLY the list of customers using a partial template
    return render_template(
        "admin/_customer_list.html", 
        customer_list=customer_list
    )
    
    
# ====================================
# Code  to update status of customers
# ====================================
@admin_bp.route("/update_customer_status", methods=["POST"])
def update_customer_status():
    data = request.get_json()
    customer_id = data.get("customer_id")
    new_status = data.get("status")

    conn = get_db_connection()
    cursor = conn.cursor()

    # First check the current status
    cursor.execute("SELECT active_status FROM customers WHERE id = %s", (customer_id,))
    current_status = cursor.fetchone()

    if not current_status:
        cursor.close()
        conn.close()
        return jsonify({"success": False, "message": "Customer not found"}), 404

    if current_status[0] == 2:  # if status is 2 → do not update
        cursor.close()
        conn.close()
        return jsonify({"success": False, "message": "Status locked, cannot update"}), 400

    # Otherwise update
    cursor.execute(
        "UPDATE customers SET active_status = %s WHERE id = %s",
        (new_status, customer_id)
    )
    conn.commit()
    cursor.close()
    conn.close()

    return jsonify({"success": True, "new_status": new_status})


# ===========================
# customer details
# ===========================

@admin_bp.route("/customer_details/<int:customer_id>")
def customer_details(customer_id):
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    # 1. Get the specific customer's details
    cursor.execute("SELECT * FROM customers WHERE id = %s", (customer_id,))
    customer = cursor.fetchone()
    if not customer:
        # Handle case where customer is not found
        return "Customer not found", 404

    # 2. Get the customer's order stats using conditional aggregation
    stats_query = """
        SELECT
            COUNT(*) AS total_orders,
            COUNT(CASE WHEN status = 'Delivered' THEN 1 END) AS delivered_orders,
            COUNT(CASE WHEN status = 'Cancelled' THEN 1 END) AS cancelled_orders
        FROM orders
        WHERE customer_id = %s;
    """
    cursor.execute(stats_query, (customer_id,))
    order_stats = cursor.fetchone()

    # 3. Get the list of all orders for this customer
    orders_query = """
        SELECT o.*, op.total_price AS amount
        FROM orders o
        LEFT JOIN order_pricing op ON o.id = op.order_id
        WHERE o.customer_id = %s
        ORDER BY o.created_at DESC;
    """
    cursor.execute(orders_query, (customer_id,))
    order_list = cursor.fetchall()
    
    cursor.close()
    db.close()

    return render_template(
        "admin/customer_details.html",
        customer=customer,
        stats=order_stats,
        orders=order_list,
        active_page="dashboard"
    )