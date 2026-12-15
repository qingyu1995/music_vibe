"""Lightweight local MCP server (`music-vibe-mcp`) for zero-API-key Antigravity Plugin mode.

Implements JSON-RPC 2.0 stdio transport (MCP protocol) with zero extra runtime dependencies,
exposing deterministic local workspace tools so Antigravity can read verified `analysis.json`
and write grounded essays, 4K storyboards, and Q&A comparisons straight into the Web UI workspace.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from music_vibe import __version__
from music_vibe.config import Settings, get_settings
from music_vibe.core.database import Database
from music_vibe.core.storage import ProjectWorkspace
from music_vibe.essay import (
    build_essay_rubric,
    build_verified_fact_pack,
    validate_and_hydrate_essay,
)
from music_vibe.profiles import default_profile_registry
from music_vibe.storyboard import (
    QAComparisonOption,
    QAComparisonSegment,
    StoryboardDraft,
    validate_storyboard,
)
from music_vibe.synth import parse_chord_symbol, synthesize_qa_comparison_audio

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_projects",
        "description": "List all local Music Vibe analysis projects and their cached pipeline stages.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_analysis_ir",
        "description": "Fetch the verified Canonical Musical IR (analysis.json) for a project.",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string"}},
            "required": ["project_id"],
        },
    },
    {
        "name": "get_essay_rubric",
        "description": "Fetch the Pop/Jazz/Vocal essay rubric, [[m.X]] citation rules, and verified fact-pack for a project (supports en and zh).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "depth": {"type": "string", "enum": ["accessible", "intermediate", "advanced"]},
                "custom_focus": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["project_id"],
        },
    },
    {
        "name": "save_essay",
        "description": "Validate [[m.X]] citations and save a grounded Markdown music theory & vocal essay authored by Antigravity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "markdown": {"type": "string"},
                "depth": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["project_id", "markdown"],
        },
    },
    {
        "name": "save_storyboard",
        "description": "Validate readability budget and save a 4K video storyboard draft (StoryboardDraft JSON) for the Web UI timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "storyboard": {"type": "object"},
            },
            "required": ["project_id", "storyboard"],
        },
    },
    {
        "name": "add_qa_comparison",
        "description": "Insert a Pause-and-Compare 'What-If' Q&A segment at a measure and synthesize local Original (A) vs Alternative (B) audio clips.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "anchor_measure": {"type": "integer", "minimum": 1},
                "question": {"type": "string"},
                "explanation": {"type": "string"},
                "alternative_chord": {"type": "string"},
                "language": {"type": "string", "enum": ["en", "zh"]},
            },
            "required": ["project_id", "anchor_measure", "question", "explanation", "alternative_chord"],
        },
    },
]


class MusicVibeMCPServer:
    """Deterministic MCP tool dispatcher operating directly on local SQLite + workspace files."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db = Database(self.settings.db_path)

    def _workspace(self, project_id: str) -> ProjectWorkspace:
        return ProjectWorkspace(self.settings.projects_dir / project_id)

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "list_projects":
            projects = [p.model_dump() for p in self.db.list_projects()]
            return {"projects": projects}

        if name == "get_analysis_ir":
            project_id = str(arguments["project_id"])
            ir = self._workspace(project_id).load_analysis()
            if ir is None:
                raise ValueError(f"No analysis.json found for project '{project_id}'. Run MIR analysis first.")
            return ir.model_dump()

        if name == "get_essay_rubric":
            project_id = str(arguments["project_id"])
            ir = self._workspace(project_id).load_analysis()
            if ir is None:
                raise ValueError(f"No analysis.json found for project '{project_id}'. Run MIR analysis first.")
            profile = default_profile_registry.get(ir.metadata.genre_profile)
            depth = str(arguments.get("depth") or "intermediate")
            custom_focus = arguments.get("custom_focus")
            proj = self.db.get_project(project_id)
            language = str(arguments.get("language") or (proj.language if proj else "en"))
            return {
                "rubric": build_essay_rubric(
                    ir, profile, depth=depth, custom_focus=custom_focus, language=language
                ),
                "fact_pack": build_verified_fact_pack(ir, profile),
            }

        if name == "save_essay":
            project_id = str(arguments["project_id"])
            markdown = str(arguments["markdown"])
            depth = str(arguments.get("depth") or "intermediate")
            proj = self.db.get_project(project_id)
            inferred_zh = any("\u4e00" <= ch <= "\u9fff" for ch in markdown[:400])
            language = str(arguments.get("language") or ("zh" if inferred_zh else (proj.language if proj else "en")))
            ws = self._workspace(project_id)
            ws.save_essay(markdown, depth=depth, provider="antigravity_plugin", language=language)
            self.db.update_project(project_id, completed_stages=ws.detected_cached_stages())
            ir = ws.load_analysis()
            validation = None
            if ir is not None:
                hydrated = validate_and_hydrate_essay(
                    markdown,
                    ir,
                    project_id=project_id,
                    depth=depth,
                    provider="antigravity_plugin",
                    language=language,
                    max_excerpts=0,
                )
                validation = hydrated.validation.model_dump()
            return {"saved": True, "project_id": project_id, "length": len(markdown), "validation": validation}

        if name == "save_storyboard":
            project_id = str(arguments["project_id"])
            draft = StoryboardDraft.model_validate(arguments["storyboard"])
            ws = self._workspace(project_id)
            ws.save_storyboard(draft)
            self.db.update_project(project_id, completed_stages=ws.detected_cached_stages())
            ir = ws.load_analysis()
            report = validate_storyboard(draft, ir).model_dump() if ir is not None else None
            return {
                "saved": True,
                "project_id": project_id,
                "scenes": len(draft.scenes),
                "callouts": len(draft.callouts),
                "validation": report,
            }

        if name == "add_qa_comparison":
            import uuid

            project_id = str(arguments["project_id"])
            anchor_measure = int(arguments["anchor_measure"])
            question = str(arguments["question"])
            explanation = str(arguments["explanation"])
            alt_symbol = str(arguments["alternative_chord"])
            proj = self.db.get_project(project_id)
            lang = str(arguments.get("language") or (proj.language if proj else "en"))
            is_zh = lang.lower().startswith("zh") or any("\u4e00" <= ch <= "\u9fff" for ch in question + explanation)
            ws = self._workspace(project_id)
            ir = ws.load_analysis()
            draft = ws.load_storyboard()
            if ir is None or draft is None:
                raise ValueError(f"Analysis and storyboard draft must exist for project '{project_id}'.")
            chord = next((c for c in ir.harmony if c.measure == anchor_measure), ir.harmony[0] if ir.harmony else None)
            orig_symbol = chord.symbol if chord else "C"
            _, orig_pcs, _ = parse_chord_symbol(orig_symbol)
            _, alt_pcs, _ = parse_chord_symbol(alt_symbol)
            qa = QAComparisonSegment(
                id=f"qa_{uuid.uuid4().hex[:8]}",
                anchor_measure=anchor_measure,
                trigger_sec=chord.start_sec if chord else 0.0,
                question=question,
                explanation=explanation,
                original=QAComparisonOption(
                    label=f"{'原版 (A)' if is_zh else 'Original (A)'}: {orig_symbol}",
                    chord_symbol=orig_symbol,
                    pitch_classes=chord.pitch_classes if chord and chord.pitch_classes else orig_pcs,
                ),
                alternative=QAComparisonOption(
                    label=f"{'对比方案 (B)' if is_zh else 'Alternative (B)'}: {alt_symbol}",
                    chord_symbol=alt_symbol,
                    pitch_classes=alt_pcs,
                ),
            )
            qa = synthesize_qa_comparison_audio(ir, qa, ws.qa_audio_dir)
            draft.qa_comparisons.append(qa)
            ws.save_storyboard(draft)
            return {"saved": True, "project_id": project_id, "qa_comparison": qa.model_dump()}

        raise ValueError(f"Unknown MCP tool: {name}")

    def handle_request(self, request: dict[str, Any]) -> dict[str, Any] | None:
        method = request.get("method")
        req_id = request.get("id")
        params = request.get("params") or {}

        if method == "notifications/initialized":
            return None

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "music-vibe-mcp", "version": __version__},
                    "capabilities": {"tools": {}},
                },
            }

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}

        if method == "tools/call":
            try:
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                output = self.call_tool(tool_name, tool_args)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(output, indent=2)}],
                        "isError": False,
                    },
                }
            except Exception as exc:  # noqa: BLE001
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    },
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def main() -> None:
    """Stdio JSON-RPC loop for Antigravity MCP host."""
    server = MusicVibeMCPServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = server.handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
