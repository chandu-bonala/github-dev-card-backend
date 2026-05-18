from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from mcp_server import analyze_profile, generate_card_html, save_card, scrape_github

BASE_DIR = Path(__file__).resolve().parent
STATIC_CARDS_DIR = BASE_DIR / "static" / "cards"

app = FastAPI(title="GitHub Dev Card Generator")

app.add_middleware(
	CORSMiddleware,
	allow_origins=["*"],
	allow_credentials=False,
	allow_methods=["*"],
	allow_headers=["*"],
)

STATIC_CARDS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/card", StaticFiles(directory=STATIC_CARDS_DIR), name="cards")


class UsernameRequest(BaseModel):
	username: str = Field(min_length=1, max_length=39, pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")


@app.get("/health")
def health() -> dict[str, str]:
	return {"status": "ok"}


@app.get("/")
def root() -> dict[str, str]:
	return {"message": "GitHub Dev Card Generator backend is running"}


@app.post("/generate")
def generate_card(data: UsernameRequest, request: Request) -> dict:
	github_data = scrape_github(data.username)
	if "error" in github_data:
		raise HTTPException(status_code=404, detail=github_data["error"])

	analysis = analyze_profile(github_data)
	html_content = generate_card_html(data.username, github_data, analysis)
	card_path = save_card(data.username, html_content)
	base_url = str(request.base_url).rstrip("/")

	return {
		"username": data.username,
		"url": f"{base_url}{card_path}",
		"html": html_content,
		"analysis": analysis,
		"github": github_data,
	}


if __name__ == "__main__":
	import uvicorn

	uvicorn.run("main:app", host="0.0.0.0", port=8080, reload=False)
