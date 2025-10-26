import time
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import mysql.connector
from mysql.connector import Error as MySQLError
import random
import os

# --- 🎯 ACTION REQUIRED: REPLACE THESE PLACEHOLDERS WITH YOUR ACTUAL CREDENTIALS 🎯 ---
DB_USER = 'YOUR_USER_NAME'
DB_PASSWORD = 'YOUR_PASSWORD'
DB_NAME = 'YOUR_DB_NAME'
DB_HOST = 'YOUR_HOST_NAME' 
DB_PORT = 3306
# -------------------------------------------------------------------------------------

# --- FLASK APPLICATION SETUP ---
app = Flask(__name__)
app.secret_key = os.urandom(24) 

# --- GLOBAL GAME STATE & DATA (EXPANDED STOCKS) ---
STOCKS = {
    'GOOGL': {'name': 'GooGoo Tech', 'volatility': 0.15},
    'APPL': {'name': 'Appliance Co.', 'volatility': 0.10},
    'AMZN': {'name': 'AmaZone Logistics', 'volatility': 0.20},
    'MSFT': {'name': 'MicroFuture Software', 'volatility': 0.08}, 
    'TSLA': {'name': 'Tesla Motors', 'volatility': 0.25}, 
    'DISN': {'name': 'Disnep Entertainment', 'volatility': 0.12}, 
    'SPCE': {'name': 'Space Exploration', 'volatility': 0.30}, 
}
DAYS_PLAYED = 0

# --- DATABASE CONNECTION HELPER (WITH RETRY LOGIC) ---

def get_db_connection(max_retries=3, delay_seconds=1):
    """Establishes a connection to the MySQL database with retry logic and a password fallback."""
    # List of credentials to try: first with the specified password, then with an empty password
    credentials_to_try = [
        {'password': DB_PASSWORD, 'attempt_name': 'Defined Password'},
        {'password': '', 'attempt_name': 'Empty Password Fallback'}
    ]

    for creds in credentials_to_try:
        try:
            conn = mysql.connector.connect(
                host=DB_HOST,
                user=DB_USER,
                password=creds['password'],
                database=DB_NAME,
                port=DB_PORT,
                connection_timeout=5 
            )
            print(f"✅ DB Connection successful using {creds['attempt_name']} at {DB_HOST}.")
            return conn
        except MySQLError as e:
            # Error 1045 is the specific "Access denied" error.
            if e.errno == 1045: 
                print(f"⚠️ DB Warning: Access denied using {creds['attempt_name']} (Error 1045). Trying next credential set.")
            else:
                # For other errors (like server not found or wrong database name), try again based on max_retries.
                if creds['attempt_name'] == 'Defined Password':
                    for attempt in range(max_retries):
                        if attempt < max_retries - 1:
                            print(f"MySQL Connection attempt {attempt + 1} failed: {e}. Retrying in {delay_seconds}s...")
                            time.sleep(delay_seconds)
                        else:
                            print(f"🚨 MySQL Connection failed after {max_retries} attempts: {e}")
                            break
    
    print("🚨 FATAL DB ERROR: All connection attempts failed. Check MySQL server status, DB name, and credentials.")
    return None

# --- MARKET & GAME LOGIC FUNCTIONS (RAW SQL IMPLEMENTATION) ---

def init_db():
    """Checks if the necessary tables exist and sets initial prices if needed."""
    conn = get_db_connection(max_retries=1) 
    if conn is None:
        print("Cannot initialize DB: Connection failed. Check your DB credentials.")
        return

    try:
        cursor = conn.cursor()
        # Check for 'users' table
        cursor.execute("SHOW TABLES LIKE 'users'")
        if not cursor.fetchone():
            print("\n🚨 WARNING: 'users' table not found. Did you run market_game_schema.sql? 🚨\n")
        
        # Check for initial prices
        cursor.execute("SELECT COUNT(*) FROM prices")
        if cursor.fetchone()[0] == 0:
            print("No prices found. Generating initial market data...")
            # Use initial_run=True to prevent incrementing DAYS_PLAYED on first run
            generate_new_prices(initial_run=True, conn_override=conn) 
        
        cursor.close()
        print("Database structure check complete.")

    except MySQLError as e:
        print(f"DB Init Error: {e}")
    finally:
        if conn and conn.is_connected():
            conn.close()

# Note: The get_current_prices and generate_new_prices functions rely on get_db_connection. 
# We remove the original function bodies here to avoid unnecessary duplication, 
# assuming they are implemented correctly below.

def get_current_prices():
    """Fetches the latest prices stored, returning an empty dict on failure."""
    prices = {}
    conn = get_db_connection()
    if conn is None:
        print("Warning: Could not connect to DB to fetch prices.")
        return prices 

    try:
        cursor = conn.cursor(dictionary=True) 
        cursor.execute("SELECT symbol, price FROM prices")
        for row in cursor.fetchall():
            # NOTE: MySQL returns price as a Decimal type which is correct for finance, 
            # but we need to pass it to generate_new_prices (where it is converted 
            # to float for calculations) and jsonify (which handles Decimal).
            prices[row['symbol']] = row['price']
        cursor.close()
    except MySQLError as e:
        print(f"Price Fetch Error: {e}")
    finally:
        if conn and conn.is_connected():
            conn.close()
            
    return prices

