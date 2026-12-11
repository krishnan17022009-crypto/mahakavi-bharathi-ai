import os
import time
import uuid
from collections import OrderedDict

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session

from assistant import classify_intent, detect_language
from knowledge_base import (
    answer_question,
    generate_chat_response,
    get_ollama_status,
    is_bharathiyar_question,
)


load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "mahakavi-local-development-key")

MAX_HISTORY = 12
SESSION_LIFETIME_SECONDS = 3600
conversations = OrderedDict()


def _clean_expired_sessions():
    now = time.time()
    expired = [
        key for key, value in conversations.items()
        if now - value["updated"] > SESSION_LIFETIME_SECONDS
    ]
    for key in expired:
        conversations.pop(key, None)


def _get_history():
    _clean_expired_sessions()
    session_id = session.get("mahakavi_session")
    if not session_id:
        session_id = uuid.uuid4().hex
        session["mahakavi_session"] = session_id
    entry = conversations.setdefault(session_id, {"history": [], "updated": time.time()})
    entry["updated"] = time.time()
    return session_id, entry


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    payload = request.get_json(silent=True)
    if not request.is_json:
        return jsonify(answer="Please send a JSON request.", intent="error", language="auto"), 415
    if not isinstance(payload, dict):
        return jsonify(answer="Please send a valid JSON message.", intent="error", language="auto"), 400

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        return jsonify(answer="Please enter a message.", intent="error", language="auto"), 400
    message = message.strip()
    if len(message) > 1200:
        return jsonify(answer="That message is too long. Please keep it under 1,200 characters.", intent="error", language="auto"), 413

    requested_language = payload.get("language", "auto")
    if not isinstance(requested_language, str) or requested_language not in {"auto", "en", "ta"}:
        requested_language = "auto"
    language = detect_language(message) if requested_language == "auto" else requested_language

    session_id, entry = _get_history()
    history = list(entry["history"][-MAX_HISTORY:])

    intent_result = classify_intent(message)
    answer, notice = generate_chat_response(message, language, history, requested_language)

    if answer is None:
        answer = notice or "I couldn't complete that request."
        status = 503
    else:
        status = 200
        entry["history"].append({"role": "user", "content": message})
        entry["history"].append({"role": "assistant", "content": answer})
        entry["history"] = entry["history"][-MAX_HISTORY:]
        entry["updated"] = time.time()
        while len(conversations) > 100:
            conversations.popitem(last=False)

    if isinstance(answer, tuple):
        answer = answer[0]
    return jsonify(
        answer=answer,
        intent=intent_result["intent"],
        language=language,
    ), status


@app.route("/clear", methods=["POST"])
def clear():
    session_id = session.get("mahakavi_session")
    if session_id:
        conversations.pop(session_id, None)
    return jsonify({"cleared": True, "ok": True})


@app.route("/health/ai")
def health_ai():
    status = get_ollama_status()
    return jsonify(status), 200 if status["ok"] else 503


def get_portrait():
    return {
        "title": "Subramanya Bharathi",
        "thumbnail_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0a/Subramanya_Bharathi.jpg",
        "original_url": "https://commons.wikimedia.org/wiki/File:Subramanya_Bharathi.jpg",
        "source_url": "https://commons.wikimedia.org/wiki/File:Subramanya_Bharathi.jpg",
        "attribution": "Unknown author",
        "license": "Public domain",
    }


@app.route("/portrait")
def portrait():
    image = get_portrait()
    if not image:
        return jsonify({"error": "Portrait unavailable"}), 404
    return jsonify(image)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=False,
    )
