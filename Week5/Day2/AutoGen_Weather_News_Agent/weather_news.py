import asyncio
import os
from dotenv import load_dotenv
from ddgs import DDGS
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.ui import Console
from autogen_ext.models.openai import OpenAIChatCompletionClient

# Load environment variables from .env file
load_dotenv()


def search_weather_news(query: str) -> str:
    """Search the web for current weather and latest weather news for a city.

    Args:
        query: The search query, such as '<city> current weather news'.

    Returns:
        A formatted string of the top search results with titles and snippets.
    """
    results = DDGS().text(query, max_results=5)
    if not results:
        return "No weather results found."

    formatted = []
    for item in results:
        title = item.get("title", "")
        body = item.get("body", "")
        formatted.append(f"- {title}: {body}")
    return "\n".join(formatted)


async def main() -> None:
    if not os.getenv("OPENAI_API_KEY"):
        raise ValueError("OPENAI_API_KEY not found. Check your .env file.")

    model_client = OpenAIChatCompletionClient(model="gpt-4o-mini")

    try:
        agent = AssistantAgent(
            name="weather_news_agent",
            model_client=model_client,
            tools=[search_weather_news],
            reflect_on_tool_use=True,
            model_client_stream=True,
            system_message=(
                "You are a concise Weather News agent. "
                "Always use the search_weather_news tool to look up the current weather "
                "and any notable weather news for the requested city. "
                "Reply in EXACTLY 3 short lines:\n"
                "Line 1: Current temperature and sky/weather conditions.\n"
                "Line 2: Short-term forecast or humidity/wind note.\n"
                "Line 3: One brief weather news highlight or advisory."
            ),
        )

        city = input("Enter a city: ").strip()
        if not city:
            print("No city provided.")
            return

        await Console(
            agent.run_stream(
                task=f"Get the current weather and weather news for {city}."
            )
        )
    finally:
        await model_client.close()


if __name__ == "__main__":
    asyncio.run(main())