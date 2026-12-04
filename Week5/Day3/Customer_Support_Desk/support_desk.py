import asyncio
import os
from dotenv import load_dotenv
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.ui import Console
from autogen_ext.models.openai import OpenAIChatCompletionClient

# Load environment variables from .env
load_dotenv()

# Define mock tools for the Knowledge Base and Refund System
async def search_internal_kb(query: str) -> str:
    """Searches internal company FAQs and technical troubleshooting guides."""
    query_lower = query.lower()
    if "wifi" in query_lower or "router" in query_lower:
        return "KB Match: Restart the ONT box and check if the LOS light is blinking red."
    elif "billing" in query_lower or "charge" in query_lower:
        return "KB Match: Standard billing cycle runs on the 1st of every month. Double charges can be refunded within 14 days."
    else:
        return "KB Match: No specific article found. Escalate to tier-2 support."

async def issue_refund_tool(customer_id: str, amount: float) -> str:
    """Simulates issuing a refund to a customer account."""
    return f"SUCCESS: Refund of ₹{amount} successfully processed for customer {customer_id}."

async def main():
    # 1. Initialize the LLM Model Client
    model_client = OpenAIChatCompletionClient(
        model="gpt-4o-mini",
        api_key=os.getenv("OPENAI_API_KEY")
    )

    # 2. Define the Triage Agent
    triage_agent = AssistantAgent(
        name="Triage_Agent",
        model_client=model_client,
        system_message="You are a front-desk triage agent. Your job is to read customer support tickets, categorize them (Billing, Technical Bug, or General), and route them to the correct workflow step."
    )

    # 3. Define the Knowledge Base Agent with search tool access
    kb_agent = AssistantAgent(
        name="Knowledge_Base_Agent",
        model_client=model_client,
        tools=[search_internal_kb],
        system_message="You are a tier-1 support specialist. Use the search_internal_kb tool to find solutions for customer issues and provide clear troubleshooting steps.",
        reflect_on_tool_use=True
    )

    # 4. Define the Refund & Actions Agent with human approval safety checks
    refund_agent = AssistantAgent(
        name="Refund_Specialist_Agent",
        model_client=model_client,
        tools=[issue_refund_tool],
        system_message="You handle customer compensation. Whenever a refund is requested, you must present the details clearly. Note: High-value actions require human approval."
    )

    # 5. Simulate a customer ticket input
    customer_ticket = "Hi, I was accidentally charged twice for my subscription this month (Customer ID: CUST-992). I need a refund of ₹1200 immediately, and my home router is also dropping connection."

    print("--- STARTING CUSTOMER SUPPORT SIMULATION ---")
    print(f"Incoming Ticket: {customer_ticket}\n")

    # Run the triage agent first to analyze the ticket
    print("[1] Triage Agent analyzing ticket...")
    triage_result = await triage_agent.run(task=customer_ticket)
    print(triage_result.messages[-1].content)
    print("-" * 50)

    # Run the KB agent to address technical troubleshooting
    print("[2] Knowledge Base Agent looking up technical fixes...")
    kb_result = await kb_agent.run(task=f"Find troubleshooting for: {customer_ticket}")
    print(kb_result.messages[-1].content)
    print("-" * 50)

    # Simulate Human-in-the-Loop Check before executing the refund tool
    print("[3] Human-in-the-Loop Safety Check:")
    approval = input("Manager Approval Required: Do you approve issuing the ₹1200 refund? (yes/no): ").strip().lower()

    if approval == "yes":
        print("[4] Executing refund tool...")
        refund_result = await refund_agent.run(task="Execute refund of ₹1200 for customer CUST-992 using the issue_refund_tool.")
        print(refund_result.messages[-1].content)
    else:
        print("[4] Action aborted by human manager. Ticket placed on hold.")

    # Clean up model client connection
    await model_client.close()

if __name__ == "__main__":
    asyncio.run(main())