import io
import numpy as np
import cv2
from PIL import Image
from deepface import DeepFace
import librosa

FACE_MODEL = "Facenet512"
FACE_THRESHOLD = 0.30

def image_bytes_to_bgr(data: bytes):
    image = Image.open(io.BytesIO(data)).convert("RGB")
    return cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)

def face_embedding(data: bytes):
    frame = image_bytes_to_bgr(data)
    faces = DeepFace.represent(
        img_path=frame,
        model_name=FACE_MODEL,
        detector_backend="opencv",
        enforce_detection=True
    )
    if not faces:
        raise ValueError("No face detected. Please try again in good lighting.")
    return np.asarray(faces[0]["embedding"], dtype=np.float32)

def verify_face(reference_embedding, probe_bytes):
    probe = face_embedding(probe_bytes)
    ref = np.asarray(reference_embedding, dtype=np.float32)
    distance = float(np.linalg.norm(ref - probe))
    return distance <= FACE_THRESHOLD, distance

def voice_embedding(data: bytes, sample_rate=16000):
    # MFCC statistics are a lightweight speaker baseline, not a production-grade
    # anti-spoofing or speaker-recognition model.
    audio, sr = librosa.load(io.BytesIO(data), sr=sample_rate, mono=True)
    if len(audio) < int(1.0 * sample_rate):
        raise ValueError("Please record at least 1.5 seconds of speech.")
    mfcc = librosa.feature.mfcc(y=audio, sr=sr, n_mfcc=20)
    feat = np.concatenate([mfcc.mean(axis=1), mfcc.std(axis=1)])
    norm = np.linalg.norm(feat)
    if norm == 0:
        raise ValueError("Could not extract voice features.")
    return (feat / norm).astype(np.float32)

def verify_voice(reference_embedding, probe_bytes):
    probe = voice_embedding(probe_bytes)
    ref = np.asarray(reference_embedding, dtype=np.float32)
    similarity = float(np.dot(ref, probe) / (np.linalg.norm(ref) * np.linalg.norm(probe) + 1e-8))
    return similarity >= 0.90, similarity
