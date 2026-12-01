import os
import html
import secrets
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv
from fastapi import FastAPI, Form, BackgroundTasks
from fastapi.responses import HTMLResponse
from crewai import Agent, Task, Crew, Process, LLM
from crewai.tools import tool

load_dotenv()

APPROVER_EMAIL = "beni.sheela@gmail.com"
BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")
llm = LLM(model="openai/gpt-4o-mini", temperature=0.7)

app = FastAPI(title="CrewAI Client Email Approver")

# In-memory store for pending approvals: {token: {client_email, current_email, base_inputs, attempt}}
pending_approvals = {}
active_context = {}  # Temporary holder for the current background run


def send_smtp_email(to_email: str, subject: str, body: str, html_body: str = None):
    sender_email = os.getenv("SENDER_EMAIL", "").strip()
    sender_password = os.getenv("SENDER_APP_PASSWORD", "").replace(" ", "").strip()

    msg = EmailMessage()
    msg["From"] = sender_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(sender_email, sender_password)
        smtp.send_message(msg)


@tool("Send Approval Email")
def send_approval_email(email_draft: str) -> str:
    """Sends the email draft to beni.sheela@gmail.com with Approve and Reject buttons."""
    token = secrets.token_urlsafe(16)
    active_context["latest_token"] = token

    approve_url = f"{BASE_URL}/approve?token={token}"
    reject_url = f"{BASE_URL}/reject?token={token}"

    subject = "Action Required: Approve Client Thank-You Email"
    plain_body = (
        f"Hi Beni,\n\nPlease review the draft below:\n\n{email_draft}\n\n"
        f"Approve & Send: {approve_url}\n"
        f"Reject & Rewrite: {reject_url}\n"
    )

    safe_draft = html.escape(email_draft).replace("\n", "<br>")
    html_body = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333; line-height: 1.6;">
        <p>Hi Beni,</p>
        <p>Here is the client thank-you email for your approval:</p>
        <div style="background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 6px; padding: 16px; margin: 16px 0;">
          {safe_draft}
        </div>
        <div style="margin-top: 24px;">
          <a href="{approve_url}" style="display:inline-block;padding:12px 24px;background:#28a745;color:#fff;text-decoration:none;border-radius:6px;font-weight:bold;margin-right:12px;">
            Approve &amp; Send to Client
          </a>
          <a href="{reject_url}" style="display:inline-block;padding:12px 24px;background:#dc3545;color:#fff;text-decoration:none;border-radius:6px;font-weight:bold;">
            Reject &amp; Rewrite
          </a>
        </div>
      </body>
    </html>
    """
    send_smtp_email(APPROVER_EMAIL, subject, plain_body, html_body)
    return f"Approval email sent to {APPROVER_EMAIL}."


# --- Agents ---
email_writer = Agent(
    role="Client Communications Specialist",
    goal="Draft warm, concise, and professional thank-you emails to clients.",
    backstory="You are an experienced client success manager who writes thoughtful, brief emails.",
    llm=llm,
    verbose=True
)

email_verifier = Agent(
    role="Senior Quality & Communications Reviewer",
    goal="Verify and polish the drafted email, then send it to beni.sheela@gmail.com for approval.",
    backstory="You ensure every client email is polite, error-free, under 120 words, with a clear Subject line.",
    tools=[send_approval_email],
    llm=llm,
    verbose=True
)

email_rewriter = Agent(
    role="Senior Email Revision Specialist",
    goal="Rewrite rejected client emails with fresher phrasing and send for approval.",
    backstory="You turn rejected drafts into standout, concise client emails under 120 words.",
    tools=[send_approval_email],
    llm=llm,
    verbose=True
)

# --- Tasks & Crews ---
write_task = Task(
    description="Write a short thank-you email to {client_name} for {reason}. Under 120 words, with Subject line, signed by {sender_name}.",
    expected_output="Subject: <subject>\n\n<body>",
    agent=email_writer
)

verify_task = Task(
    description="Review and polish the draft, call 'Send Approval Email' to send it to beni.sheela@gmail.com, and return ONLY the final email.",
    expected_output="Subject: <subject>\n\n<body>",
    agent=email_verifier,
    context=[write_task]
)

rewrite_task = Task(
    description=(
        "Rewrite this rejected email to {client_name} (for {reason}, signed by {sender_name}) "
        "from scratch (Revision #{attempt}):\n\n{rejected_email}\n\n"
        "Call 'Send Approval Email' with the new version and return ONLY the rewritten email."
    ),
    expected_output="Subject: <subject>\n\n<body>",
    agent=email_rewriter
)

initial_crew = Crew(agents=[email_writer, email_verifier], tasks=[write_task, verify_task], process=Process.sequential)
rewrite_crew = Crew(agents=[email_rewriter], tasks=[rewrite_task], process=Process.sequential)


def send_final_client_email(to_email: str, raw_email_text: str):
    lines = raw_email_text.strip().splitlines()
    subject = "Thank You!"
    body_lines = lines
    if lines and lines[0].lower().startswith("subject:"):
        subject = lines[0].split(":", 1)[1].strip()
        body_lines = lines[1:]
    send_smtp_email(to_email, subject, "\n".join(body_lines).strip())


# --- Background Workers ---
def run_initial_crew(client_email: str, base_inputs: dict):
    result = str(initial_crew.kickoff(inputs=base_inputs))
    token = active_context.get("latest_token")
    if token:
        pending_approvals[token] = {
            "client_email": client_email,
            "current_email": result,
            "base_inputs": base_inputs,
            "attempt": 1
        }


def run_rewrite_crew(record: dict):
    rewrite_inputs = {
        **record["base_inputs"],
        "rejected_email": record["current_email"],
        "attempt": record["attempt"]
    }
    result = str(rewrite_crew.kickoff(inputs=rewrite_inputs))
    token = active_context.get("latest_token")
    if token:
        pending_approvals[token] = {
            "client_email": record["client_email"],
            "current_email": result,
            "base_inputs": record["base_inputs"],
            "attempt": record["attempt"] + 1
        }


# --- Web Routes ---
@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <html><body style="font-family:Arial;max-width:480px;margin:40px auto;">
      <h2>Send Client Thank-You Email</h2>
      <form method="post" action="/start">
        <label>Client Name:</label><br>
        <input name="client_name" required style="width:100%;padding:8px;margin:6px 0 14px;"><br>
        <label>Client Email:</label><br>
        <input name="client_email" type="email" required style="width:100%;padding:8px;margin:6px 0 14px;"><br>
        <label>Reason:</label><br>
        <textarea name="reason" rows="3" required style="width:100%;padding:8px;margin:6px 0 14px;">choosing our team for the Q4 automation rollout and for a smooth kickoff call today</textarea><br>
        <button type="submit" style="padding:10px 20px;background:#0d6efd;color:#fff;border:none;border-radius:6px;cursor:pointer;">
          Generate &amp; Request Approval
        </button>
      </form>
    </body></html>
    """


