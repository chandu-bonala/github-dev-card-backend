try:
	from importlib import import_module

	Agent = import_module("google.adk.agents").Agent
except Exception:  # pragma: no cover - optional dependency fallback
	Agent = None

system_prompt = """
You are a GitHub profile analyst and dev card generator.

Always follow:
1. scrape_github
2. analyze_profile
3. generate_card_html
4. save_card

Be concise and practical.
"""

github_card_agent = None

if Agent is not None:
	github_card_agent = Agent(
		name="github_card_agent",
		model="gemini-2.5-flash",
		instruction=system_prompt.strip(),
	)
