---
name: music-theory-analysis
description: Analyze a local Music Vibe project via the music-vibe MCP server and author a grounded music theory & vocal performance essay plus a 4K play-through video storyboard without needing external Cloud LLM API keys.
---
# Music Vibe — Antigravity Theory & Storyboard Workflow

Use this skill when the user asks to analyze a track in their local Music Vibe workspace, enrich the theory essay, refine the 4K video storyboard, or answer a harmonic Q&A question.

## Procedure

1. Call `list_projects` to identify the target `project_id` and confirm cached stages.
2. Call `get_analysis_ir(project_id)` to load the verified Canonical Musical IR (`analysis.json`).
3. Draft a deeply grounded Markdown essay covering:
   - At-a-Glance Musical Profile (key, BPM, feel, form)
   - Form & Structural Arc
   - Harmonic & Progression Analysis (recognized Pop loops / Jazz ii–V–I & substitutions)
   - Melodic, Rhythmic & Instrumental Craft
   - Vocal Performance Analysis *(only when `vocal_analysis.present` is true)*
   - Guided Listening Highlights citing exact measures (`[[m.X]]`)
4. Persist the essay with `save_essay(project_id, markdown)`.
5. Build or refine the 4K `StoryboardDraft` (matching each scene's `visual_focus` to the most important musical element and keeping callouts concise and non-overlapping) and persist with `save_storyboard(project_id, storyboard)`.
