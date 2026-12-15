---
name: music-theory-analysis
description: Analyze a local Music Vibe project via the music-vibe MCP server and author a grounded music theory & vocal performance essay plus a 4K play-through video storyboard without needing external Cloud LLM API keys.
---
# Music Vibe — Antigravity Theory & Storyboard Workflow

Use this skill when the user asks to analyze a track in their local Music Vibe workspace, enrich the theory essay, refine the 4K video storyboard, or answer a harmonic Q&A question.

## Procedure

1. Call `list_projects` to identify the target `project_id` and confirm cached stages (including the project's preferred `language`, `"en"` or `"zh"`).
2. Call `get_essay_rubric(project_id, depth, language, style)` (use `style="composition_arrangement"` for composer/arranger breakdowns or `"listening"` for guided listening essays) and `get_analysis_ir(project_id)` to load verified ground truth. Use `query_notes`, `get_arrangement_section`, and `export_audio_excerpt` for bar-level note, stem-layer, or audio detail, and `apply_overrides` when the user corrects meter, key regions, chords, or section boundaries.
3. Draft a deeply grounded Markdown essay (in English or Simplified Chinese to match the user's request / project language) citing exact measures using `[[m.X]]` or `[[m.X-Y]]` tags, including **Vocal Performance Analysis** (人声演唱表现分析) only when `vocal_analysis.present` is true.
4. Persist the essay with `save_essay(project_id, markdown, depth, language, style)` and verify `validation.invalid_count == 0`.
5. Build or refine the 4K `StoryboardDraft` (matching each scene's `visual_focus` to the most important musical element, setting `video_config.language` to `"zh"` when authoring Chinese storyboards, and keeping callouts concise — ≤ 22 English words or ≤ 44 Chinese characters — and non-overlapping) and persist with `save_storyboard(project_id, storyboard)`.
6. When the user asks a "what-if" question about harmony, voicing, bass line, rhythm, or arrangement at a specific measure, call `add_qa_comparison(project_id, anchor_measure, question, explanation, ...)` to insert a Pause-and-Compare segment with synthesized Original (A) vs. Alternative (B) audio clips.
