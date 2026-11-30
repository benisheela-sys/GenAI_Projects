import os
from datetime import datetime
import streamlit as st
from dotenv import load_dotenv
from crewai import Agent, Crew, Process, Task
from crewai.tools import tool
from crewai_tools import FileReadTool, SerperDevTool

# =====================================================================
# 1. Configuration & Constants
# =====================================================================
load_dotenv()

KB_PATH = os.path.join("data", "support_kb.txt")
ANSWERS_FILE = "answers.txt"

NOT_FOUND_MESSAGE = (
    "I'm sorry, I couldn't find information related to your query in our internal "
    "knowledge base. Please check the Web Search Assistant's response for general "
    "guidance, or reach out to our support team for further assistance."
)


# =====================================================================
# 2. Custom Tools
# =====================================================================
@tool("Append to Answers File")
def append_to_answers_file(formatted_entry: str) -> str:
    """Appends the user query and both agent answers to answers.txt."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    separator = "=" * 60
    log_block = f"\n{separator}\nLogged At: {timestamp}\n{separator}\n{formatted_entry.strip()}\n"

    with open(ANSWERS_FILE, "a", encoding="utf-8") as file:
        file.write(log_block)

    return f"Successfully appended the support log to {ANSWERS_FILE}."


# =====================================================================
# 3. CrewAI Agents, Tasks & Execution
# =====================================================================
def create_agents() -> tuple[Agent, Agent, Agent]:
    """Initializes and returns the three sequential support agents."""
    kb_tool = FileReadTool(file_path=KB_PATH)
    search_tool = SerperDevTool()

    assistant = Agent(
        role="Assistant",
        goal=(
            f"Answer the user's query strictly using the contents of {KB_PATH}. "
            "If the answer is missing from the file, return the polite fallback message."
        ),
        backstory=(
            "You are a courteous, detail-oriented customer support assistant. "
            f"You rely exclusively on the company's internal knowledge base ({KB_PATH}) "
            "and never guess or use outside knowledge. When an answer is not in the file, "
            f"you respond clearly with:\n'{NOT_FOUND_MESSAGE}'"
        ),
        tools=[kb_tool],
        verbose=True,
    )

    web_search_assistant = Agent(
        role="Web Search Assistant",
        goal="Search the web for accurate, up-to-date information to answer the user's query.",
        backstory=(
            "You are a helpful online research specialist who finds reliable, "
            "current solutions from the web to assist customers."
        ),
        tools=[search_tool],
        verbose=True,
    )

    entry_agent = Agent(
        role="Entry Agent",
        goal="Format the query and both answers cleanly, append them to answers.txt, and return both answers.",
        backstory=(
            "You are a meticulous documentation specialist who archives every support "
            "interaction into answers.txt without overwriting previous entries."
        ),
        tools=[append_to_answers_file],
        verbose=True,
    )

    return assistant, web_search_assistant, entry_agent


def create_tasks(
    user_query: str,
    assistant: Agent,
    web_search_assistant: Agent,
    entry_agent: Agent,
) -> list[Task]:
    """Creates the sequential tasks for the customer support crew."""
    task_direct_answer = Task(
        description=(
            f"1. Read the local knowledge base file ({KB_PATH}).\n"
            f"2. Look for an answer to this customer query: '{user_query}'\n"
            "3. STRICT RULE: Rely ONLY on facts explicitly stated in the file. "
            "Do NOT use general or outside knowledge.\n"
            f"4. If the answer is not present in the file, respond ONLY with:\n{NOT_FOUND_MESSAGE}"
        ),
        expected_output=(
            "A clear answer sourced strictly from the knowledge base, or the exact "
            "polite fallback message if the information is not available."
        ),
        agent=assistant,
    )

    task_web_answer = Task(
        description=(
            f"Search the web for the following customer support query and provide a clear, "
            f"helpful answer based on the search results:\n\nQuery: {user_query}"
        ),
        expected_output="A well-structured answer based on current web search results.",
        agent=web_search_assistant,
    )

    task_save_and_return = Task(
        description=(
            f"1. Combine the original query ('{user_query}'), the Assistant's answer, "
            "and the Web Search Assistant's answer using these headings:\n"
            "   - User Query\n"
            "   - Assistant Answer (Internal Knowledge Base)\n"
            "   - Web Search Assistant Answer\n"
            "2. Call the 'Append to Answers File' tool to save this formatted entry to answers.txt.\n"
            "3. Return both answers clearly."
        ),
        expected_output="Confirmation that the log was appended along with both answers.",
        agent=entry_agent,
        context=[task_direct_answer, task_web_answer],
    )

    return [task_direct_answer, task_web_answer, task_save_and_return]


def run_support_crew(user_query: str) -> dict[str, str]:
    """Runs the 3-agent sequential crew and returns both answers."""
    assistant, web_search_assistant, entry_agent = create_agents()
    tasks = create_tasks(user_query, assistant, web_search_assistant, entry_agent)

    crew = Crew(
        agents=[assistant, web_search_assistant, entry_agent],
        tasks=tasks,
        process=Process.sequential,
        verbose=True,
    )
    crew.kickoff()

    return {
        "assistant_answer": tasks[0].output.raw,
        "web_search_answer": tasks[1].output.raw,
    }


# =====================================================================
# 4. Streamlit User Interface
# =====================================================================
def render_ui() -> None:
    """Renders the Streamlit customer support application."""
    st.set_page_config(
        page_title="Multi-Agent Customer Support",
        page_icon="🤖",
        layout="wide",
    )

    st.title("🤖 Multi-Agent Customer Support")
    st.caption("Powered by CrewAI (Sequential Process) & Streamlit")
    st.divider()

    # Validate environment variables and knowledge base file
    if not os.getenv("OPENAI_API_KEY") or not os.getenv("SERPER_API_KEY"):
        st.error("Missing API keys. Please add `OPENAI_API_KEY` and `SERPER_API_KEY` to your `.env` file.")
        st.stop()

    if not os.path.exists(KB_PATH):
        st.error(f"Knowledge base not found. Please ensure `{KB_PATH}` exists in your project folder.")
        st.stop()

    # Query input form
    with st.form("support_form"):
        user_query = st.text_input(
            "How can we help you today?",
            placeholder="e.g., How do I reset my password?",
        )
        submitted = st.form_submit_button("Get Support", type="primary")

    if submitted:
        if not user_query.strip():
            st.warning("Please enter a question before submitting.")
            return

        with st.spinner("Consulting our support agents... Please wait."):
            try:
                results = run_support_crew(user_query.strip())
                assistant_reply = results["assistant_answer"]
                web_reply = results["web_search_answer"]

                st.success(f"Response complete! Saved to `{ANSWERS_FILE}`.")

                col1, col2 = st.columns(2, gap="large")

                with col1:
                    with st.container(border=True):
                        st.subheader("📚 Assistant (Knowledge Base)")
                        if "couldn't find information" in assistant_reply.lower():
                            st.info(assistant_reply)
                        else:
                            st.markdown(assistant_reply)

                with col2:
                    with st.container(border=True):
                        st.subheader("🌐 Web Search Assistant")
                        st.markdown(web_reply)

            except Exception as exc:
                st.error(f"Something went wrong while running the support crew: {exc}")


if __name__ == "__main__":
    render_ui()