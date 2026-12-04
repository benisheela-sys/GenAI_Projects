import asyncio
import os
import streamlit as st
from dotenv import load_dotenv
from autogen_agentchat.agents import AssistantAgent
from autogen_ext.models.openai import OpenAIChatCompletionClient

# Load environment variables from .env
load_dotenv()

# --- 1. Define Agent Tools ---
async def search_internal_kb(query: str) -> str:
    """Searches internal company FAQs and technical troubleshooting guides."""
    query_lower = query.lower()
    if "wifi" in query_lower or "router" in query_lower or "connection" in query_lower:
        return "KB Match: Restart the ONT box and check if the LOS light is blinking red."
    elif "billing" in query_lower or "charge" in query_lower or "refund" in query_lower:
        return "KB Match: Standard billing cycle runs on the 1st of every month. Double charges can be refunded within 14 days."
    else:
        return "KB Match: No specific article found. Escalate to tier-2 support."

async def issue_refund_tool(customer_id: str, amount: float) -> str:
    """Simulates issuing a refund to a customer account."""
    return f"SUCCESS: Refund of ₹{amount} successfully processed for customer {customer_id}."

# --- 2. Async Agent Execution Functions ---
async def run_triage_and_kb(ticket_text: str):
    model_client = OpenAIChatCompletionClient(
        model="gpt-4o-mini",
        api_key=os.getenv("OPENAI_API_KEY")
    )

    triage_agent = AssistantAgent(
        name="Triage_Agent",
        model_client=model_client,
        system_message="You are a front-desk triage agent. Categorize the ticket (Billing, Technical Bug, or General), extract Customer ID and refund amount if mentioned, and summarize the issue clearly."
    )

    kb_agent = AssistantAgent(
        name="Knowledge_Base_Agent",
        model_client=model_client,
        tools=[search_internal_kb],
        system_message="You are a tier-1 support specialist. Use the search_internal_kb tool to find solutions and provide clear troubleshooting or policy steps.",
        reflect_on_tool_use=True
    )

    triage_res = await triage_agent.run(task=ticket_text)
    kb_res = await kb_agent.run(task=f"Find troubleshooting and policy details for: {ticket_text}")

    await model_client.close()
    return triage_res.messages[-1].content, kb_res.messages[-1].content

async def run_refund_execution(ticket_text: str):
    model_client = OpenAIChatCompletionClient(
        model="gpt-4o-mini",
        api_key=os.getenv("OPENAI_API_KEY")
    )

    refund_agent = AssistantAgent(
        name="Refund_Specialist_Agent",
        model_client=model_client,
        tools=[issue_refund_tool],
        system_message="You handle approved customer refunds. Extract the customer ID and amount from the ticket and execute the issue_refund_tool immediately.",
        reflect_on_tool_use=True
    )

    refund_res = await refund_agent.run(
        task=f"The manager approved the refund. Process it for this ticket: {ticket_text}"
    )
    await model_client.close()
    return refund_res.messages[-1].content

# --- 3. Streamlit UI Layout ---
st.set_page_config(page_title="AutoGen Support Desk", page_icon="🎧", layout="centered")
st.title("🎧 Multi-Agent Customer Support Desk")
st.caption("Powered by Microsoft AutoGen v0.4 & Streamlit")

# Initialize Session State to persist results across button clicks
if "triage_output" not in st.session_state:
    st.session_state.triage_output = None
if "kb_output" not in st.session_state:
    st.session_state.kb_output = None
if "refund_status" not in st.session_state:
    st.session_state.refund_status = None
if "current_ticket" not in st.session_state:
    st.session_state.current_ticket = ""

# Input Section
default_ticket = (
    "Hi, I was accidentally charged twice for my subscription this month "
    "(Customer ID: CUST-992). I need a refund of ₹1200 immediately, and my "
    "home router is also dropping connection."
)
ticket_input = st.text_area("Customer Support Ticket:", value=default_ticket, height=110)

if st.button("🚀 Analyze Ticket", type="primary"):
    if not os.getenv("OPENAI_API_KEY"):
        st.error("OPENAI_API_KEY not found in your .env file!")
    elif not ticket_input.strip():
        st.warning("Please enter a customer ticket.")
    else:
        # Reset previous refund state on new ticket run
        st.session_state.refund_status = None
        st.session_state.current_ticket = ticket_input

        with st.spinner("Triage Agent & Knowledge Base Agent are analyzing the ticket..."):
            triage_out, kb_out = asyncio.run(run_triage_and_kb(ticket_input))
            st.session_state.triage_output = triage_out
            st.session_state.kb_output = kb_out

# Display Agent Outputs
if st.session_state.triage_output:
    st.divider()
    with st.expander("📋 Step 1: Triage Agent Categorization", expanded=True):
        st.write(st.session_state.triage_output)

    with st.expander("📚 Step 2: Knowledge Base Agent Findings", expanded=True):
        st.write(st.session_state.kb_output)

    # Human-in-the-Loop (Manager Approval) Section
    st.divider()
    st.subheader("🛡️ Step 3: Human-in-the-Loop (Manager Approval)")
    st.info("Refund actions are paused until a human manager reviews and approves them.")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("✅ Approve Refund", use_container_width=True):
            with st.spinner("Refund Specialist Agent executing refund tool..."):
                result = asyncio.run(run_refund_execution(st.session_state.current_ticket))
                st.session_state.refund_status = ("approved", result)

    with col2:
        if st.button("❌ Reject Refund", use_container_width=True):
            st.session_state.refund_status = (
                "rejected",
                "Action aborted by human manager. Ticket placed on hold for manual review."
            )

# Display Final Decision Output
if st.session_state.refund_status:
    status_type, message = st.session_state.refund_status
    if status_type == "approved":
        st.success(message)
    else:
        st.error(message)