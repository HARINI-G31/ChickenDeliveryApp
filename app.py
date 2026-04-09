from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from datetime import datetime
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'your-secret-key-change-this-in-production')

# Twilio WhatsApp configuration
# Get these from: https://console.twilio.com/
TWILIO_ACCOUNT_SID = os.getenv('TWILIO_ACCOUNT_SID')  # Replace with your Twilio Account SID in .env
TWILIO_AUTH_TOKEN = os.getenv('TWILIO_AUTH_TOKEN')  # Replace with your Twilio Auth Token in .env
TWILIO_WHATSAPP_FROM = os.getenv('TWILIO_WHATSAPP_FROM', 'whatsapp:+14155238886')  # Twilio sandbox number
SHOP_OWNER_WHATSAPP = os.getenv('SHOP_OWNER_WHATSAPP')  # Replace with your dad's WhatsApp number in .env

# Database initialization
def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    
    # Orders table
    c.execute('''CREATE TABLE IF NOT EXISTS orders
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  customer_name TEXT NOT NULL,
                  phone TEXT NOT NULL,
                  village TEXT NOT NULL,
                  address TEXT NOT NULL,
                  chicken_type TEXT NOT NULL,
                  quantity REAL NOT NULL,
                  price_per_kg REAL NOT NULL,
                  total_price REAL NOT NULL,
                  payment_method TEXT NOT NULL,
                  status TEXT DEFAULT 'Pending',
                  order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Admin credentials table
    c.execute('''CREATE TABLE IF NOT EXISTS admin
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE NOT NULL,
                  password TEXT NOT NULL)''')
    
    # Chicken prices table
    c.execute('''CREATE TABLE IF NOT EXISTS prices
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  chicken_type TEXT UNIQUE,
                  price REAL)''')
    
    # Insert default prices if not exists
    for chicken, price in [('broiler', 180), ('country', 250), ('skinless', 200)]:
        c.execute('INSERT OR IGNORE INTO prices (chicken_type, price) VALUES (?, ?)',
                 (chicken, price))
    
    # Check if admin exists, if not create default admin
    c.execute('SELECT * FROM admin WHERE username=?', ('admin',))
    if not c.fetchone():
        default_admin_password = os.getenv('ADMIN_DEFAULT_PASSWORD', 'admin123')
        c.execute('INSERT INTO admin (username, password) VALUES (?, ?)',
                 ('admin', default_admin_password))  # Use password from .env or default
    
    conn.commit()
    conn.close()

# Initialize database on startup
init_db()

CHICKEN_NAMES = {
    'broiler': 'Broiler Chicken',
    'country': 'Country Chicken',
    'skinless': 'Skinless Chicken'
}

# Function to get prices from database
def get_prices():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute('SELECT chicken_type, price FROM prices')
    data = dict(c.fetchall())
    conn.close()
    return data

# Function to send WhatsApp message
def send_whatsapp_message(message):
    try:
        from twilio.rest import Client
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        client.messages.create(
            body=message,
            from_=TWILIO_WHATSAPP_FROM,
            to=SHOP_OWNER_WHATSAPP
        )
        return True
    except Exception as e:
        print(f"WhatsApp message failed: {e}")
        return False

# Home page
@app.route('/')
def home():
    villages = ['Pattiveeranpatti', 'Ayyampalayam', 'Vadipatti']
    return render_template('home.html', villages=villages)

# Menu page
@app.route('/menu')
def menu():
    prices = get_prices()
    return render_template('menu.html', prices=prices, names=CHICKEN_NAMES)

# Order page
@app.route('/order', methods=['GET', 'POST'])
def order():
    if request.method == 'POST':
        chicken_type = request.form.get('chicken_type')
        session['chicken_type'] = chicken_type
        return redirect(url_for('order'))
    
    chicken_type = session.get('chicken_type', 'broiler')
    prices = get_prices()
    return render_template('order.html', 
                         chicken_type=chicken_type,
                         price=prices.get(chicken_type, 180),
                         name=CHICKEN_NAMES.get(chicken_type, 'Broiler Chicken'))

# Address page
@app.route('/address', methods=['GET', 'POST'])
def address():
    if request.method == 'POST':
        quantity = float(request.form.get('quantity', 1))
        chicken_type = session.get('chicken_type', 'broiler')
        prices = get_prices()
        price_per_kg = prices.get(chicken_type, 180)
        total_price = quantity * price_per_kg
        
        session['quantity'] = quantity
        session['total_price'] = total_price
        
        villages = ['Village 1', 'Village 2', 'Village 3']
        return render_template('address.html', 
                             quantity=quantity,
                             chicken_type=chicken_type,
                             chicken_name=CHICKEN_NAMES.get(chicken_type, 'Broiler Chicken'),
                             price_per_kg=price_per_kg,
                             total_price=total_price,
                             villages=villages)
    
    return redirect(url_for('order'))

# Confirm/Place Order
@app.route('/confirm', methods=['GET', 'POST'])
def confirm():
    if request.method == 'POST':
        customer_name = request.form.get('customer_name')
        phone = request.form.get('phone')
        village = request.form.get('village')
        address = request.form.get('address')
        payment_method = request.form.get('payment_method')
        
        chicken_type = session.get('chicken_type', 'broiler')
        quantity = session.get('quantity', 1)
        total_price = session.get('total_price', 0)
        prices = get_prices()
        price_per_kg = prices.get(chicken_type, 180)
        
        # Save order to database
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute('''INSERT INTO orders 
                    (customer_name, phone, village, address, chicken_type, quantity, 
                     price_per_kg, total_price, payment_method, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                 (customer_name, phone, village, address, chicken_type, quantity,
                  price_per_kg, total_price, payment_method, 'Pending'))
        conn.commit()
        order_id = c.lastrowid
        conn.close()
        
        # Send WhatsApp notification to shop owner
        order_message = f"""🐔 NEW CHICKEN ORDER 🐔

Order ID: #{order_id}
Customer: {customer_name}
Phone: {phone}
Village: {village}
Address: {address}

Chicken: {CHICKEN_NAMES[chicken_type]}
Quantity: {quantity} kg
Price/kg: ₹{price_per_kg}
Total: ₹{total_price}

Payment: {payment_method}
Status: Pending

📞 Please prepare and deliver soon!"""
        
        send_whatsapp_message(order_message)
        
        # Store order details in session for confirmation page
        session['order_id'] = order_id
        session['customer_name'] = customer_name
        session['phone'] = phone
        
        # Clear order data from session
        session.pop('chicken_type', None)
        session.pop('quantity', None)
        session.pop('total_price', None)
        
        return redirect(url_for('confirm'))
    
    # GET request - show confirmation
    order_id = session.get('order_id')
    customer_name = session.get('customer_name', 'Customer')
    
    # Clear confirmation data
    session.pop('order_id', None)
    session.pop('customer_name', None)
    session.pop('phone', None)
    
    return render_template('confirm.html', order_id=order_id, customer_name=customer_name)