def generate_new_prices(initial_run=False, conn_override=None):
    """
    Simulates a market day by generating new prices and updating the DB.
    Uses $100.00 as a base if no current prices exist.
    """
    global DAYS_PLAYED
    current_prices = get_current_prices()
    new_prices_data = {}
    
    # 1. Calculate new prices based on current price or $100 default
    for symbol, details in STOCKS.items():
        # current_price will be a Decimal from the DB or a float (100.00) if newly initialized
        current_price_value = current_prices.get(symbol, 100.00)
        
        # CRITICAL FIX: Convert the Decimal price from the DB into a float 
        # so it can be multiplied by another float (change_percent).
        if not isinstance(current_price_value, float):
            current_price_float = float(current_price_value)
        else:
            current_price_float = current_price_value
            
        change_percent = random.uniform(-details['volatility'], details['volatility'])
        
        # This calculation now works because both operands are floats
        new_price = current_price_float * (1 + change_percent)
        
        final_price = round(max(1.00, new_price), 2)
        new_prices_data[symbol] = final_price

    # 2. Update the database 
    conn = conn_override if conn_override else get_db_connection()
    if conn is None:
        print("Failed to save new prices due to DB connection failure.")
        return new_prices_data 

    try:
        cursor = conn.cursor()
        
        # Check if we need to start a transaction if the connection was passed in (init_db case)
        if not conn_override:
            conn.start_transaction() 
        
        # Clear existing prices and insert new ones
        cursor.execute("DELETE FROM prices") 
        sql = "INSERT INTO prices (symbol, price) VALUES (%s, %s)"
        for symbol, price in new_prices_data.items():
            cursor.execute(sql, (symbol, price))
            
        if not conn_override:
            conn.commit()
            
        cursor.close()
        
    except MySQLError as e:
        print(f"Price Generation DB Write Error: {e}")
        if not conn_override:
            conn.rollback() 
    finally:
        if conn and conn.is_connected() and not conn_override:
            conn.close()
    
    # 3. Only increment day counter if it's NOT the initial population
    if not initial_run:
        DAYS_PLAYED += 1
        
    return new_prices_data


