CrewAI Travel Planner Agent

A beginner-friendly Python project that introduces CrewAI by building a single AI agent. When you run the script and type in a city name, the Travel Planner agent researches and recommends 3 must-visit places with descriptions and tips on the best time to go.

Features

Single-File Architecture: Everything lives cleanly in travel_planner.py.

Interactive CLI: Prompts the user for any city using Python's built-in input().

Structured AI Output: Uses a CrewAI Agent, Task, and Crew to return a formatted numbered list of exactly 3 places.

Secure Configuration: Loads your OpenAI API key and model name from a .env file using python-dotenv—no hard-coded secrets.

Verbose Execution: Displays the agent's step-by-step reasoning in the terminal so you can see how CrewAI works under the hood.

Project Structure

my-travel-agent/
├── .env                # Stores your secret OPENAI_API_KEY and MODEL (do not commit)
├── .gitignore          # Prevents .env and venv/ from being pushed to Git
├── README.md           # Project documentation
├── travel_planner.py   # Main Python script containing the Agent, Task, and Crew
└── venv/               # Local Python virtual environment


Prerequisites

Before you start, make sure you have:

Python 3.10, 3.11, or 3.12 installed.

Check your version by running python --version in your terminal.

(Note: Newer versions like Python 3.13/3.14 may cause package build errors with CrewAI dependencies.)

An OpenAI API Key with available credits. You can create one from the OpenAI Platform.

Step-by-Step Setup

1. Create and Activate a Virtual Environment

Keeping your project in a virtual environment prevents package conflicts with other Python projects.

# Create the virtual environment
python -m venv venv


Activate it based on your operating system:

Windows (PowerShell):

.\venv\Scripts\Activate.ps1


Windows (Command Prompt):

venv\Scripts\activate.bat


macOS / Linux:

source venv/bin/activate


Once active, you should see (venv) at the beginning of your terminal prompt.

2. Install Dependencies

Upgrade pip first, then install crewai and python-dotenv:

python -m pip install --upgrade pip
pip install crewai python-dotenv


3. Configure Environment Variables

Create a file named .env in the root of your project folder and add your OpenAI API key and preferred model:

OPENAI_API_KEY=sk-your-actual-openai-api-key-here
MODEL=openai/gpt-4o-mini


Security Tip: Never share your .env file or commit it to GitHub. Create a .gitignore file in the same folder and add the following lines:

.env
venv/
__pycache__/


How to Run

With your virtual environment activated, run:

python travel_planner.py


Example Interaction

Enter a city you want to visit: Tokyo

Planning your trip to Tokyo...

[CrewAI verbose agent logs appear here...]

=== Your Top 3 Places to Visit ===
1. Senso-ji Temple
   Tokyo's oldest Buddhist temple is located in the historic Asakusa district and features the iconic Kaminarimon Gate. Walking along Nakamise-dori lets you sample traditional snacks and shop for local crafts.
   Best time to go: Early morning before 8:00 AM to avoid large crowds.

2. Shibuya Crossing
   Known as the busiest pedestrian intersection in the world, Shibuya Crossing captures the electric energy of modern Tokyo. Surrounded by neon billboards and shopping centers, it is an unforgettable urban experience.
   Best time to go: Just after sunset when the neon lights are at their brightest.

3. Meiji Jingu Shrine
   Set inside a peaceful forested park right next to bustling Harajuku, this Shinto shrine offers a quiet escape into nature. Towering torii gates and serene walking paths make it a cultural highlight.
   Best time to go: Mid-morning on a weekday for a calm atmosphere.


How the Code Works

travel_planner.py follows the core CrewAI workflow:

Environment Loading (load_dotenv()): Reads OPENAI_API_KEY and MODEL from .env into Python's environment variables. If MODEL is omitted, it defaults to openai/gpt-4o-mini.

User Input: Captures the target city with input() and ensures it is not blank.

Agent (travel_planner): Defines the AI's persona using a role, goal, and backstory, attaches the llm, and enables verbose=True.

Task (suggest_places_task): Gives the agent a clear description (asking for 3 places in the chosen city) and an expected_output (defining the exact format of the response).

Crew (travel_crew): Connects the agent and task into an executable workflow.

Execution (travel_crew.kickoff()): Runs the crew and prints the final generated itinerary.

