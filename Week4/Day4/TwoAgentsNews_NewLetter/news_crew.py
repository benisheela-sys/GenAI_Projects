import os
from datetime import date
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process
from crewai_tools import SerperDevTool

# 1. Load environment variables
load_dotenv(override=True)

if not os.getenv("OPENAI_API_KEY") or not os.getenv("SERPER_API_KEY"):
    raise EnvironmentError(
        "Missing API keys. Please set OPENAI_API_KEY and SERPER_API_KEY."
    )

today = date.today().strftime("%B %d, %Y")

# 2. Initialize the web search tool
search_tool = SerperDevTool()

# 3. Define the Agents
researcher = Agent(
    role="Tech News Researcher",
    goal=f"Find today's ({today}) top 3 most important technology news stories.",
    backstory=(
        "You are an experienced tech journalist who only reports breaking tech news "
        "from today. You always include today's date in your web searches."
    ),
    tools=[search_tool],
    allow_delegation=False,
    verbose=True,
)

writer = Agent(
    role="Tech Newsletter Writer",
    goal="Turn the Researcher's 3 tech stories into a strict 5-line newsletter.",
    backstory=(
        "You are a concise editorial writer who follows formatting templates strictly. "
        "You never search the web—you work only from the research handed to you."
    ),
    tools=[],
    allow_delegation=False,
    verbose=True,
)

# 4. Define the Tasks
research_task = Task(
    description=(
        f"Search the web for the top 3 breaking technology news stories published on {today}. "
        "Ignore old articles from previous years. For each story, provide the headline and "
        "a 1-sentence summary."
    ),
    expected_output=(
        f"A list of 3 breaking tech news stories from {today}, each with a headline "
        "and a 1-sentence summary."
    ),
    agent=researcher,
)

write_task = Task(
    description=(
        "Using ONLY the 3 tech news stories provided in the context from the Researcher, "
        "write a newsletter following this exact 5-line structure:\n"
        "Line 1: Tech in 5 lines\n"
        "Line 2: 1. <first story, one concise sentence>\n"
        "Line 3: 2. <second story, one concise sentence>\n"
        "Line 4: 3. <third story, one concise sentence>\n"
        "Line 5: Why it matters: <one concise sentence>"
    ),
    expected_output=(
        "Exactly 5 lines separated by single newlines, matching this exact format with "
        "no extra blank lines, no markdown formatting, and no extra commentary:\n"
        "Tech in 5 lines\n"
        "1. <first story, one line>\n"
        "2. <second story, one line>\n"
        "3. <third story, one line>\n"
        "Why it matters: <one line>"
    ),
    agent=writer,
    context=[research_task],
)

# 5. Assemble and Run the Crew
news_crew = Crew(
    agents=[researcher, writer],
    tasks=[research_task, write_task],
    process=Process.sequential,
    verbose=True,
)

if __name__ == "__main__":
    result = news_crew.kickoff()
    print("\n================ FINAL OUTPUT ================\n")
    print(result.raw.strip())