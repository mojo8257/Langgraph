from __future__ import annotations

from dotenv import load_dotenv

from .graphs.main import build_main_graph

load_dotenv()

# LangGraph Server/CLI will import this symbol:
graph = build_main_graph()
