# AI-OPS

Shared instructions, playbooks, and scripts for McKay's video project prep.
Scripts do the work. Local AI does bulk judgment. Cloud AI directs and handles exceptions.

## Router: read only what the task needs

| Task | Read this |
|---|---|
| Prep a project for editing | `playbooks/video-prep/PLAYBOOK.md` |
| Describe and index b-roll | `playbooks/broll-index/PLAYBOOK.md` |
| Transcribe a-roll, find silences and false starts | `playbooks/aroll-transcript/PLAYBOOK.md` |
| Product info, ASIN, folder naming | `playbooks/product-info/PLAYBOOK.md` |
| Thumbnail concepts and variants | `playbooks/thumbnail/PLAYBOOK.md` |
| Run the video editing prep script / full edit on a project folder | `playbooks/edit-run/PLAYBOOK.md` |
| Turn McKay's per-project instructions into a plan (order, banana fills, keep/cut) | `playbooks/project-plan/PLAYBOOK.md` |
| Plan b-roll shots per line from the b-roll index (Qwen picks, rules time it) | `playbooks/broll-plan/PLAYBOOK.md` |
| Execute a prepped edit in DaVinci Resolve (Claude or any AI with Resolve MCP) | `playbooks/resolve-execution/PLAYBOOK.md` |
| Search old projects for reusable footage (phase 2) | `playbooks/archive-search/PLAYBOOK.md` |

Every AI reads `AGENTS.md` first, then exactly one playbook. Do not read the whole folder.
That rule is what keeps token use low.

## Roles

- **McKay:** filming, final calls, spot-checking.
- **Muse:** builds scripts and structure, runs prep when McKay says a project is ready, reports results.
- **This computer:** transcription, b-roll evaluation, silence and false-start detection, index generation.
- **Claude:** editing judgment inside DaVinci Resolve, working from the prep files in the project's `_ai` folder.

## Project prep outputs

Each project folder gets an `_ai` subfolder. See `templates/project/_ai/` for the starter files.
The `_ai` folder is the handoff package for Claude. See `docs/handoff-to-claude.md`.

## Status

Phase 1: structure and starter scripts. Real prep scripts get built and tested on one test project next.
Phase 2: backlog old projects into a searchable archive. See `docs/roadmap.md`.
Design decisions and the reasoning behind them: `docs/decisions.md`.

## Cutroom
The local control panel for this pipeline. How it is built (files, API, engines, runner, testing): `D:\AI\Cutroom\README.md`. Read it before changing Cutroom.
