# 🎧 Multi-Agent Customer Support & Troubleshooting Desk

An automated Tier-1 and Tier-2 customer support simulation built with **Python**, **Microsoft AutoGen (v0.4 AgentChat)**, and **Streamlit**. 

This project demonstrates how multiple specialized AI agents collaborate to triage incoming support tickets, search an internal knowledge base, and pause safely for **Human-in-the-Loop (HITL)** manager approval before executing high-stakes actions like issuing customer refunds.

---

## 🌟 Key Features

* **Multi-Agent Collaboration:** Separates responsibilities across specialized AI personas instead of relying on a single prompt.
* **Tool Use / Function Calling:** Equips agents with Python tools (`search_internal_kb` and `issue_refund_tool`) to fetch policies and simulate transactions.
* **Human-in-the-Loop (HITL) Safety Gate:** Automatically pauses execution before processing financial refunds, requiring explicit approval from a human manager in the UI or terminal.
* **Interactive Web Interface:** Built with **Streamlit** and `st.session_state` to preserve agent outputs across user approval clicks.

---

## 🤖 Agent Architecture

1. **Triage Agent (`Triage_Agent`)**
   * **Role:** Front-desk ticket analyzer.
   * **Task:** Reads incoming customer complaints, categorizes them (`Billing`, `Technical Bug`, or `General`), extracts key entities (Customer ID, refund amount), and summarizes the request.
2. **Knowledge Base Agent (`Knowledge_Base_Agent`)**
   * **Role:** Tier-1 support specialist.
   * **Task:** Uses the `search_internal_kb` tool to look up internal troubleshooting guides and company billing policies.
3. **Refund Specialist Agent (`Refund_Specialist_Agent`)**
   * **Role:** Tier-2 compensation handler.
   * **Task:** Triggered **only after** human manager approval to execute the `issue_refund_tool`.

---

## 🛠️ Tech Stack

* **Language:** Python 3.11+
* **Agent Framework:** Microsoft AutoGen (`autogen-agentchat`, `autogen-ext[openai]`)
* **LLM Model:** OpenAI `gpt-4o-mini`
* **Frontend UI:** Streamlit
* **Environment Management:** `python-dotenv`

---

## 📁 Project Structure

```text
Customer_Support_Desk/
├── .env                  # Stores your OPENAI_API_KEY (do not commit to GitHub)
├── support_desk.py       # Terminal/CLI version of the multi-agent workflow
├── app.py                # Streamlit web application with HITL approval buttons
└── README.md             # Project documentation