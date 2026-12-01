import os
import html
import secrets
import smtplib
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process, LLM
from crewai.tools import tool

# 1. Load environment variables
load_dotenv()

APPROVER_EMAIL = "beni.sheela@gmail.com"
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8000
BASE_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"

# Holds the latest valid token so older rejected emails cannot be clicked
token_store = {"current": ""}

llm = LLM(model="openai/gpt-4o-mini", temperature=0.7)


# 2. Shared SMTP Helper (plain text + optional HTML)
def send_smtp_email(to_email: str, subject: str, body: str, html_body: str = None):
    sender_email = os.getenv("SENDER_EMAIL", "").strip()
    sender_password = os.getenv("SENDER_APP_PASSWORD", "").replace(" ", "").strip()

    if not sender_email or not sender_password:
        raise ValueError("Missing SENDER_EMAIL or SENDER_APP_PASSWORD in .env file.")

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


# 3. Custom Tool (Used by Agent 2 and Agent 3)
@tool("Send Approval Email")
def send_approval_email(email_draft: str) -> str:
    """Sends the email draft to beni.sheela@gmail.com with Approve and Reject buttons."""
    # Generate a fresh token for every new approval email
    token_store["current"] = secrets.token_urlsafe(16)
    approve_url = f"{BASE_URL}/approve?token={token_store['current']}"
    reject_url = f"{BASE_URL}/reject?token={token_store['current']}"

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
          <a href="{approve_url}"
             style="display: inline-block; padding: 12px 24px; background-color: #28a745; color: #ffffff; text-decoration: none; border-radius: 6px; font-weight: bold; margin-right: 12px;">
            Approve &amp; Send to Client
          </a>
          <a href="{reject_url}"
             style="display: inline-block; padding: 12px 24px; background-color: #dc3545; color: #ffffff; text-decoration: none; border-radius: 6px; font-weight: bold;">
            Reject &amp; Rewrite
          </a>
        </div>
      </body>
    </html>
    """

    send_smtp_email(
        to_email=APPROVER_EMAIL,
        subject=subject,
        body=plain_body,
        html_body=html_body
    )
    return f"Approval email with Approve/Reject buttons sent to {APPROVER_EMAIL}."


# 4. Agent 1: Email Writer
email_writer = Agent(
    role="Client Communications Specialist",
    goal="Draft warm, concise, and professional thank-you emails to clients.",
    backstory=(
        "You are an experienced client success manager who writes thoughtful, "
        "brief emails that strengthen client relationships."
    ),
    llm=llm,
    verbose=True
)

# 5. Agent 2: Email Verifier & Approval Sender
email_verifier = Agent(
    role="Senior Quality & Communications Reviewer",
    goal=(
        "Verify and polish the drafted email, then send it to beni.sheela@gmail.com "
        "for approval using the Send Approval Email tool."
    ),
    backstory=(
        "You are a detail-oriented editor who ensures every client email is "
        "polite, error-free, under 120 words, and formatted cleanly with a Subject line."
    ),
    tools=[send_approval_email],
    llm=llm,
    verbose=True
)

# 6. Agent 3: Email Rewriter (Triggered on Rejection)
email_rewriter = Agent(
    role="Senior Email Revision Specialist",
    goal=(
        "Rewrite rejected client emails with a fresher, warmer, and clearer phrasing, "
        "then send the revised draft to beni.sheela@gmail.com for approval."
    ),
    backstory=(
        "You specialize in turning rejected drafts into standout client emails. "
        "You keep them concise (under 120 words), natural, and genuinely appreciative."
    ),
    tools=[send_approval_email],
    llm=llm,
    verbose=True
)

# 7. Tasks for Initial Crew (Agent 1 -> Agent 2)
write_email_task = Task(
    description=(
        "Write a short thank-you email to our client, {client_name}, "
        "thanking them for {reason}. Keep it under 120 words, include a clear "
        "Subject line, and end with a warm sign-off from {sender_name}."
    ),
    expected_output=(
        "A draft email formatted strictly as:\n"
        "Subject: <subject line>\n\n"
        "<email body>"
    ),
    agent=email_writer
)

verify_and_send_approval_task = Task(
    description=(
        "1. Review the drafted email from the Client Communications Specialist.\n"
        "2. Edit it for grammar, warm professional tone, clarity, and ensure it is under 120 words.\n"
        "3. Use the 'Send Approval Email' tool to send the edited email draft to beni.sheela@gmail.com.\n"
        "4. Return ONLY the final edited email (Subject and body)."
    ),
    expected_output=(
        "The final verified email formatted strictly as:\n"
        "Subject: <subject line>\n\n"
        "<email body>"
    ),
    agent=email_verifier,
    context=[write_email_task]
)

# 8. Task for Revision Crew (Agent 3)
rewrite_and_resend_task = Task(
    description=(
        "The following thank-you email to {client_name} (for {reason}, signed by {sender_name}) "
        "was REJECTED during human review (Revision #{attempt}):\n\n"
        "{rejected_email}\n\n"
        "1. Rewrite this email from scratch with a noticeably fresher, warmer, and more engaging tone.\n"
        "2. Keep it under 120 words with a clear Subject line.\n"
        "3. Use the 'Send Approval Email' tool to send the newly rewritten email to beni.sheela@gmail.com.\n"
        "4. Return ONLY the rewritten email (Subject and body)."
    ),
    expected_output=(
        "The rewritten email formatted strictly as:\n"
        "Subject: <subject line>\n\n"
        "<email body>"
    ),
    agent=email_rewriter
)

# 9. Assemble the Crews
initial_crew = Crew(
    agents=[email_writer, email_verifier],
    tasks=[write_email_task, verify_and_send_approval_task],
    process=Process.sequential,
    verbose=True
)

rewrite_crew = Crew(
    agents=[email_rewriter],
    tasks=[rewrite_and_resend_task],
    process=Process.sequential,
    verbose=True
)


# 10. Helper to Parse Subject/Body and Send Final Email to Client
def send_final_client_email(to_email: str, raw_email_text: str):
    lines = raw_email_text.strip().splitlines()
    subject = "Thank You!"
    body_lines = lines

    if lines and lines[0].lower().startswith("subject:"):
        subject = lines[0].split(":", 1)[1].strip()
        body_lines = lines[1:]

    body = "\n".join(body_lines).strip()
    send_smtp_email(to_email=to_email, subject=subject, body=body)
    print(f"\nFinal approved email successfully sent to client: {to_email}!")


# 11. Local Web Server to Wait for Approve / Reject Click
def wait_for_email_decision(client_email: str, current_email: str) -> str:
    decision = {"status": None}

    class ApprovalHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlparse(self.path)
            params = parse_qs(parsed.query)
            token = params.get("token", [""])[0]

            if token != token_store["current"]:
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"Invalid or expired approval link. Please check your latest email.")
                return

            if parsed.path == "/approve":
                send_final_client_email(to_email=client_email, raw_email_text=current_email)
                decision["status"] = "approved"
                self.send_response(200)
                self.send_header("Content-type", "text/html")
                self.end_headers()
                self.wfile.write(
                    f"<h2>Approved!</h2><p>The thank-you email has been sent to <b>{html.escape(client_email)}</b>.</p>".encode()
                )
            elif parsed.path == "/reject":
                decision["status"] = "rejected"
                print("\nEmail REJECTED. Triggering Agent 3 to rewrite and resend for approval...")
                self.send_response(200)
                self.send_header("Content-type", "text/html")
                self.end_headers()
                self.wfile.write(
                    b"<h2>Rejected</h2><p>Agent 3 is rewriting the email now. Check your inbox shortly for the new version.</p>"
                )
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format, *args):
            pass

    server = HTTPServer((SERVER_HOST, SERVER_PORT), ApprovalHandler)
    print(f"\nWaiting for your click in Gmail ({APPROVER_EMAIL})...")

    while decision["status"] is None:
        server.handle_request()

    server.server_close()
    return decision["status"]


# 12. Run the Workflow with Rejection Loop
if __name__ == "__main__":
    client_name = input("Enter the client's name: ").strip()
    client_email = input("Enter the client's email address: ").strip()

    if not client_name or not client_email:
        raise ValueError("Client name and email address are required.")

    base_inputs = {
        "client_name": client_name,
        "reason": "choosing our team for the Q4 automation rollout and for a smooth kickoff call today",
        "sender_name": "Beni"
    }

    # Step 1: Run Agent 1 (Writer) -> Agent 2 (Verifier & Approval Sender)
    current_email = str(initial_crew.kickoff(inputs=base_inputs))

    # Step 2: Wait for approval; if rejected, run Agent 3 and loop
    attempt = 1
    while True:
        status = wait_for_email_decision(client_email=client_email, current_email=current_email)

        if status == "approved":
            break

        # Rejected -> Agent 3 rewrites and sends a fresh approval email
        rewrite_inputs = {
            **base_inputs,
            "rejected_email": current_email,
            "attempt": attempt
        }
        current_email = str(rewrite_crew.kickoff(inputs=rewrite_inputs))
        attempt += 1