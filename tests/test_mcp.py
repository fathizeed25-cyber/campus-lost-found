"""Tests for the public MCP item lookup tools."""

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
import anyio
from mcp import Client

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db
import mcp_server


@pytest.fixture
def database(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "mcp-test.db"))
    db.init()
    db.add_item(
        "Blue water bottle", "blue, bottle", "Library",
        (date.today() - timedelta(days=1)).isoformat(),
        "What sticker is on it?", "secret answer", "secret collection details",
    )


def test_search_items_returns_public_fields(database):
    result = mcp_server.search_items("water bottle", "Library", (date.today() - timedelta(days=2)).isoformat())

    assert result == [{
        "id": 1,
        "description": "Blue water bottle",
        "keywords": "blue, bottle",
        "area": "Library",
        "date_found": (date.today() - timedelta(days=1)).isoformat(),
    }]
    assert "question" not in str(result)
    assert "secret answer" not in str(result)
    assert "secret collection details" not in str(result)


def test_get_item_returns_public_fields(database):
    result = mcp_server.get_item(1)

    assert result == {
        "id": 1,
        "description": "Blue water bottle",
        "area": "Library",
        "date_found": (date.today() - timedelta(days=1)).isoformat(),
    }
    assert "question" not in str(result)
    assert "secret answer" not in str(result)
    assert "secret collection details" not in str(result)


def test_get_item_returns_none_when_missing(database):
    assert mcp_server.get_item(999) is None


def test_sdk_exposes_and_calls_both_tools(database):
    async def exercise_tools():
        async with Client(mcp_server.mcp) as client:
            listed = await client.list_tools()
            assert {tool.name for tool in listed.tools} == {"search_items", "get_item"}

            searched = await client.call_tool("search_items", {
                "description": "water bottle",
                "area": "Library",
                "date_lost": (date.today() - timedelta(days=2)).isoformat(),
            })
            fetched = await client.call_tool("get_item", {"item_id": 1})

            assert searched.is_error is False
            assert fetched.is_error is False
            assert "question" not in str(searched.structured_content)
            assert "secret answer" not in str(searched.structured_content)
            assert "secret collection details" not in str(searched.structured_content)
            assert "question" not in str(fetched.structured_content)
            assert "secret answer" not in str(fetched.structured_content)
            assert "secret collection details" not in str(fetched.structured_content)

    anyio.run(exercise_tools)


@pytest.mark.parametrize("area", ["Unknown", "library", ""])
def test_search_items_rejects_invalid_area(database, area):
    with pytest.raises(ValueError, match="area"):
        mcp_server.search_items("bottle", area, date.today().isoformat())


@pytest.mark.parametrize("date_lost", ["not-a-date", "2025-02-30", "20250101", ""])
def test_search_items_rejects_invalid_date(database, date_lost):
    with pytest.raises(ValueError, match="date_lost"):
        mcp_server.search_items("bottle", "Library", date_lost)


def test_search_items_rejects_future_date(database):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    with pytest.raises(ValueError, match="future"):
        mcp_server.search_items("bottle", "Library", tomorrow)
