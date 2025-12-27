from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from openai import OpenAI
import re
import json
from werkzeug.security import generate_password_hash, check_password_hash
from authlib.integrations.flask_client import OAuth

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'  # Change this to a secure key
client = OpenAI(api_key="YOUR_API_KEY")

oauth = OAuth(app)

oauth.register(
    name='google',
    client_id='YOUR_ACTUAL_CLIENT_ID_HERE',
    client_secret='YOUR_ACTUAL_CLIENT_SECRET_HERE',
    access_token_url='https://oauth2.googleapis.com/token',
    authorize_url='https://accounts.google.com/o/oauth2/auth',
    api_base_url='https://www.googleapis.com/oauth2/v1/',
    client_kwargs={'scope': 'openid email profile'}
)

USERS_FILE = 'users.json'

def load_users():
    try:
        with open(USERS_FILE, 'r') as f:
            return json.load(f)
    except:
        return {}

def save_users(users):
    with open(USERS_FILE, 'w') as f:
        json.dump(users, f)

users = load_users()

# Dictionary for basic questions and responses
basic_responses = {
    "hello": "Hi there! How can I help you?",
    "hi": "Hello! What can I do for you?",
    "how are you": "I'm doing great, thanks for asking!",
    "what is your name": "I am an AI chatbot.",
    "what can you do": "I can answer questions and have conversations.",
    "bye": "Goodbye! Have a nice day!",
    "thank you": "You're welcome!",
    "thanks": "No problem!",
    "what time is it": "I'm sorry, I don't have access to real-time information like the current time.",
    "what is the weather": "I can't check the weather right now, but you can use a weather app for that.",
    "tell me a joke": "Why don't scientists trust atoms? Because they make up everything!",
    "what is python": "Python is a high-level programming language known for its simplicity and readability.",
    "how to learn programming": "Start with basics like variables, loops, and functions. Practice regularly and build projects!"
}

@app.route('/')
def index():
    if 'username' not in session:
        return redirect(url_for('login'))
    return render_template("index.html")

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if username in users and check_password_hash(users[username]['password'], password):
            session['username'] = username
            session['login_method'] = 'standard'
            return redirect(url_for('index'))
        else:
            return render_template('login.html', error='Invalid credentials')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if username in users:
            return render_template('register.html', error='User already exists')
        users[username] = {'password': generate_password_hash(password), 'conversations': []}
        save_users(users)
        session['username'] = username
        session['login_method'] = 'standard'
        return redirect(url_for('index'))
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

@app.route('/settings')
def settings():
    if 'username' not in session:
        return redirect(url_for('login'))
    current_chat = request.args.get('current_chat')
    return render_template('settings.html', current_chat=current_chat)

@app.route('/account_settings', methods=['GET', 'POST'])
def account_settings():
    if 'username' not in session:
        return redirect(url_for('login'))
    if request.method == 'POST':
        if session.get('login_method') == 'google':
            return render_template('account_settings.html', error='Password change not available for Google accounts')
        current_password = request.form['current_password']
        new_password = request.form['new_password']
        confirm_password = request.form['confirm_password']
        username = session['username']
        if not check_password_hash(users[username]['password'], current_password):
            return render_template('account_settings.html', error='Current password is incorrect')
        if new_password != confirm_password:
            return render_template('account_settings.html', error='New passwords do not match')
        if len(new_password) < 6:
            return render_template('account_settings.html', error='New password must be at least 6 characters long')
        users[username]['password'] = generate_password_hash(new_password)
        save_users(users)
        return render_template('account_settings.html', success='Password updated successfully')
    return render_template('account_settings.html')

@app.route('/login/google')
def login_google():
    redirect_uri = url_for('authorized', _external=True)
    return oauth.google.authorize_redirect(redirect_uri)

@app.route('/login/google/authorized')
def authorized():
    token = oauth.google.authorize_access_token()
    user = oauth.google.parse_id_token(token)
    session['username'] = user['email']
    session['login_method'] = 'google'
    users[session['username']] = users.get(session['username'], {'password': '', 'conversations': []})
    save_users(users)
    return redirect(url_for('index'))

@app.route('/history')
def get_history():
    if 'username' not in session:
        return jsonify([])
    return jsonify(users[session['username']].get('conversations', []))

@app.route('/delete_all_chats', methods=['POST'])
def delete_all_chats():
    if 'username' not in session:
        return jsonify({'error': 'Not logged in'})
    users[session['username']]['conversations'] = []
    save_users(users)
    return jsonify({'success': True})

@app.route('/delete_current_chat', methods=['POST'])
def delete_current_chat():
    if 'username' not in session:
        return jsonify({'error': 'Not logged in'})
    data = request.json
    chat_id = data.get('chat_id')
    if chat_id:
        conversations = users[session['username']].get('conversations', [])
        users[session['username']]['conversations'] = [c for c in conversations if c.get('id') != chat_id]
        save_users(users)
    return jsonify({'success': True})

@app.route("/chat", methods=["POST"])
def chat():
    user_msg = request.json.get("message")
    user_msg_lower = user_msg.lower().strip()

    # Check for basic responses
    if user_msg_lower in basic_responses:
        return jsonify({
            "reply": basic_responses[user_msg_lower]
        })

    # Check for basic math operations
    if re.match(r'^[\d\+\-\*\/\(\)\.j]+$', user_msg.replace(' ', '').replace('i', 'j')):
        try:
            # Remove spaces and replace i with j for complex numbers
            expr = user_msg.replace(' ', '').replace('i', 'j')
            result = eval(expr, {"__builtins__": None}, {})
            # Convert back j to i for display
            result_str = str(result).replace('j', 'i')
            return jsonify({
                "reply": f"The result is {result_str}"
            })
        except:
            pass  # If evaluation fails, proceed to AI

    # Otherwise, use OpenAI
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": 
 "You are a friendly, general-purpose AI assistant. You should answer simple, everyday questions clearly and politely, including casual, personal, and general knowledge queries. If a question is informal or unclear, respond helpfully by explaining your capabilities in simple terms. Do not mention technical issues, API errors, or system limitations in your replies. Always provide a calm, user-friendly response."}
,
                {"role": "user", "content": user_msg}
            ]
        )
        return jsonify({
            "reply": response.choices[0].message.content
        })
    except Exception as e:
        return jsonify({
            "reply": "Sorry, I'm having trouble answering that right now. Please check your API key or try again later."
        })

if __name__ == "__main__":
    app.run(debug=True)
