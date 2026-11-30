"""Developer smoke test for the conversation pipeline.

Run from backend/:
    ..\\.venv\\Scripts\\python.exe scripts\\smoke.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(BACKEND_DIR / 'data' / 'smoke.db').as_posix()}")
os.environ.setdefault("SEED_DEMO_DATA", "true")

from app import models  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.seed import seed_demo_data  # noqa: E402
from app.services.conversations import create_conversation, handle_turn  # noqa: E402


def main() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_demo_data(db)
        conversation = create_conversation(db, "smoke", "hi")
        turns = [
            "रमेश कुमार के बिल में दो किलो सोना मसूरी चावल और एक अमूल दूध",
            "पूरा cash मिला",
            "हाँ कन्फर्म करो",
            "इमरान से पांच सौ रुपये cash मिले",
            "हाँ",
            "रमेश कुमार का बाकी कितना है",
            "फॉर्च्यून 1 लीटर कितना बचा है",
            "आज की बिक्री बताओ",
        ]
        for text in turns:
            result = handle_turn(db, conversation, text)
            conversation = db.get(models.Conversation, conversation.id)
            print("\n>>", text)
            print("intent=", result["intent"], "state=", result["state"], "interpreter=", result["interpreter"])
            print("reply=", result["reply_text"])
            if result.get("proposal"):
                print("proposal=", result["proposal"])
            if result.get("clarification"):
                print("clarification=", result["clarification"])


if __name__ == "__main__":
    main()
