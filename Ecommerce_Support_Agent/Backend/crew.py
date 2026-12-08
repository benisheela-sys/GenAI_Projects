import re
from openai import OpenAI
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process
from Backend.db import save_history, get_session_history, get_session_messages
from Backend.tools import (
    get_product_categories,
    check_product_stock,
    get_session_tools,
    cancel_order,
    check_order_status,
    read_faq_document,
    send_escalation_email,
)

load_dotenv()

try:
    from langsmith import traceable
    from langsmith.wrappers import wrap_openai
    openai_client = wrap_openai(OpenAI())
except ImportError:
    openai_client = OpenAI()

    def traceable(**kwargs):
        def decorator(fn):
            return fn
        return decorator


POLITE_PHRASES = {
    "hi", "hello", "hey", "thanks", "thank you", "thank u", "thx", "ok", "okay", "bye", "goodbye"
}


def is_in_domain(text: str, history_context: str = "") -> bool:
    """Input guardrail: allows cosmetic e-commerce, shipping, delivery, returns, orders, customer names/details, and follow-up replies."""
    cleaned = text.strip()
    cleaned_lower = cleaned.lower()
    cleaned_phone = re.sub(r"[\s\-]", "", cleaned)
    is_phone = bool(re.match(r"^(?:\+91|91|0)?[6-9]\d{9}$", cleaned_phone))
    is_intro = bool(re.match(r"^(hi|hello|hey)?\s*(i\s*am|iam|i'm|my\s+name\s+is|this\s+is)\b", cleaned_lower))
    is_plain_name = bool(history_context.strip()) and bool(re.match(r"^[A-Za-z][A-Za-z\s\.]{1,40}$", cleaned)) and len(cleaned.split()) <= 4

    if (
        cleaned_lower in POLITE_PHRASES
        or is_intro
        or is_plain_name
        or cleaned.upper().startswith("ORD-")
        or bool(re.match(r"^(?=.*\d)[A-Za-z]{1,4}-?[A-Za-z0-9]+$", cleaned))
        or ("@" in cleaned and " " not in cleaned)
        or is_phone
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
                    "returns, refunds, damaged items, cancellations, payments, billing, store FAQs, "
                    "greetings, user self-introductions, customer details (such as a person's name like 'John Brito', "
                    "email, or phone number), customer support escalations, OR a direct answer to the assistant's previous question."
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
                    "on-topic e-commerce customer support response (covering products, carts, orders, "
                    "shipping, delivery, returns, cancellations, FAQs, greetings, polite closings, or escalations) "
                    "that does NOT answer unrelated topics like coding, politics, or general trivia?"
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


@traceable(name="CosmeticSupportCrew", run_type="chain")
def run_support_crew(session_id: str, user_message: str) -> str:
    history_context = get_session_history(session_id)

    # 1. Input Guardrail
    if not is_in_domain(user_message, history_context):
        refusal = "I can only assist with cosmetic products, orders, store FAQs, and customer support escalations."
        save_history(session_id, "USER", user_message)
        save_history(session_id, "AGENT", refusal)
        return refusal

    # 1b. Fast-path for pure greetings / self-introductions
    cleaned_lower = user_message.strip().lower()
    pure_intro = re.match(
        r"^(?:hi|hello|hey)?\s*(?:i\s*am|iam|i'm|my\s+name\s+is|this\s+is)\s+([a-zA-Z]+)[.!]?$",
        cleaned_lower,
    )
    if cleaned_lower in {"hi", "hello", "hey"} or pure_intro:
        name = pure_intro.group(1).capitalize() if pure_intro else ""
        greeting = (
            f"Hello {name}! Welcome to our cosmetic store. How can I help you today—would you like to "
            "browse products, check an existing order, or ask a store question?"
            if name
            else "Hello! Welcome to our cosmetic store. How can I help you today—would you like to "
            "browse products, check an existing order, or ask a store question?"
        )
        save_history(session_id, "USER", user_message)
        save_history(session_id, "AGENT", greeting)
        return greeting

    # 2. Define Agents
    session_tools = get_session_tools(session_id)

    order_agent = Agent(
        role="Order Agent",
        goal=(
            "Help customers browse product categories, search cosmetic products, manage their cart "
            "(view, remove, clear), verify order status and expected delivery, cancel confirmed orders, "
            "and finalize orders + generate bills."
        ),
        backstory=(
            "You manage product categories, product search, cart management, order tracking, cancellations, and billing. "
            "Whenever a customer asks about order status or expected delivery, ALWAYS call 'Check Order Status' "
            "using their OrderID or Email ID. When a customer asks to cancel an order, call 'Cancel Order' with their OrderID."
        ),
        tools=[
            get_product_categories,
            check_product_stock,
            *session_tools,
            cancel_order,
            check_order_status,
            read_faq_document,
        ],
        llm="gpt-4o-mini",
        verbose=True,
    )

    support_agent = Agent(
        role="Support Agent",
        goal="Answer store FAQs strictly from FAQ_Questions.txt and escalate customer complaints via email with reassuring feedback.",
        backstory="You are a polite cosmetic store support specialist who never invents policies outside FAQ_Questions.txt.",
        tools=[read_faq_document, send_escalation_email],
        llm="gpt-4o-mini",
        verbose=True,
    )

    # 3. Define Task
    support_task = Task(
        description=(
            f"Active Session ID: {session_id}\n\n"
            f"Recent Conversation History:\n{history_context}\n\n"
            f"Current User Message: {user_message}\n\n"
            "Rules:\n"
            "0. GREETINGS & INTRODUCTIONS: If the user only greets you, introduces themselves, or says thank you, "
            "reply politely and briefly. DO NOT mention carts, products, or generating a bill.\n"
            "1. CATEGORY BROWSING & PRODUCT SEARCH:\n"
            "   - GENERAL LIST REQUEST (e.g., 'list products', 'show products', 'what do you sell'): "
            "DO NOT list all products. Delegate to Order Agent to call 'Get Product Categories', "
            "show the available categories as a bullet list, and ask the user which category they would like to browse.\n"
            "   - CATEGORY SELECTED (e.g., 'Face Care', 'Hair Care', 'Lip Care', 'Eye Care'): "
            "Delegate to Order Agent to call 'Check Product Stock' with that category and display ONLY that category's "
            "products in the 4-column Markdown table (Rule 6), asking the user to enter quantities and click 'Add Selected to Cart'.\n"
            "   - SPECIFIC PRODUCT REQUEST (e.g., 'serum', 'hair oil', 'lip balm', 'toner'): "
            "Do NOT ask for a category. Delegate to Order Agent to call 'Check Product Stock' with that keyword "
            "and display ONLY the matching products in the 4-column Markdown table (Rule 6).\n"
            "2. CART MANAGEMENT & FINALIZING/UPDATING A BILL:\n"
            "   - If the user asks to remove an item or clear their cart, delegate to Order Agent to call 'Remove From Cart' or 'Clear Cart'.\n"
            "   - Do NOT call 'Finalize Cart And Generate Bill' until the user confirms they do not want to add more items.\n"
            "   - If the user ALREADY finalized an order in this session and adds more items, call 'Append Cart To Last Order' "
            "directly without asking for an Order Number, Name, Email, or Phone Number.\n"
            "3. BILLING DETAILS REQUIRED (NEW ORDERS ONLY): Before finalizing a new cart order, "
            "ask ONLY for these three details in a numbered list:\n"
            "   1. Customer Name\n"
            "   2. Email ID\n"
            "   3. Valid 10-digit Indian Mobile Number (starting with 6-9)\n"
            "NEVER ask for a previous Order Number or any other information. "
            "Do NOT call 'Finalize Cart And Generate Bill' until all three details are provided.\n"
            "4. FAQs & ESCALATIONS: Delegate to the Support Agent. For policy/return/claim questions, "
            "ALWAYS call 'Read FAQ Document' and answer STRICTLY from FAQ_Questions.txt. "
            "For any complaint, delivery issue, or escalation request, the Support Agent MUST actually call "
            "'Send Escalation Email' before telling the user the issue has been escalated. "
            "NEVER claim an email was sent unless 'Send Escalation Email' returns SUCCESS.\n"
            "5. ORDER STATUS, EXPECTED DELIVERY & CANCELLATIONS:\n"
            "   - ALWAYS delegate order status, delivery timing, and cancellation requests to the Order Agent.\n"
            "   - For status/delivery queries with an OrderID or Email ID (in current message or history), "
            "call 'Check Order Status' and ALWAYS display the exact Expected Delivery Date returned.\n"
            "   - For cancellation requests (e.g., 'cancel order ORD-XXXXXX'), call 'Cancel Order' with the OrderID. "
            "If no OrderID was provided, ask the user for their OrderID first.\n"
            "   - If the user only provides their name with no OrderID or Email ID, ask for their Order Number or Email ID.\n"
            "6. FORMATTING: Whenever displaying available products or alternatives, ALWAYS call 'Check Product Stock' first "
            "and copy the EXACT ProductID, Product Name, Unit Price, and Available Quantity from the tool output—NEVER invent, "
            "guess, or renumber Product IDs. Format them as a 4-column Markdown table:\n"
            "| Product ID | Product Name | Unit Price | Available Quantity |\n"
            "| P0001 | Rosemary Water for Hair (200 ml) | ₹450 | 49 |\n"
            "Do NOT add an Action column or URL links. "
            "For existing order details, format products as | Product Name | Unit Price | Quantity | Total Amount |.\n"
            "7. DAMAGED / WRONG PRODUCT CLAIMS:\n"
            "   - Check the order's Status in the database (or conversation history).\n"
            "   - If Status is NOT 'Delivered' (e.g., 'Confirmed', 'Shipped', or 'Out for Delivery'), "
            "inform the customer that records show the order is still '<Status>' and ask them to confirm if they already received it.\n"
            "   - If Status IS 'Delivered' (or they confirm receipt), delegate to Support Agent to check FAQ_Questions.txt, "
            "call 'Send Escalation Email' with customer name, email, OrderID, and damaged product details, "
            "and give warm, reassuring confirmation once the email succeeds."
        ),
        expected_output="A helpful, polite, domain-restricted response formatted with Markdown tables.",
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

    # 6. Persist Long-Term Memory in SQLite
    save_history(session_id, "USER", user_message)
    save_history(session_id, "AGENT", result)

    return result