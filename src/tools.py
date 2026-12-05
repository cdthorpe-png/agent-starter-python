import asyncio
import logging
import os

from livekit.agents import RunContext, function_tool
from tavily import TavilyClient


async def _search_with_tavily(query: str) -> dict:
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise RuntimeError("TAVILY_API_KEY is not configured")

    client = TavilyClient(api_key=api_key)
    return await asyncio.to_thread(
        client.search,
        query=query,
        search_depth="basic",
        max_results=5,
        include_answer=True,
    )


@function_tool
async def search_web(context: RunContext, query: str):
    """
    Use this tool to search the web for information related to the given query.
    """

    try:
        results = await _search_with_tavily(query)
        logging.info(f"Web search results for query '{query}': {results}")
        return results
    except Exception as e:
        logging.error(f"Error during web search for query '{query}': {e}")
        raise
