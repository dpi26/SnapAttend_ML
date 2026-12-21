import os, datetime, base64
from functools import wraps
from flask import Flask, request, jsonify
from flask_cors import CORS
from pymongo import MongoClient
from bson import ObjectId
from dotenv import load_dotenv
import bcrypt, jwt
from ml_verification import face_embedding, voice_embedding, verify_face, verify_voice

load_dotenv()
app = Flask(__name__)
CORS(app, origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")])
app.config["SECRET_KEY"] = os.getenv("JWT_SECRET", "development-only-change-me")
client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017/"))
db = client[os.getenv("DB_NAME", "snapattend")]

def json_user(user):
    return {"id": str(user["_id"]), "name": user["name"], "email": user["email"], "role": user["role"]}

def token_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return jsonify(error="Authentication required"), 401
        try:
            payload = jwt.decode(auth.split(" ", 1)[1], app.config["SECRET_KEY"], algorithms=["HS256"])
            request.user = db.users.find_one({"_id": ObjectId(payload["sub"])})
            if not request.user:
                raise ValueError("User not found")
        except Exception:
            return jsonify(error="Invalid or expired token"), 401
        return fn(*args, **kwargs)
    return wrapped

@app.get("/api/health")
def health():
    try:
        client.admin.command("ping")
        return jsonify(status="ok", database="connected")
    except Exception:
        return jsonify(status="degraded", database="disconnected"), 503

@app.post("/api/auth/register")
def register():
    data = request.get_json(force=True)
    required = ["name", "email", "password", "role"]
    if any(not data.get(k) for k in required):
        return jsonify(error="Name, email, password and role are required"), 400
    if data["role"] not in ("student", "teacher"):
        return jsonify(error="Role must be student or teacher"), 400
    email = data["email"].strip().lower()
    if db.users.find_one({"email": email}):
        return jsonify(error="Email already registered"), 409
    password_hash = bcrypt.hashpw(data["password"].encode(), bcrypt.gensalt())
    result = db.users.insert_one({
        "name": data["name"].strip(), "email": email,
        "password": password_hash, "role": data["role"],
        "created_at": datetime.datetime.utcnow(),
        "face_embedding": None, "voice_embedding": None
    })
    return jsonify(message="Account created", user_id=str(result.inserted_id)), 201

@app.post("/api/auth/login")
def login():
    data = request.get_json(force=True)
    user = db.users.find_one({"email": (data.get("email") or "").lower()})
    if not user or not bcrypt.checkpw((data.get("password") or "").encode(), user["password"]):
        return jsonify(error="Invalid email or password"), 401
    token = jwt.encode({"sub": str(user["_id"]), "exp": datetime.datetime.utcnow()+datetime.timedelta(hours=12)}, app.config["SECRET_KEY"], algorithm="HS256")
    return jsonify(token=token, user=json_user(user))

@app.post("/api/biometrics/enroll")
@token_required
def enroll_biometrics():
    if request.user["role"] != "student":
        return jsonify(error="Only student accounts can enroll biometrics"), 403
    if "face" not in request.files or "voice" not in request.files:
        return jsonify(error="Upload a face image and a voice recording"), 400
    try:
        face_vec = face_embedding(request.files["face"].read()).tolist()
        voice_vec = voice_embedding(request.files["voice"].read()).tolist()
    except Exception as exc:
        return jsonify(error=str(exc)), 400
    db.users.update_one({"_id": request.user["_id"]}, {"$set": {
        "face_embedding": face_vec, "voice_embedding": voice_vec,
        "biometrics_enrolled_at": datetime.datetime.utcnow()
    }})
    return jsonify(message="Face and voice enrollment completed")

@app.post("/api/subjects")
@token_required
def add_subject():
    if request.user["role"] != "teacher":
        return jsonify(error="Teacher account required"), 403
    data = request.get_json(force=True)
    if not all(data.get(k) for k in ("subject", "class_name", "section")):
        return jsonify(error="Subject, class and section are required"), 400
    result = db.subjects.insert_one({
        "teacher_id": request.user["_id"], "subject": data["subject"],
        "class_name": data["class_name"], "section": data["section"],
        "created_at": datetime.datetime.utcnow()
    })
    return jsonify(id=str(result.inserted_id), message="Subject added"), 201

@app.get("/api/subjects")
@token_required
def list_subjects():
    query = {} if request.user["role"] == "student" else {"teacher_id": request.user["_id"]}
    items = list(db.subjects.find(query).sort("created_at", -1))
    return jsonify(subjects=[{"id": str(x["_id"]), "subject": x["subject"], "class_name": x["class_name"], "section": x["section"]} for x in items])

@app.post("/api/attendance/verify")
@token_required
def verify_attendance():
    if request.user["role"] != "student":
        return jsonify(error="Student account required"), 403
    data = request.form
    subject_id = data.get("subject_id")
    if not subject_id or "face" not in request.files or "voice" not in request.files:
        return jsonify(error="Select a subject and provide face and voice samples"), 400
    user = db.users.find_one({"_id": request.user["_id"]})
    if not user.get("face_embedding") or not user.get("voice_embedding"):
        return jsonify(error="Enroll your face and voice before attendance"), 400
    try:
        face_ok, face_score = verify_face(user["face_embedding"], request.files["face"].read())
        voice_ok, voice_score = verify_voice(user["voice_embedding"], request.files["voice"].read())
    except Exception as exc:
        return jsonify(error=str(exc)), 400
    if not (face_ok and voice_ok):
        return jsonify(verified=False, face_match=face_ok, voice_match=voice_ok,
                       message="Verification failed. Ask your teacher for manual review."), 403
    subject = db.subjects.find_one({"_id": ObjectId(subject_id)})
    if not subject:
        return jsonify(error="Subject not found"), 404
    today = datetime.datetime.utcnow().date().isoformat()
    existing = db.attendance.find_one({"student_id": user["_id"], "subject_id": subject["_id"], "date": today})
    if existing:
        return jsonify(error="Attendance already recorded for this subject today"), 409
    record = {
        "student_id": user["_id"], "student_name": user["name"],
        "subject_id": subject["_id"], "subject": subject["subject"],
        "date": today, "marked_at": datetime.datetime.utcnow(),
        "face_distance": face_score, "voice_similarity": voice_score,
        "status": "present"
    }
    db.attendance.insert_one(record)
    return jsonify(verified=True, message="Attendance marked successfully", date=today)

@app.get("/api/attendance")
@token_required
def attendance_records():
    query = {"student_id": request.user["_id"]} if request.user["role"] == "student" else {}
    records = list(db.attendance.find(query).sort("marked_at", -1).limit(200))
    return jsonify(records=[{
        "student": r["student_name"], "subject": r["subject"],
        "date": r["date"], "time": r["marked_at"].strftime("%H:%M:%S"),
        "status": r["status"]
    } for r in records])

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