# Admin Login
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute('SELECT * FROM admin WHERE username=? AND password=?', 
                 (username, password))
        admin = c.fetchone()
        conn.close()
        
        if admin:
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid username or password', 'error')
    
    return render_template('admin_login.html')

# Admin Dashboard
@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute('''SELECT * FROM orders ORDER BY order_date DESC''')
    orders = c.fetchall()
    conn.close()
    
    # Format orders for display
    order_list = []
    for order in orders:
        order_list.append({
            'id': order[0],
            'customer_name': order[1],
            'phone': order[2],
            'village': order[3],
            'address': order[4],
            'chicken_type': CHICKEN_NAMES.get(order[5], order[5]),
            'quantity': order[6],
            'price_per_kg': order[7],
            'total_price': order[8],
            'payment_method': order[9],
            'status': order[10],
            'order_date': order[11]
        })
    
    return render_template('admin_dashboard.html', orders=order_list, names=CHICKEN_NAMES)

# Update Order Status
@app.route('/admin/update_status', methods=['POST'])
def update_status():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    order_id = request.form.get('order_id')
    new_status = request.form.get('status')
    
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute('UPDATE orders SET status=? WHERE id=?', (new_status, order_id))
    conn.commit()
    conn.close()
    
    flash('Order status updated successfully', 'success')
    return redirect(url_for('admin_dashboard'))

# Admin Price Management
@app.route('/admin/prices', methods=['GET', 'POST'])
def admin_prices():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    
    if request.method == 'POST':
        # Update prices
        for chicken in CHICKEN_NAMES.keys():
            new_price = float(request.form.get(chicken))
            c.execute('UPDATE prices SET price=? WHERE chicken_type=?',
                     (new_price, chicken))
        conn.commit()
        flash('Prices updated successfully!', 'success')
    
    # Get current prices
    c.execute('SELECT chicken_type, price FROM prices ORDER BY chicken_type')
    prices_data = c.fetchall()
    conn.close()
    
    # Convert to dictionary
    prices = dict(prices_data)
    
    return render_template('admin_prices.html', prices=prices, names=CHICKEN_NAMES)

# Admin Logout
@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    flash('Logged out successfully', 'success')
    return redirect(url_for('admin_login'))

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)

