from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

try:
	from fastmcp import FastMCP
except Exception:  # pragma: no cover - optional dependency fallback
	class FastMCP:  # type: ignore[no-redef]
		def __init__(self, *_args, **_kwargs):
			pass

		def tool(self, *args, **kwargs):
			def decorator(func):
				return func

			return decorator

		def run(self, *_args, **_kwargs):
			return None

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static" / "cards"
GITHUB_API = "https://api.github.com"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()

try:
	import google.generativeai as genai
except Exception:
	genai = None

if genai and GEMINI_API_KEY:
	genai.configure(api_key=GEMINI_API_KEY)

model = None
if genai and GEMINI_API_KEY:
	try:
		model = genai.GenerativeModel("gemini-2.5-flash")
	except Exception:
		try:
			model = genai.GenerativeModel("gemini-1.5-flash")
		except Exception:
			model = None

mcp = FastMCP("github-card-tools")


def _github_headers() -> dict[str, str]:
	headers = {"Accept": "application/vnd.github+json", "User-Agent": "github-card-generator"}
	token = os.getenv("GITHUB_TOKEN", "").strip()
	if token:
		headers["Authorization"] = f"Bearer {token}"
	return headers


def _safe_get_json(url: str, timeout: int = 15) -> tuple[int, Any]:
	try:
		response = requests.get(url, headers=_github_headers(), timeout=timeout)
	except requests.RequestException:
		return 0, {"error": "Unable to reach GitHub API"}
	try:
		payload = response.json()
	except Exception:
		payload = {"error": "Invalid response from upstream service"}
	return response.status_code, payload


@mcp.tool()
def scrape_github(username: str) -> dict:
	username = username.strip()
	if not username:
		return {"error": "Username is required"}

	status, data = _safe_get_json(f"{GITHUB_API}/users/{username}")
	if status == 0:
		return {"error": data.get("error", "Unable to reach GitHub API")}
	if status != 200:
		return {"error": "User not found"}

	repos_status, repos = _safe_get_json(f"{data['repos_url']}?per_page=100&sort=updated")
	if repos_status != 200 or not isinstance(repos, list):
		repos = []

	top_repos = sorted(repos, key=lambda item: item.get("stargazers_count", 0), reverse=True)[:6]
	repo_data: list[dict[str, Any]] = []
	languages: dict[str, int] = {}

	for repo in top_repos:
		language = repo.get("language")
		if language:
			languages[language] = languages.get(language, 0) + 1

		repo_data.append(
			{
				"name": repo.get("name") or "Untitled",
				"stars": repo.get("stargazers_count", 0),
				"language": language,
				"description": repo.get("description") or "No description provided.",
				"url": repo.get("html_url"),
			}
		)

	return {
		"username": username,
		"name": data.get("name") or username,
		"avatar": data.get("avatar_url"),
		"bio": data.get("bio") or "",
		"location": data.get("location") or "",
		"company": data.get("company") or "",
		"blog": data.get("blog") or "",
		"public_repos": data.get("public_repos", 0),
		"followers": data.get("followers", 0),
		"following": data.get("following", 0),
		"top_repos": repo_data,
		"languages": languages,
	}


@mcp.tool()
def analyze_profile(github_data: dict) -> dict:
	fallback_skills = sorted(github_data.get("languages", {}).keys())[:3] or ["Python", "APIs", "Open Source"]
	fallback = {
		"developer_vibe": "Practical builder",
		"top_skills": fallback_skills,
		"fun_fact": f"Ships {github_data.get('public_repos', 0)} public repos",
		"card_theme": "dark",
	}

	if not model:
		return fallback

	prompt = f"""
Analyze this GitHub profile and return only JSON with these keys:
{{
  "developer_vibe": "",
  "top_skills": [],
  "fun_fact": "",
  "card_theme": "dark"
}}

GitHub Data:
{json.dumps(github_data, indent=2)}
"""

	try:
		response = model.generate_content(prompt)
		text = (response.text or "").strip().replace("```json", "").replace("```", "")
		parsed = json.loads(text)
		if isinstance(parsed, dict):
			parsed.setdefault("developer_vibe", fallback["developer_vibe"])
			parsed.setdefault("top_skills", fallback["top_skills"])
			parsed.setdefault("fun_fact", fallback["fun_fact"])
			parsed.setdefault("card_theme", fallback["card_theme"])
			return parsed
	except Exception:
		pass

	return fallback


