import re
import hashlib
import secrets

def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 100000).hex()
    return f"pbkdf2_sha256${salt}${digest}"

def verify_password(stored_password, provided_password):
    if stored_password.startswith("pbkdf2_sha256$"):
        _, salt, digest = stored_password.split("$")
        check_digest = hashlib.pbkdf2_hmac('sha256', provided_password.encode('utf-8'), salt.encode('utf-8'), 100000).hex()
        return secrets.compare_digest(digest, check_digest)
    return stored_password == provided_password

from flask import Flask, request, jsonify
from flask_cors import CORS
import mysql.connector
import random

app = Flask(__name__)
CORS(app)

#credentials
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'mic347key',
    'database': 'DormMate'
}


def get_db_connection():
    return mysql.connector.connect(**db_config)

# 1. SIGN UP API
@app.route('/api/signup', methods=['POST'])
def signup():
    data = request.get_json()
    email = data.get('email') or data.get('username')
    password = data.get('password')

    if not email or not password:
        return jsonify({"status": "error", "message": "Missing credentials"}), 400

    # Server-side password complexity check (9+ chars, 1 uppercase, 1 special char)
    if not re.match(r"^(?=.*[A-Z])(?=.*[!@#$%^&*]).{9,}$", password):
        return jsonify({
            "status": "error",
            "message": "Password must be at least 9 characters with 1 uppercase letter and 1 special character (!@#$%^&*)."
        }), 400

    # Scramble password into a salted PBKDF2-SHA256 hash before saving
    hashed_password = hash_password(password)

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Generate a unique random 5-digit user_id
        while True:
            new_user_id = random.randint(10000, 99999)
            cursor.execute("SELECT user_id FROM student_user WHERE user_id = %s", (new_user_id,))
            if not cursor.fetchone():
                break

        query = "INSERT INTO student_user (user_id, university_id, email, password) VALUES (%s, %s, %s, %s)"
        cursor.execute(query, (new_user_id, 1, email, hashed_password))

        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({
            "status": "success",
            "message": "User registered successfully!",
            "user_id": new_user_id,
            "email": email
        }), 201

    except mysql.connector.Error as err:
        if err.errno == 1062:
            return jsonify({"status": "error", "message": "This email is already registered."}), 400
        return jsonify({"status": "error", "message": f"Database error: {err}"}), 500


