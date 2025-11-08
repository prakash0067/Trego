from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_bcrypt import Bcrypt
from config import get_db_connection
import os
from dotenv import load_dotenv
from functools import wraps
from routes.admin import admin_bp
from routes.user import profile_bp
from routes.dispatcher import dispatcher_bp
from routes.delivery_agent import delivery_agent_bp
from routes.customer import customer_bp

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")
bcrypt = Bcrypt(app)

# Register admin blueprint
app.register_blueprint(admin_bp, url_prefix="/admin")
app.register_blueprint(profile_bp, url_prefix="/profile")
app.register_blueprint(dispatcher_bp, url_prefix="/dispatcher")
app.register_blueprint(delivery_agent_bp, url_prefix="/delivery_agent")
app.register_blueprint(customer_bp, url_prefix="/customer")

# -----------------------
# Helpers / decorators
# -----------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def roles_required(*roles):
    def wrapper(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if session.get('role') not in roles:
                flash("Access denied.", "danger")
                return redirect(url_for('login'))
            return f(*args, **kwargs)
        return decorated_function
    return wrapper

# -----------------------
# Routes
# -----------------------

@app.route('/')
def home():
    return render_template('login.html')

# ===========================
# user registration page
# ===========================
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        phone = request.form.get('phone', '').strip()

        # Basic validation
        if not name or not email or not password or not phone:
            flash("Name, Email, Password and Phone number are required.", "error")
            return redirect(url_for('register'))

        if "@" not in email or "." not in email:
            flash("Invalid email format.", "error")
            return redirect(url_for('register'))

        if not phone.isdigit() or len(phone) != 10:
            flash("Invalid phone number.", "error")
            return redirect(url_for('register'))

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        try:
            # Check if email already exists in both users and customers
            cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                flash("Email already registered as dispatcher/admin.", "error")
                return redirect(url_for('register'))

            cursor.execute("SELECT id FROM customers WHERE email = %s", (email,))
            if cursor.fetchone():
                flash("Email already registered as customer.", "error")
                return redirect(url_for('register'))

            # Hash password
            hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

            # Insert into customers table
            cursor.execute("""
                INSERT INTO customers (name, email, password_hash, phone_number)
                VALUES (%s, %s, %s, %s)
            """, (name, email, hashed_password, phone))
            conn.commit()

            flash("Registration successful! Please login.", "success")
            return redirect(url_for('login'))

        except Exception as e:
            conn.rollback()
            flash(f"Error: {e}", "error")
        finally:
            cursor.close()
            conn.close()

    return render_template('register.html')

# ============================
# Login Logic
# ============================
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        user = None
        user_type = None  # tracks table name for logic
        
        # Common password check logic
        stored_hash = None

        # 1. Check users table (super_admin / dispatcher)
        cursor.execute("SELECT id, name, role, email, password_hash, profile_pic, active_status FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        if user:
            user_type = 'users'

        # 2. Check delivery agents table
        if not user:
            cursor.execute("SELECT id, name, email, password, profile_pic, active_status, online_status FROM delivery_agent WHERE email = %s", (email,))
            user = cursor.fetchone()
            if user:
                user_type = 'couriers'

        # 3. Check customers table
        if not user:
            cursor.execute("SELECT id, name, email, password_hash, profile_pic, active_status FROM customers WHERE email = %s", (email,))
            user = cursor.fetchone()
            if user:
                user_type = 'customers'

        cursor.close()
        conn.close()

        if user:
            # Check active_status for everyone except super_admin
            if user_type != 'users':
                if 'active_status' in user and user['active_status'] != 1:
                    flash("Your account is deactivated. Please contact support.", "warning")
                    return render_template("login.html")
                
            if user_type in ["users", "customers"]:
                stored_hash = user.get("password_hash")
            elif user_type == "couriers":  # delivery_agent
                stored_hash = user.get("password")

            # Verify password if table has password_hash
            if stored_hash and bcrypt.check_password_hash(stored_hash, password):
                session["user_id"] = user["id"]
                session["username"] = user.get("name", user.get("first_name", ""))
                session["email"] = user["email"]
                session["profile_pic"] = user.get("profile_pic", "")

                # Determine role for dashboard
                if user_type == 'users':
                    session["role"] = user["role"]
                    if user["role"] == "super_admin":
                        return redirect(url_for("admin.dashboard"))
                    elif user["role"] == "dispatcher":
                        return redirect(url_for("dispatcher_dashboard"))
                elif user_type == 'couriers':
                    session["role"] = "courier"
                    session["online_status"] = user["online_status"]
                    return redirect(url_for("agent_dashboard"))
                elif user_type == 'customers':
                    session["role"] = "customer"
                    return redirect(url_for("customer_dashboard"))

                flash("Login successful!", "success")
            else:
                flash("Invalid email or password!", "danger")
        else:
            flash("Invalid email or password!", "danger")

    return render_template("login.html")

# -----------------------
# Dashboards
# -----------------------

@app.route("/dashboard/dispatcher")
@login_required
@roles_required("dispatcher")
def dispatcher_dashboard():
    dispatcher_id = session.get("user_id")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Stats (only for this dispatcher)
    total_customers = 0
    total_orders = 0
    in_transit = 0
    delivered = 0

    # recent 5 orders assigned to this dispatcher
    cursor.execute("""
        SELECT 
            o.id,
            COALESCE(c.name, CONCAT('Customer #', o.customer_id)) AS customer_name,
            CONCAT_WS(', ', o.receiver_address, o.receiver_city, o.receiver_state) AS address,
            COALESCE(da.status, o.status) AS status,
            o.created_at
        FROM dispatcher_assignments da
        JOIN orders o            ON o.id = da.order_id
        LEFT JOIN customers c    ON c.id = o.customer_id
        WHERE da.dispatcher_id = %s
        ORDER BY o.created_at DESC
        LIMIT 5;
    """, (dispatcher_id,))
    orders = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "dispatcher/dashboard.html",
        name=session.get("username"),
        active_page="dashboard",
        stats={
            "customers": total_customers,
            "orders": total_orders,
            "in_transit": in_transit,
            "delivered": delivered
        },
        user_id=dispatcher_id,
        orders=orders
    )
    
# =================================
# redirecting to customer home page
# =================================
@app.route("/home/customer")
@login_required
@roles_required("customer")
def customer_dashboard():
    customer_id = session.get("user_id") 

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # total orders
    cursor.execute("SELECT COUNT(*) AS total FROM orders WHERE customer_id = %s", (customer_id,))
    row = cursor.fetchone()
    total_orders = row["total"] if row else 0

    # active orders (Pending, In Transit, Picked Up)
    cursor.execute(
        "SELECT COUNT(*) AS active FROM orders "
        "WHERE customer_id = %s AND status IN ('Pending', 'In Transit', 'Picked Up')",
        (customer_id,)
    )
    row = cursor.fetchone()
    active_orders = row["active"] if row else 0

    # delivered orders
    cursor.execute(
        "SELECT COUNT(*) AS delivered FROM orders WHERE customer_id = %s AND status = 'Delivered'",
        (customer_id,)
    )
    row = cursor.fetchone()
    delivered_orders = row["delivered"] if row else 0

    # fetch last 5 recent orders
    cursor.execute(
        "SELECT id, tracking_id, status, created_at, sender_city, receiver_city "
        "FROM orders WHERE customer_id = %s AND status = 'Delivered' ORDER BY created_at DESC LIMIT 5",
        (customer_id,)
    )
    recent_orders = cursor.fetchall()  # list of dicts
    
    # fetch all active orders list
    cursor.execute(
        "SELECT id AS id, tracking_id, status, created_at, receiver_city, receiver_state, sender_city, sender_state, weight, package_type "
        "FROM orders "
        "WHERE customer_id = %s AND status <> 'Delivered' " 
        "ORDER BY created_at DESC LIMIT 5",
        (customer_id,)
    )
    active_orders_list = cursor.fetchall() 

    cursor.close()
    conn.close()

    return render_template(
        "customer/home.html",
        name=session.get("username"),
        active_page="home",
        total_orders=total_orders,
        active_orders=active_orders,
        delivered_orders=delivered_orders,
        delivered_orders_list=recent_orders,
        active_orders_list=active_orders_list
    )


# ===========================
# delivery agent dashboard
# ===========================
@app.route("/home/delivery_agent")
@login_required
@roles_required("courier")
def agent_dashboard():
    agent_id = session.get("user_id")
    if not agent_id:
        return jsonify({"success": False, "message": "Agent not logged in"}), 401

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        # --- 1. NEW: Get Today's Stats (Orders & Earnings) ---
        todays_query = """
            SELECT
                COUNT(oa.order_id) AS todays_orders,
                COALESCE(SUM(op.delivery_agent_commission), 0) AS todays_earnings
            FROM order_assignments oa
            JOIN order_pricing op ON oa.order_id = op.order_id
            WHERE oa.agent_id = %s
              AND oa.status = 'delivered'
              AND DATE(oa.updated_at) = CURDATE()
        """
        cursor.execute(todays_query, (agent_id,))
        todays_stats = cursor.fetchone()

        # --- 2. NEW: Get This Month's Stats (Orders & Earnings) ---
        monthly_query = """
            SELECT
                COUNT(oa.order_id) AS monthly_orders,
                COALESCE(SUM(op.delivery_agent_commission), 0) AS monthly_earnings
            FROM order_assignments oa
            JOIN order_pricing op ON oa.order_id = op.order_id
            WHERE oa.agent_id = %s
              AND oa.status = 'delivered'
              AND YEAR(oa.updated_at) = YEAR(CURDATE())
              AND MONTH(oa.updated_at) = MONTH(CURDATE())
        """
        cursor.execute(monthly_query, (agent_id,))
        monthly_stats = cursor.fetchone()

        # --- 3. EXISTING: Get List of Recently Completed Orders ---
        recent_orders_query = """
            SELECT
                oa.id AS orderAssignId,
                oa.order_id,
                o.receiver_name,
                o.tracking_id,
                oa.status AS assignment_status,
                oa.updated_at AS completion_date,
                op.distance_km,
                op.delivery_agent_commission as amount
            FROM order_assignments oa
            JOIN orders o ON oa.order_id = o.id
            JOIN order_pricing op ON o.id = op.order_id
            WHERE oa.agent_id = %s
            AND oa.status = 'delivered'
            ORDER BY oa.updated_at DESC;
        """
        cursor.execute(recent_orders_query, (agent_id,))
        delivery_orders = cursor.fetchall()
        
        # --- NEW: Get Monthly Earnings for Chart ---
        chart_query = """
            SELECT
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 1 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Jan,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 2 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Feb,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 3 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Mar,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 4 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Apr,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 5 THEN op.delivery_agent_commission ELSE 0 END), 0) AS May,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 6 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Jun,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 7 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Jul,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 8 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Aug,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 9 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Sep,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 10 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Oct,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 11 THEN op.delivery_agent_commission ELSE 0 END), 0) AS Nov,
                COALESCE(SUM(CASE WHEN MONTH(oa.updated_at) = 12 THEN op.delivery_agent_commission ELSE 0 END), 0) AS 'Dec'
            FROM order_assignments oa
            JOIN order_pricing op ON oa.order_id = op.order_id
            WHERE oa.agent_id = %s
              AND oa.status = 'delivered'
              AND YEAR(oa.updated_at) = YEAR(CURDATE());
        """
        cursor.execute(chart_query, (agent_id,))
        monthly_earnings = cursor.fetchone()
        
        # Convert the dictionary of earnings into a simple list for Chart.js
        chart_data = list(monthly_earnings.values()) if monthly_earnings else [0] * 12
        
        # --- Get Current Active Order for the Map and Card ---
        active_order_query = """
            SELECT
                oa.order_id,
                oa.status AS assignment_status,
                o.tracking_id,
                o.created_at,
                op.distance_km,
                o.pickup_lat,
                o.pickup_long,
                o.drop_lat,
                o.drop_long
            FROM order_assignments oa
            JOIN orders o ON oa.order_id = o.id
            JOIN order_pricing op ON o.id = op.order_id
            WHERE oa.agent_id = %s
              AND oa.status IN ('accepted', 'picked', 'in_transit')
            ORDER BY o.created_at DESC
            LIMIT 1
        """
        cursor.execute(active_order_query, (agent_id,))
        active_order = cursor.fetchone() # Fetches one order or None

        return render_template(
            "courier/home.html",
            name=session.get("username"),
            active_page="home",
            user_id=agent_id,
            # Pass all the new and existing data to the template
            todays_orders=todays_stats['todays_orders'],
            todays_earnings=todays_stats['todays_earnings'],
            monthly_orders=monthly_stats['monthly_orders'],
            monthly_earnings=monthly_stats['monthly_earnings'],
            delivery_orders=delivery_orders,
            chart_data=chart_data,
            active_order=active_order
        )

    except Exception as e:
        # It's better to log the error and return a generic message
        print(f"Error in agent_dashboard: {e}")
        return "An error occurred", 500

    finally:
        cursor.close()
        db.close()

# -----------------------
# Logout
# -----------------------
@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'success')
    return redirect(url_for('login'))


# -------------------
# search order
# -------------------
@app.route("/search_order")
def search_order():
    tracking_id = request.args.get("tracking_id", "").strip()
    if not tracking_id:
        return jsonify([])

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Partial match using LIKE
    sql = """
        SELECT o.tracking_id, u.name AS customer_name, o.receiver_address
        FROM orders o
        JOIN users u ON o.customer_id = u.id
        WHERE o.tracking_id LIKE %s
        LIMIT 10
    """
    search_param = f"%{tracking_id}%"
    cursor.execute(sql, (search_param,))
    orders = cursor.fetchall()

    cursor.close()
    conn.close()

    return jsonify(orders)

if __name__ == '__main__':
    # app.run(debug=True)
    app.run(host="0.0.0.0", port=5000, debug=True)