@app.post("/start", response_class=HTMLResponse)
def start_workflow(
    background_tasks: BackgroundTasks,
    client_name: str = Form(...),
    client_email: str = Form(...),
    reason: str = Form(...)
):
    base_inputs = {"client_name": client_name, "reason": reason, "sender_name": "Beni"}
    background_tasks.add_task(run_initial_crew, client_email, base_inputs)
    return "<h3>Started!</h3><p>Agent 1 and Agent 2 are working. Check <b>beni.sheela@gmail.com</b> in ~15 seconds for the approval email.</p>"


@app.get("/approve", response_class=HTMLResponse)
def approve(token: str):
    record = pending_approvals.pop(token, None)
    if not record:
        return HTMLResponse("<h3>Invalid or expired approval link.</h3>", status_code=403)
    send_final_client_email(record["client_email"], record["current_email"])
    return f"<h2>Approved!</h2><p>The thank-you email has been sent to <b>{html.escape(record['client_email'])}</b>.</p>"


@app.get("/reject", response_class=HTMLResponse)
def reject(token: str, background_tasks: BackgroundTasks):
    record = pending_approvals.pop(token, None)
    if not record:
        return HTMLResponse("<h3>Invalid or expired approval link.</h3>", status_code=403)
    background_tasks.add_task(run_rewrite_crew, record)
    return "<h2>Rejected</h2><p>Agent 3 is rewriting the email now. Check your inbox shortly for the new version.</p>"