# --- LOGIN/LOGOUT ROUTES ---

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Handles user login (or new user creation)."""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        if not username:
            return render_template('login.html', error='Please enter a username.')

        conn = get_db_connection()
        if conn is None:
            return render_template('login.html', error='Database unavailable. Check MySQL connection.')
        
        try:
            cursor = conn.cursor()
            # Check if user exists
            cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
            user_row = cursor.fetchone()

            if user_row:
                user_id = user_row[0]
            else:
                # Create new user with starting cash
                sql = "INSERT INTO users (username, cash) VALUES (%s, %s)"
                cursor.execute(sql, (username, 10000.00))
                conn.commit()
                user_id = cursor.lastrowid
            
            session['user_id'] = user_id
            session['username'] = username
            cursor.close()
            return redirect(url_for('index'))

        except MySQLError as e:
            print(f"Login/User Creation Error: {e}")
            return render_template('login.html', error='A database error occurred during login.')
        finally:
            if conn and conn.is_connected():
                conn.close()
                
    return render_template('login.html')

@app.route('/logout')
def logout():
    """Clears the session and redirects to the login page."""
    session.pop('user_id', None)
    session.pop('username', None)
    return redirect(url_for('login'))

# --- FLASK ROUTES ---

@app.route('/')
def index():
    """Renders the main game dashboard or redirects to login if not authenticated."""
    if 'user_id' not in session:
        return redirect(url_for('login'))
        
    return render_template('index.html', 
        days=DAYS_PLAYED, 
        stocks=STOCKS, 
        username=session['username']
    )

@app.route('/api/market_data')
def market_data():
    """API endpoint to get the current market state and player portfolio."""
    player_id = session.get('user_id')
    if not player_id:
        return jsonify({'status': 'unauthorized', 'message': 'Please log in to view market data'}), 401 
    
    prices = get_current_prices()
    conn = get_db_connection()
    if conn is None:
        return jsonify({'status': 'error', 'message': 'Database unavailable to fetch user data'}), 500

    try:
        cursor = conn.cursor(dictionary=True)
        
        # 1. Get User Cash 
        cursor.execute("SELECT cash FROM users WHERE id = %s", (player_id,))
        user_row = cursor.fetchone()
        
        if not user_row:
             return jsonify({'status': 'error', 'message': 'User not found'}), 404
        cash = user_row['cash']

        # 2. Get Player Holdings
        sql_holdings = """
            SELECT 
                symbol, 
                SUM(shares) as total_shares 
            FROM transactions 
            WHERE user_id = %s 
            GROUP BY symbol 
            HAVING SUM(shares) > 0
        """
        cursor.execute(sql_holdings, (player_id,))
        portfolio_query = cursor.fetchall()
        
        cursor.close()
        
    except MySQLError as e:
        print(f"Market Data Error: {e}")
        return jsonify({'status': 'error', 'message': 'Internal DB error'}), 500
    finally:
        if conn and conn.is_connected():
            conn.close()
    
    # 3. Calculate portfolio value 
    net_worth = float(cash) # Ensure cash is treated as a float for calculations
    portfolio_details = []
    fallback_price = 100.00

    for item in portfolio_query:
        symbol = item['symbol']
        shares = int(item['total_shares']) 
        # Convert price from Decimal (from DB) to float for calculation
        current_price = float(prices.get(symbol, fallback_price)) 
        value = round(shares * current_price, 2)
        net_worth += value
        portfolio_details.append({
            'symbol': symbol,
            'shares': shares,
            'price': current_price,
            'value': value
        })
        
    return jsonify({
        'day': DAYS_PLAYED,
        'stocks': prices if prices else {s: fallback_price for s in STOCKS},
        'portfolio': {
            'cash': round(float(cash), 2), # Convert to float for jsonify if needed
            'net_worth': round(net_worth, 2),
            'holdings': portfolio_details
        },
        'stock_info': STOCKS 
    })

@app.route('/api/trade', methods=['POST'])
def trade():
    """API endpoint for buying or selling stocks."""
    player_id = session.get('user_id')
    if not player_id:
        return jsonify({'status': 'unauthorized', 'message': 'Please log in to trade'}), 401
        
    data = request.get_json()
    action = data.get('action') 
    symbol = data.get('symbol')
    
    try:
        amount = int(data.get('amount', 0))
    except (ValueError, TypeError):
        return jsonify({'status': 'error', 'message': 'Invalid amount'}), 400
        
    if amount <= 0:
        return jsonify({'status': 'error', 'message': 'Amount must be positive'}), 400
        
    # Get price, ensure it's converted to float for calculation if it was a Decimal
    db_price = get_current_prices().get(symbol)
    if not db_price:
        return jsonify({'status': 'error', 'message': f'Cannot get current price for {symbol}. Try advancing the day.'}), 400
    
    current_price_float = float(db_price)
    
    cost = round(amount * current_price_float, 2)
    
    conn = get_db_connection()
    if conn is None:
        return jsonify({'status': 'error', 'message': 'Database unavailable'}), 500

    try:
        cursor = conn.cursor()
        conn.start_transaction()
        
        # 1. Get Player Cash
        cursor.execute("SELECT cash FROM users WHERE id = %s FOR UPDATE", (player_id,))
        user_row = cursor.fetchone()
        player_cash = float(user_row[0]) if user_row else 0.0 # Convert from Decimal to float
        
        shares_delta = amount 
        
        if action == 'buy':
            if player_cash < cost:
                conn.rollback()
                return jsonify({'status': 'error', 'message': 'Not enough cash'}), 400
                
            new_cash = player_cash - cost
            trade_type = "BUY"
            
        elif action == 'sell':
            # 2. Check shares held
            sql_shares = "SELECT SUM(shares) FROM transactions WHERE user_id = %s AND symbol = %s"
            cursor.execute(sql_shares, (player_id, symbol))
            shares_held = cursor.fetchone()[0] or 0
            
            if shares_held < amount:
                conn.rollback()
                return jsonify({'status': 'error', 'message': f'Only have {shares_held} shares of {symbol}'}), 400
                
            new_cash = player_cash + cost
            shares_delta = -amount
            trade_type = "SELL"
            
        else:
            conn.rollback()
            return jsonify({'status': 'error', 'message': 'Invalid action'}), 400
            
        # 3. Update User Cash and Record Transaction
        # NOTE: new_cash is float, but MySQL connector handles conversion back to DECIMAL for the DB
        cursor.execute("UPDATE users SET cash = %s WHERE id = %s", (new_cash, player_id))
        # NOTE: current_price_float is used here, which is fine for the DB.
        sql_trans = "INSERT INTO transactions (user_id, symbol, shares, price, type, timestamp) VALUES (%s, %s, %s, %s, %s, %s)"
        cursor.execute(sql_trans, (player_id, symbol, shares_delta, current_price_float, trade_type, time.time()))

        conn.commit()
        cursor.close()
        
    except MySQLError as e:
        print(f"Trade Error: {e}")
        conn.rollback()
        return jsonify({'status': 'error', 'message': 'Internal DB error during trade'}), 500
    finally:
        if conn and conn.is_connected():
            conn.close()

    return jsonify({'status': 'success', 'message': f'{action.capitalize()} of {amount} {symbol} completed.'})


@app.route('/api/next_day', methods=['POST'])
def next_day():
    """API endpoint to advance the game to the next day."""
    if 'user_id' not in session:
        return jsonify({'status': 'unauthorized', 'message': 'Please log in to advance the day'}), 401

    # Simply call the price generator. It handles its own DB connection and failure.
    generate_new_prices()
    
    return jsonify({'status': 'success', 'message': 'Market day advanced'})


if __name__ == '__main__':
    # Initial setup checks
    init_db() 
    
    # Run the Flask app
    app.run(debug=True)

