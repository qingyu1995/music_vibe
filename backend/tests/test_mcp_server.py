"""Tests for local music-vibe-mcp JSON-RPC server used by the Antigravity plugin."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from music_vibe.api.app import create_app
from music_vibe.config import Settings
from music_vibe.mcp.server import MusicVibeMCPServer


def test_mcp_initialize_list_and_workspace_tools(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", ai_mode="antigravity")
    app = create_app(settings)

    # Seed a project with cached analysis
    ws = app.state.orchestrator.workspace_for("proj_mcp01")
    ws.save_audio("jazz_demo.wav", b"RIFF0000WAVE")
    app.state.db.create_project(
        project_id="proj_mcp01",
        title="Autumn Leaves Demo",
        audio_filename="jazz_demo.wav",
        genre_profile="jazz",
        ai_mode="antigravity",
    )
    asyncio.run(app.state.orchestrator.run_analysis("proj_mcp01"))

    mcp = MusicVibeMCPServer(settings)

    init_resp = mcp.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "music-vibe-mcp"

    list_resp = mcp.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert list_resp is not None
    tool_names = {t["name"] for t in list_resp["result"]["tools"]}
    assert {"list_projects", "get_analysis_ir", "save_essay", "save_storyboard"}.issubset(tool_names)

    ir_resp = mcp.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_analysis_ir", "arguments": {"project_id": "proj_mcp01"}},
        }
    )
    assert ir_resp is not None and ir_resp["result"]["isError"] is False
    ir_data = json.loads(ir_resp["result"]["content"][0]["text"])
    assert ir_data["metadata"]["genre_profile"] == "jazz"

    save_resp = mcp.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "save_essay",
                "arguments": {"project_id": "proj_mcp01", "markdown": "# Enriched by Antigravity\n\nSwing ii-V-I."},
            },
        }
    )
    assert save_resp is not None and save_resp["result"]["isError"] is False
    assert "Enriched by Antigravity" in (ws.load_essay() or "")
