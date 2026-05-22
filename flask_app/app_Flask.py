"""
HR Chatbot — Flask Application Entrypoint
Deploy target: webapp-hr-chatbot-version2 (Azure App Service, Python 3.11 Linux)
Startup command: gunicorn --bind=0.0.0.0:8000 app_Flask:app
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session

# ── Load env ──────────────────────────────────────────────────────────────────
# Looks for .env one level up (project root) first, then falls back to local.
# On Azure App Service, variables come from Application Settings — load_dotenv
# is a no-op in that case, which is exactly what we want.
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path)

from src.chat import chat, ChatError  # noqa: E402  (import after dotenv)
from src.prompt_templates import system_prompt  # noqa: E402

# ── App setup ─────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.environ["FLASK_SECRET_KEY"]


# ── Helpers ───────────────────────────────────────────────────────────────────
def init_chat() -> None:
    """Reset the session to a fresh conversation."""
    session["messages"] = [
        {"role": "system", "content": system_prompt},
        {
            "role": "assistant",
            "content": (
                "By using the chatbot, you agree to this "
                "<a href='https://virtua.sharepoint.com/SitePages/AI-HR-Chatbot-Acceptable-Use-Policy.aspx'"
                " target='_blank'>User Agreement</a>."
            ),
        },
    ]


# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/", methods=["GET", "POST"])
@app.route("/chatbot", methods=["GET", "POST"])
def chatbot_page():
    if "sidebar_collapsed" not in session:
        session["sidebar_collapsed"] = False
    if "messages" not in session:
        init_chat()

    if request.method == "POST":
        # Sidebar toggle
        if "toggle_sidebar" in request.form:
            session["sidebar_collapsed"] = not session["sidebar_collapsed"]
            return redirect(url_for("chatbot_page"))

        # New chat
        if "new_chat" in request.form:
            init_chat()
            return redirect(url_for("chatbot_page"))

        # User message — read from either field name for robustness
        user_message = (
            request.form.get("user_message")
            or request.form.get("user_input", "")
        ).strip()

        if user_message:
            session["messages"].append({"role": "user", "content": user_message})
            try:
                response, citations = chat(session["messages"])
            except ChatError as exc:
                response = f"⚠️ Could not reach the AI service: {exc}"
                citations = []
            session["messages"].append({"role": "assistant", "content": response})
            session.modified = True
            return redirect(url_for("chatbot_page"))

    return render_template(
        "chatbot.html",
        messages=session.get("messages", []),
        current_page="chatbot",
        sidebar_collapsed=session.get("sidebar_collapsed", False),
    )


@app.route("/important", methods=["GET", "POST"])
def important_page():
    if "sidebar_collapsed" not in session:
        session["sidebar_collapsed"] = False
    if request.method == "POST" and "toggle_sidebar" in request.form:
        session["sidebar_collapsed"] = not session["sidebar_collapsed"]
        return redirect(url_for("important_page"))

    return render_template(
        "important.html",
        current_page="important",
        sidebar_collapsed=session.get("sidebar_collapsed", False),
    )


# ── Dev entrypoint ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Local dev only. Production uses gunicorn.
    app.run(debug=False, host="0.0.0.0", port=5000)