# 2. LOGIN API
@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    identity = data.get('email') or data.get('username')
    password = data.get('password')

    if not identity or not password:
        return jsonify({"status": "error", "message": "Email and password are required"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = "SELECT * FROM student_user WHERE email = %s"
        cursor.execute(query, (identity,))
        user = cursor.fetchone()

        cursor.close()
        conn.close()

        if user and verify_password(user['password'], password):
            return jsonify({
                "status": "success",
                "message": "Login successful!",
                "user_id": user['user_id'],
                "email": user['email']
            }), 200
        else:
            return jsonify({"status": "error", "message": "Invalid email or password"}), 401

    except mysql.connector.Error as err:
        return jsonify({"status": "error", "message": f"Database error: {err}"}), 500


#3. SAVE PROFILE & QUESTIONNAIRE API
@app.route('/api/save_profile', methods=['POST'])
def save_profile():
    data = request.get_json()

    user_id = data.get('user_id')
    email = data.get('email') or data.get('username')

    if not user_id and not email:
        return jsonify({"status": "error", "message": "User session lost! Re-login required."}), 401

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if not user_id and email:
            cursor.execute("SELECT user_id FROM student_user WHERE email = %s", (email,))
            row = cursor.fetchone()
            if not row:
                cursor.close()
                conn.close()
                return jsonify({"status": "error", "message": "User account not found."}), 404
            user_id = row['user_id']

        # A. Update student_user table
        cursor.execute("""
            UPDATE student_user
            SET student_id = %s, full_name = %s, phone_number = %s,
                date_of_birth = %s, gender = %s, major = %s
            WHERE user_id = %s
        """, (
            data.get('student_id') or None,
            data.get('full_name'),
            data.get('phone_number') or None,
            data.get('date_of_birth') or None,
            data.get('gender') or None,
            data.get('major'),
            user_id
        ))

        # B. update profile table (with random 7-digit profile_id)
        room_pref = data.get('room_preference') or data.get('room_type')
        move_in = data.get('move_in_date') or data.get('move_in') or None
        academic_year = data.get('academic_year') or None
        about_me = data.get('about_me') or None

        cursor.execute("SELECT profile_id FROM profile WHERE user_id = %s", (user_id,))
        existing_profile = cursor.fetchone()

        if existing_profile:
            profile_id = existing_profile['profile_id']
            cursor.execute("""
                UPDATE profile
                SET room_preference = %s, academic_year = %s, move_in_date = %s, about_me = %s
                WHERE user_id = %s
            """, (room_pref, academic_year, move_in, about_me, user_id))
        else:
            while True:
                profile_id = random.randint(1000000, 9999999)
                cursor.execute("SELECT profile_id FROM profile WHERE profile_id = %s", (profile_id,))
                if not cursor.fetchone():
                    break

            cursor.execute("""
                INSERT INTO profile (profile_id, user_id, room_preference, academic_year, move_in_date, about_me)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (profile_id, user_id, room_pref, academic_year, move_in, about_me))

        # C. Insert or update questionnaire table
        cursor.execute("""
            INSERT INTO questionnaire (user_id, profile_id, age, smoker, pets, budget, cleanliness, interests, schedule, car)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                profile_id = VALUES(profile_id), age = VALUES(age), smoker = VALUES(smoker),
                pets = VALUES(pets), budget = VALUES(budget), cleanliness = VALUES(cleanliness),
                interests = VALUES(interests), schedule = VALUES(schedule), car = VALUES(car)
        """, (
            user_id,
            profile_id,
            data.get('age') or None,
            data.get('smoker'),
            data.get('pets'),
            data.get('budget') or None,
            data.get('cleanliness') or None,
            data.get('interests'),
            data.get('schedule'),
            data.get('car')
        ))

        conn.commit()
        cursor.close()
        conn.close()
        return jsonify({"status": "success", "message": "Profile compiled and saved!"}), 200

    except mysql.connector.Error as err:
        return jsonify({"status": "error", "message": f"Database error: {err}"}), 500


#4. GET PROFILE API
@app.route('/api/get_profile', methods=['GET'])
def get_profile():
    user_id = request.args.get('user_id')
    email = request.args.get('email') or request.args.get('username')

    if not user_id and not email:
        return jsonify({"status": "error", "message": "Missing user_id or email"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        base_query = """
            SELECT s.user_id, s.student_id, s.full_name, s.email, s.phone_number,
                   s.date_of_birth, s.gender, s.major,
                   p.profile_id, p.room_preference, p.academic_year, p.move_in_date, p.about_me,
                   q.age, q.smoker, q.pets, q.budget, q.cleanliness, q.interests, q.schedule, q.car
            FROM student_user s
            LEFT JOIN profile p ON s.user_id = p.user_id
            LEFT JOIN questionnaire q ON s.user_id = q.user_id
        """

        if user_id:
            cursor.execute(base_query + " WHERE s.user_id = %s", (user_id,))
        else:
            cursor.execute(base_query + " WHERE s.email = %s", (email,))

        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user:
            if user.get('date_of_birth'):
                user['date_of_birth'] = str(user['date_of_birth'])
            if user.get('move_in_date'):
                user['move_in_date'] = str(user['move_in_date'])
            return jsonify({"status": "success", "profile": user}), 200
        return jsonify({"status": "error", "message": "User not found"}), 404

    except mysql.connector.Error as err:
        return jsonify({"status": "error", "message": f"Database error: {err}"}), 500

# --- 5. FIND ROOMMATE MATCHES API ---
@app.route('/api/find_matches', methods=['GET'])
def find_matches():
    user_id = request.args.get('user_id')
    if not user_id:
        return jsonify({"status": "error", "message": "Missing user_id"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        base_query = """
            SELECT s.user_id, s.full_name, s.email, s.major, s.gender,
                   p.academic_year, p.room_preference,
                   q.cleanliness, q.schedule, q.budget, q.smoker, q.pets, q.interests
            FROM student_user s
            INNER JOIN questionnaire q ON s.user_id = q.user_id
            LEFT JOIN profile p ON s.user_id = p.user_id
        """

        cursor.execute(base_query + " WHERE s.user_id = %s", (user_id,))
        me = cursor.fetchone()

        cursor.execute(base_query + " WHERE s.user_id != %s", (user_id,))
        others = cursor.fetchall()

        cursor.close()
        conn.close()

        if not me:
            return jsonify({"status": "error", "message": "User profile not found"}), 404

        matches = []
        for person in others:
            score = 0
            reasons = []

            # Cleanliness compatibility (up to 30 pts)
            if me['cleanliness'] is not None and person['cleanliness'] is not None:
                clean_diff = abs(int(me['cleanliness']) - int(person['cleanliness']))
                if clean_diff == 0:
                    score += 30
                    reasons.append("Exact Cleanliness Match")
                elif clean_diff == 1:
                    score += 15
                    reasons.append("Similar Cleanliness")

            # Schedule compatibility (up to 25 pts)
            my_sched = (me['schedule'] or '').lower()
            their_sched = (person['schedule'] or '').lower()
            if my_sched and their_sched:
                if my_sched == their_sched:
                    score += 25
                    reasons.append("Same Sleep Schedule")
                elif ('morning' in my_sched and 'morning' in their_sched) or \
                     (('night' in my_sched or 'late' in my_sched) and ('night' in their_sched or 'late' in their_sched)) or \
                     ('evening' in my_sched and 'evening' in their_sched) or \
                     ('afternoon' in my_sched and 'afternoon' in their_sched):
                    score += 20
                    reasons.append("Compatible Schedule")

            # Budget compatibility within $150 (20 pts)
            if me['budget'] is not None and person['budget'] is not None:
                if abs(int(me['budget']) - int(person['budget'])) <= 150:
                    score += 20
                    reasons.append("Budget Match")

            # Smoking & Pets lifestyle alignment (25 pts total)
            if me['smoker'] == person['smoker']:
                score += 15
                reasons.append("Smoking Aligned")
            if me['pets'] == person['pets']:
                score += 10
                reasons.append("Pet Aligned")

            matches.append({
                "user_id": person['user_id'],
                "full_name": person['full_name'],
                "email": person['email'],
                "major": person['major'],
                "academic_year": person['academic_year'],
                "room_preference": person['room_preference'],
                "schedule": person['schedule'],
                "budget": person['budget'],
                "interests": person['interests'],
                "match_score": score,
                "reasons": reasons
            })

        matches.sort(key=lambda x: x['match_score'], reverse=True)
        return jsonify({"status": "success", "matches": matches}), 200

    except mysql.connector.Error as err:
        return jsonify({"status": "error", "message": f"Database error: {err}"}), 500


# 6. MATCHING HOUSING LISTINGS API
@app.route('/api/matching_listings', methods=['GET'])
def matching_listings():
    user_id = request.args.get('user_id')
    if not user_id:
        return jsonify({"status": "error", "message": "Missing user_id"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT p.room_preference, q.budget
            FROM student_user s
            LEFT JOIN profile p ON s.user_id = p.user_id
            LEFT JOIN questionnaire q ON s.user_id = q.user_id
            WHERE s.user_id = %s
        """, (user_id,))
        prefs = cursor.fetchone()

        if prefs and prefs.get('room_preference') and prefs.get('budget'):
            cursor.execute("""
                SELECT h.*, s.full_name AS posted_by, s.email AS contact_email
                FROM housing_listing h
                JOIN student_user s ON h.user_id = s.user_id
                WHERE h.room_type = %s 
                  AND h.monthly_rent <= %s 
                  AND h.user_id != %s
                ORDER BY h.monthly_rent ASC
            """, (prefs['room_preference'], int(prefs['budget']) + 100, user_id))
            listings = cursor.fetchall()
        else:
            cursor.execute("""
                SELECT h.*, s.full_name AS posted_by, s.email AS contact_email
                FROM housing_listing h
                JOIN student_user s ON h.user_id = s.user_id
                WHERE h.user_id != %s
                ORDER BY h.monthly_rent ASC
            """, (user_id,))
            listings = cursor.fetchall()

        for item in listings:
            item['monthly_rent'] = float(item['monthly_rent'])

        cursor.close()
        conn.close()
        return jsonify({"status": "success", "listings": listings}), 200

    except mysql.connector.Error as err:
        return jsonify({"status": "error", "message": f"Database error: {err}"}), 500


# RUN BLOCK
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=True)
