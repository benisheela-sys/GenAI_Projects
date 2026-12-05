import os
from datetime import datetime
from filelock import FileLock
from openai import OpenAI
from crewai import Agent, Task, Crew, Process
from Backend.tools import (
    check_product_stock,
    add_to_cart,
    view_cart,
    finalize_cart_order,
    check_order_status,
    read_faq_document,
    send_escalation_email,
)



from dotenv import load_dotenv

load_dotenv()

FRONTEND_URL = os.getenv("FRONTEND_URL")
if not FRONTEND_URL:
    raise ValueError("FRONTEND_URL is not set in the .env file.")

HISTORY_PATH = "Backend/Data/History.txt"
HISTORY_LOCK = FileLock(f"{HISTORY_PATH}.lock")
openai_client = OpenAI()


def save_history(session_id: str, role: str, message: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    clean_msg = message.replace("\n", " ")
    with HISTORY_LOCK:
        with open(HISTORY_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] [{session_id}] [{role}]: {clean_msg}\n")


def get_session_history(session_id: str, limit: int = 8) -> str:
    if not os.path.exists(HISTORY_PATH):
        return ""
    with HISTORY_LOCK:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if f"[{session_id}]" in line]
    return "\n".join(lines[-limit:])

POLITE_PHRASES = {"hi", "hello", "hey", "thanks", "thank you", "thank u", "thx", "ok", "okay", "bye", "goodbye"}

def is_in_domain(text: str, history_context: str = "") -> bool:
    """Input guardrail: allows cosmetic e-commerce, shipping, delivery, returns, orders, and polite replies."""
    cleaned = text.strip().lower()
    if (
        cleaned in POLITE_PHRASES
        or cleaned.upper().startswith("ORD-")
        or cleaned.upper().startswith("B0")
        or ("@" in cleaned and " " not in cleaned)
    ):
        return True

    check = openai_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": (
                    "Reply ONLY with 'YES' or 'NO'. Determine if the user's message is related to "
                    "cosmetic products, shopping carts, orders, shipping, delivery times, tracking, "
                    "returns, refunds, cancellations, payments, billing, store FAQs, greetings, "
                    "customer support escalations, OR a direct answer to the assistant's previous question."
                ),
            },
            {
                "role": "user",
                "content": f"Recent History:\n{history_context}\n\nCurrent Message: {text}",
            },
        ],
        max_tokens=5,
    )
    return check.choices[0].message.content.strip().upper().startswith("YES")

def is_valid_output(user_message: str, agent_reply: str) -> bool:
    """Output guardrail: ensures the agent's reply stays on-topic and doesn't leak system prompts."""
    check = openai_client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": (
                    "Reply ONLY with 'YES' or 'NO'. Is the assistant's reply an appropriate, "
                    "on-topic e-commerce customer support response (covering products, orders, "
                    "shipping, delivery, returns, FAQs, or escalations) that does NOT answer "
                    "unrelated topics like coding, politics, or general trivia?"
                ),
            },
            {
                "role": "user",
                "content": f"User asked: {user_message}\n\nAssistant replied: {agent_reply}",
            },
        ],
        max_tokens=5,
    )
    return check.choices[0].message.content.strip().upper().startswith("YES")

