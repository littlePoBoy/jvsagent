from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool
import time

@tool
def get_weather(city:str) -> str:
  """Get weather for a given city."""
  return f"It's always sunny in {city}!"

model = ChatOpenAI(
   model="doubao-seed-evolving",
   base_url="https://ark.cn-beijing.volces.com/api/v3",
   api_key="82a815fa-299b-4c5a-8dbf-81c78c7bd959",
   max_retries=0,
   max_tokens=100,
   timeout=15,
)


agent = create_agent(
  model=model,
  tools=[get_weather],
  system_prompt="You are a helpful assistant",
  response_format=
)

start = time.time()
result = agent.invoke(
  {"messages": [{"role": "user", "content": "What's the weather in 山东济南?"}]}
)
elapsed = time.time() - start
print(f"总耗时 {elapsed:.2f}s")

print(result)
