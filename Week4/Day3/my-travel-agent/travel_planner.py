import os
from dotenv import load_dotenv
from crewai import Agent, Task, Crew

# 1. Load environment variables from the .env file
load_dotenv()

if not os.getenv("OPENAI_API_KEY"):
    raise ValueError("OPENAI_API_KEY not found. Please set it in your .env file.")

MODEL = os.getenv("MODEL")

# 2. Ask the user for a city
city = input("Enter a city you want to visit: ").strip()

if not city:
    print("You must enter a city name to continue.")
    exit()

# 3. Define the Travel Planner Agent
travel_planner = Agent(
    role="You are an experienced local travel planner who curates memorable city itineraries.",
    goal="Recommend the best must-visit attractions in any given city so travelers make the most of their trip.",
    backstory=(
        "You have spent over a decade exploring cities around the world and writing "
        "practical travel guides. You know how to balance famous landmarks with "
        "authentic local spots that every visitor should see."
    ),
    llm=MODEL,
    verbose=True,
)

# 4. Define the Task for the Agent
suggest_places_task = Task(
    description=(
        f"Suggest exactly 3 great places to visit in {city}. "
        "For each place, explain what makes it special and the best time of day to visit."
    ),
    expected_output=(
        "A numbered list of exactly 3 places. Each item must include the place name, "
        "a 2-sentence description of why it is worth visiting, and a short tip on the best time to go."
    ),
    agent=travel_planner,
)

# 5. Assemble the Crew
travel_crew = Crew(
    agents=[travel_planner],
    tasks=[suggest_places_task],
    verbose=True,
)

# 6. Run the Crew and print the final result
print(f"\nPlanning your trip to {city}...\n")
result = travel_crew.kickoff()

print("\n=== Your Top 3 Places to Visit ===")
print(result)