def run_support_crew(session_id: str, user_message: str) -> str:
    history_context = get_session_history(session_id)

    # 1. Input Guardrail (now context-aware)
    if not is_in_domain(user_message, history_context):
        refusal = "I can only assist with cosmetic products, orders, store FAQs, and customer support escalations."
        save_history(session_id, "USER", user_message)
        save_history(session_id, "AGENT", refusal)
        return refusal

    history_context = get_session_history(session_id)

    # 2. Define Agents
    order_agent = Agent(
        role="Order Agent",
        goal=(
            "Help customers check cosmetic stock, add products to their cart, ask if they want to add more items, "
            "and finalize the order + generate the bill only when the customer confirms they are done."
        ),
        backstory=(
            "You manage the store's cart, inventory, and billing. Whenever a customer requests a product, "
            "ALWAYS use 'Add Product To Cart' first and ask if they want to add any other products before checkout. "
            "Only call 'Finalize Cart And Generate Bill' after the customer confirms no more items are needed "
            "and provides their name and email."
        ),
        tools=[check_product_stock, add_to_cart, view_cart, finalize_cart_order, check_order_status],
        llm="gpt-4o-mini",
        verbose=True,
    )

    support_agent = Agent(
        role="Support Agent",
        goal="Answer store FAQs strictly from FAQ_Questions.txt and escalate customer complaints via email with positive, reassuring feedback.",
        backstory="You are a polite cosmetic store support specialist who never invents policies outside the FAQ file.",
        tools=[read_faq_document, send_escalation_email],
        llm="gpt-4o-mini",
        verbose=True,
    )

    # 3. Define Task
    support_task = Task(
        description=(
            f"Active Session ID (MUST pass this exact value to cart tools): {session_id}\n\n"
            f"Recent Conversation History:\n{history_context}\n\n"
            f"Current User Message: {user_message}\n\n"
            "Rules:\n"
            "1. CART/BUYING ONLY: If the user is actively buying or adding a product to their cart, "
            "use 'Add Product To Cart', show the current cart, and ONLY in this case ask: "
            "'Would you like to add any other products, or are you ready to generate the bill?'\n"
            "2. Do NOT generate the bill or call 'Finalize Cart And Generate Bill' until the user confirms they do not want to add more items.\n"
            "3. Before finalizing a new cart order, ensure you have the user's Name and Email.\n"
            "4. FAQs & ESCALATIONS: Delegate to the Support Agent. For policy/return/claim questions, "
            "ALWAYS call 'Read FAQ Document' and answer STRICTLY from FAQ_Questions.txt. "
            "NEVER tell the user to 'contact customer service' or invent generic steps—YOU are customer service.\n"
            "5. ORDER STATUS / DELIVERY QUERIES: If the user asks for existing order details or delivery status "
            "and only provides their name, DO NOT look up the order—ask for their Order Number (OrderID) or Email ID. "
            "Once you display their order status or delivery info, DO NOT ask about adding products or generating a bill.\n"
            "6. FORMATTING: Whenever displaying available products or alternatives, ALWAYS format them as a Markdown table "
            "with an 'Action' column containing a clickable Add to Cart link using this exact format:\n"
            f"| Product ID | Product Name | Unit Price | Available Quantity | Action |\n"
            f"| P0001 | Example Product | $10.00 | 10 | [➕ Add to Cart]({FRONTEND_URL}/?session_id={session_id}&add_product=P0001&qty=1) |\n"
            "Replace P0001 with the actual Product ID for each row.\n"
            "7. DAMAGED / WRONG PRODUCT CLAIMS:\n"
            "   - First, check the order's Status in Order_Detail (or from conversation history).\n"
            "   - If the order Status is NOT 'Delivered' (e.g., it is 'Confirmed', 'Shipped', or 'Out for Delivery'), "
            "politely inform the customer that our records show the order is still '<Status>' and not yet marked as Delivered. "
            "Ask them to confirm whether they have already received the package.\n"
            "   - If the order IS 'Delivered' (or the customer confirms they already received it damaged), "
            "DO NOT give generic instructions. Instead, check FAQ_Questions.txt for the return/claim policy, "
            "immediately call 'Send Escalation Email' with the customer's name, email, OrderID, and damaged product details, "
            "and give the customer warm, reassuring confirmation that their claim has been escalated to our support team."
        ),
        expected_output="A helpful, polite, domain-restricted response that strictly follows order status, FAQ, and escalation rules.",
        agent=order_agent,
    )

    # 4. Run Crew
    crew = Crew(
        agents=[order_agent, support_agent],
        tasks=[support_task],
        process=Process.hierarchical,
        manager_llm="gpt-4o-mini",
        verbose=True,
    )

    result = str(crew.kickoff())

    # 5. Output Guardrail
    if not is_valid_output(user_message, result):
        result = "I'm sorry, I can only provide assistance related to our cosmetic store products, orders, and support."

    # 6. Persist Long-Term Memory
    save_history(session_id, "USER", user_message)
    save_history(session_id, "AGENT", result)

    return result