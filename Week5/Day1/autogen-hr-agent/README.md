# HR Assistant Agent (AutoGen)

A simple Python project that builds your first AI agent using the **AutoGen** framework. The agent acts as an HR assistant and generates a titled, 5-line numbered job description for a Junior Python Developer.

---

## What is AutoGen?

**AutoGen** is an open-source framework created by Microsoft for building AI agents. Instead of writing complex API calls manually, AutoGen lets you define **agents**—give them a role, connect them to an AI model (like OpenAI's GPT), and assign them tasks.

### Core Concepts Used in This Project

* **`AssistantAgent`**: The AI worker. You give it a `name` and a `system_message` (its persona or instructions, such as `"You are an HR assistant."`).
* **`OpenAIChatCompletionClient`**: The bridge that connects your agent to OpenAI's models (e.g., `gpt-4o-mini`).
* **`asyncio` (Asynchronous Python)**: AutoGen runs asynchronously so it can send requests and receive streamed AI responses efficiently without freezing the program. That is why the code lives inside an `async def main()` function and runs via `asyncio.run(main())`.
* **`Console`**: A built-in AutoGen helper that neatly prints the agent's streamed response and token usage directly to your terminal.
* **Client Cleanup (`close()`)**: Closing the model client in a `finally` block shuts down open network connections cleanly so your script exits properly instead of hanging.

---

## Project Structure

```text
autogen-hr-agent/
├── .env            # Stores your OpenAI API key (never commit this file)
├── hr_agent.py     # Main Python script containing the AutoGen agent
└── README.md       # Project documentation
```

---

## Prerequisites

* **Python 3.10+**
* An **OpenAI API Key**

---

## Setup & Installation

1. **Create and activate a virtual environment** (Windows PowerShell):
   ```powershell
   python -m venv venv
   venv\Scripts\Activate.ps1
   ```

2. **Install the required packages**:
   ```powershell
   pip install -U "autogen-agentchat" "autogen-ext[openai]" python-dotenv
   ```

3. **Configure your API key**:
   Create a `.env` file in the root folder and add your key:
   ```env
   OPENAI_API_KEY=your_actual_openai_api_key_here
   ```

---

## How to Run

Run the script from your terminal:

```powershell
python hr_agent.py
```

### Example Output

The agent will stream a response similar to this in your terminal:

```text
Junior Python Developer

1. Assist in writing, testing, and maintaining clean Python code for web and backend applications.
2. Collaborate with senior developers to debug issues and implement new software features.
3. Work with databases, APIs, and version control tools like Git in an agile team environment.
4. Participate in code reviews to learn best practices and improve overall code quality.
5. Bring a foundational understanding of Python, problem-solving skills, and a strong eagerness to learn.
```