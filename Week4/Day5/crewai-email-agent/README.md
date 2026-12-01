# Human-in-the-Loop Client Thank-You Email Agent

An automated multi-agent workflow built with **CrewAI** that drafts, reviews, and sends personalized client thank-you emails—incorporating a **Human-in-the-Loop (HITL)** approval system directly via Gmail.

Before any email reaches a client, the system sends an HTML preview with **Approve** and **Reject** buttons to an internal reviewer. Clicking **Approve** dispatches the email immediately; clicking **Reject** triggers a dedicated revision agent to rewrite the draft and request approval again.

---

## Key Features

* **Multi-Agent Pipeline (CrewAI):** Separates drafting, quality assurance, and revision across three specialized AI agents powered by `gpt-4o-mini`.
* **Email-Based Human Approval:** Sends formatted HTML approval emails via Gmail SMTP with one-click action buttons.
* **Local Callback Server:** Spins up a lightweight Python `HTTPServer` (`127.0.0.1:8000`) to listen for approval or rejection clicks in real time.
* **Iterative Revision Loop:** Automatically rewrites rejected drafts from scratch and tracks revision attempts until approved.
* **Single-Use Token Security:** Generates a fresh cryptographic URL token (`secrets.token_urlsafe`) for each approval email, invalidating links from older or rejected drafts.

---

## How It Works

1. **CLI Input:** You enter the client's name and email address in the terminal.
2. **Draft & Verify (`initial_crew`):**
   * **Agent 1 (`email_writer`)** drafts a warm, concise thank-you email under 120 words.
   * **Agent 2 (`email_verifier`)** polishes the tone and formatting, then calls the custom `Send Approval Email` tool.
3. **Human Review:** The approver receives an email containing the draft and two buttons:
   * **Approve & Send to Client** (`GET /approve?token=...`)
   * **Reject & Rewrite** (`GET /reject?token=...`)
4. **Decision Handling (`HTTPServer`):**
   * **If Approved:** The local server parses the `Subject` and body, sends the final email directly to the client via SMTP, and exits.
   * **If Rejected:** The local server triggers **Agent 3 (`email_rewriter`)** via `rewrite_crew` to generate a fresh draft, emails a new approval link with a rotated token, and continues waiting.

---

## Agent Architecture

| Agent | Role | Responsibility | Tools |
| :--- | :--- | :--- | :--- |
| **Email Writer** | Client Communications Specialist | Writes the initial thank-you draft (< 120 words) with a subject line. | None |
| **Email Verifier** | Senior Quality & Communications Reviewer | Edits the draft for clarity/tone and dispatches it for human review. | `Send Approval Email` |
| **Email Rewriter** | Senior Email Revision Specialist | Rewrites rejected drafts from scratch with fresher phrasing and resends for review. | `Send Approval Email` |

---

## Prerequisites

* **Python 3.10+**
* **OpenAI API Key** (for `openai/gpt-4o-mini`)
* **Gmail Account with an App Password** enabled (required for `smtp.gmail.com` on port `587`)

---

## Setup & Installation

1. **Install dependencies:**

   ```bash
   pip install crewai python-dotenv
   ```

2. **Configure environment variables:**

   Create a `.env` file in the project root with your credentials:

   ```env
   OPENAI_API_KEY=your_openai_api_key_here
   SENDER_EMAIL=your_gmail_address@gmail.com
   SENDER_APP_PASSWORD=your_16_char_gmail_app_password
   ```

   > **Note:** `SENDER_APP_PASSWORD` must be a Google App Password rather than your standard Gmail login password.

3. **Update script configuration (optional):**

   At the top of the script, adjust the constants and default task inputs as needed:

   * `APPROVER_EMAIL`: The email address that receives the Approve/Reject review requests (currently set to `beni.sheela@gmail.com`).
   * `SERVER_HOST` / `SERVER_PORT`: Local callback listener address (defaults to `127.0.0.1:8000`).
   * `base_inputs`: Customize `reason` and `sender_name` inside the `__main__` block to match your outreach context.

---

## Usage

Run the script from your terminal:

```bash
python main.py
```

1. Enter the **client's name** and **client's email address** when prompted.
2. Wait for the console message:
   ```text
   Waiting for your click in Gmail (beni.sheela@gmail.com)...
   ```
3. Open the approval email in Gmail (on the same machine running the local server) and click either **Approve & Send to Client** or **Reject & Rewrite**.