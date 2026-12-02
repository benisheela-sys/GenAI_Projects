Project Explanation
This project demonstrates how an AutoGen agent moves beyond pure text generation by connecting to an external Python tool, inspecting live web data, and streaming its workflow step by step.

1. Environment & Model Client Initialization
load_dotenv() reads OPENAI_API_KEY from your .env file into the runtime environment so sensitive credentials stay out of your source code.

OpenAIChatCompletionClient(model="gpt-4o-mini") creates an asynchronous client that automatically picks up OPENAI_API_KEY.

Wrapping the execution in a try...finally block ensures await model_client.close() always runs at exit, cleanly closing underlying HTTP connections.

2. Defining a Tool with Type Hints and Docstrings
In AutoGen, any Python function passed into tools=[...] becomes callable by the LLM:

Function Name (search_weather_news): Tells the model what action the function performs.

Type Hints (query: str -> str): AutoGen inspects these annotations to build a JSON schema defining required arguments and types.

Docstring: Serves as the tool's instructions to the LLM, explaining what query format to supply and what the function returns.

Inside the function, DDGS().text(query, max_results=5) fetches the top five DuckDuckGo results without needing an API key and formats their titles and snippets into a single string.

3. Configuring AssistantAgent
The AssistantAgent acts as the orchestrator between the user, the LLM, and the search tool:

reflect_on_tool_use=True: By default, an agent might stop right after executing a tool and return raw tool output. Enabling reflection forces a second LLM call where the model reads the DuckDuckGo snippets and writes a polished response.

system_message: Constrains the output structure to 3 short lines covering current conditions, short-term forecast/humidity/wind, and a notable weather news item or advisory.

model_client_stream=True: Instructs the model client to emit partial text chunks as tokens arrive rather than waiting for the complete response.

4. Event-Driven Execution with run_stream() and Console
Instead of await agent.run(...), which blocks until the entire task finishes, agent.run_stream(...) returns an asynchronous stream of typed events:

TextMessage: The initial user task containing the requested city.

ToolCallRequestEvent: The LLM deciding to call search_weather_news with a generated search query.

ToolCallExecutionEvent: The local execution of DDGS().text(...) and its returned snippets.

ModelClientStreamingChunkEvent: The final 3-line summary streaming token by token to the terminal via Console.