@mcp.tool()
def generate_card_html(username: str, github_data: dict, analysis: dict) -> str:
	username_safe = html.escape(username)
	display_name = html.escape(github_data.get("name") or username)
	bio = html.escape(github_data.get("bio") or "GitHub profile summary")
	location = html.escape(github_data.get("location") or "Remote")
	company = html.escape(github_data.get("company") or "Independent")
	vibe = html.escape(analysis.get("developer_vibe", "Practical builder"))
	fun_fact = html.escape(analysis.get("fun_fact", "Enjoys building useful things."))
	theme = analysis.get("card_theme", "dark")

	background = "linear-gradient(135deg, #0b1020 0%, #111827 50%, #0f172a 100%)"
	accent = "#22c55e"
	surface = "rgba(15, 23, 42, 0.84)"

	if theme == "light":
		background = "linear-gradient(135deg, #f8fafc 0%, #eef2ff 50%, #e2e8f0 100%)"
		accent = "#0f766e"
		surface = "rgba(255, 255, 255, 0.9)"

	skills_html = ""
	for skill in analysis.get("top_skills", [])[:6]:
		skills_html += f"<span class='chip'>{html.escape(str(skill))}</span>"

	repo_html = ""
	for repo in github_data.get("top_repos", [])[:3]:
		repo_html += f"""
		<a class='repo' href='{html.escape(repo.get('url') or '#')}' target='_blank' rel='noreferrer'>
			<div class='repo-name'>{html.escape(repo.get('name') or 'Untitled')}</div>
			<div class='repo-desc'>{html.escape(repo.get('description') or 'No description')}</div>
			<div class='repo-meta'>⭐ {repo.get('stars', 0)} · {html.escape(str(repo.get('language') or 'Unknown'))}</div>
		</a>
		"""

	avatar = html.escape(github_data.get("avatar") or "https://github.githubassets.com/images/modules/logos_page/GitHub-Mark.png")

	return f"""<!DOCTYPE html>
<html lang='en'>
<head>
  <meta charset='utf-8' />
  <meta name='viewport' content='width=device-width, initial-scale=1' />
  <title>{username_safe} Dev Card</title>
  <style>
	:root {{ color-scheme: light dark; }}
	* {{ box-sizing: border-box; }}
	body {{
	  margin: 0;
	  min-height: 100vh;
	  display: grid;
	  place-items: center;
	  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
	  background: {background};
	  color: {'#0f172a' if theme == 'light' else '#f8fafc'};
	  padding: 24px;
	}}
	.card {{
	  width: min(920px, 100%);
	  background: {surface};
	  border: 1px solid rgba(148, 163, 184, 0.18);
	  border-radius: 28px;
	  padding: 28px;
	  box-shadow: 0 24px 80px rgba(0, 0, 0, 0.28);
	  backdrop-filter: blur(18px);
	}}
	.top {{ display: grid; grid-template-columns: 112px 1fr; gap: 24px; align-items: center; }}
	.avatar {{ width: 112px; height: 112px; border-radius: 28px; object-fit: cover; border: 2px solid rgba(255, 255, 255, 0.2); }}
	.eyebrow {{ color: {accent}; text-transform: uppercase; letter-spacing: 0.12em; font-size: 12px; font-weight: 700; }}
	h1 {{ margin: 6px 0 8px; font-size: clamp(2rem, 5vw, 3.8rem); line-height: 1; }}
	.muted {{ color: {'#334155' if theme == 'light' else '#cbd5e1'}; }}
	.grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin: 24px 0; }}
	.stat {{ background: rgba(148, 163, 184, 0.12); border-radius: 18px; padding: 16px; }}
	.stat strong {{ display: block; font-size: 28px; margin-bottom: 6px; }}
	.section {{ margin-top: 26px; }}
	.chip-wrap {{ display: flex; flex-wrap: wrap; gap: 10px; }}
	.chip {{ background: {accent}; color: white; border-radius: 999px; padding: 10px 14px; font-weight: 600; font-size: 14px; }}
	.repo-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }}
	.repo {{ text-decoration: none; color: inherit; background: rgba(148, 163, 184, 0.10); border-radius: 18px; padding: 16px; border: 1px solid rgba(148, 163, 184, 0.14); }}
	.repo-name {{ font-weight: 700; margin-bottom: 6px; }}
	.repo-desc {{ opacity: 0.9; font-size: 14px; line-height: 1.5; min-height: 42px; }}
	.repo-meta {{ margin-top: 12px; color: {'#475569' if theme == 'light' else '#94a3b8'}; font-size: 13px; }}
	@media (max-width: 720px) {{
	  .top, .grid, .repo-grid {{ grid-template-columns: 1fr; }}
	  .card {{ padding: 20px; }}
	}}
  </style>
</head>
<body>
  <main class='card'>
	<section class='top'>
	  <img class='avatar' src='{avatar}' alt='{display_name} avatar' />
	  <div>
		<div class='eyebrow'>GitHub Dev Card</div>
		<h1>{display_name}</h1>
		<div class='muted'>{vibe}</div>
		<p class='muted'>{bio}</p>
		<div class='muted'>{company} · {location}</div>
	  </div>
	</section>

	<section class='grid section'>
	  <div class='stat'><strong>{github_data.get('public_repos', 0)}</strong><span class='muted'>Public repos</span></div>
	  <div class='stat'><strong>{github_data.get('followers', 0)}</strong><span class='muted'>Followers</span></div>
	  <div class='stat'><strong>{github_data.get('following', 0)}</strong><span class='muted'>Following</span></div>
	</section>

	<section class='section'>
	  <h2>Top Skills</h2>
	  <div class='chip-wrap'>{skills_html or '<span class="muted">No skills inferred yet.</span>'}</div>
	</section>

	<section class='section'>
	  <h2>Top Repositories</h2>
	  <div class='repo-grid'>{repo_html or '<div class="muted">No repositories found.</div>'}</div>
	</section>

	<section class='section'>
	  <h2>Fun Fact</h2>
	  <p class='muted'>{fun_fact}</p>
	</section>
  </main>
</body>
</html>"""


@mcp.tool()
def save_card(username: str, html_content: str) -> str:
	STATIC_DIR.mkdir(parents=True, exist_ok=True)
	safe_username = re.sub(r"[^A-Za-z0-9-]", "-", username.strip())[:39] or "user"
	path = STATIC_DIR / f"{safe_username}.html"
	path.write_text(html_content, encoding="utf-8")
	return f"/card/{safe_username}.html"


if __name__ == "__main__":
	mcp.run()
