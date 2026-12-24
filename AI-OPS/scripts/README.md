# Scripts

One command per task. A directing AI picks the command and reads the summary.
Scripts are Python standard library only unless a playbook says otherwise.

## aiops.py (starter, working)

```text
python aiops.py list-playbooks
python aiops.py init-project "D:\path\to\project" [--dry-run]
python aiops.py status "D:\path\to\project"
python aiops.py search-broll "D:\path\to\project" "control panel"
python aiops.py organize "D:\path\to\project" [--apply]
```

- `init-project` creates the `_ai` folder from templates. It never overwrites existing files.
- `status` prints the project's `summary.json` in short form.
- `search-broll` searches `broll-index.json` and prints only matching segments.
- `organize` classifies root files into A-Roll, B-Roll/Pixel, B-Roll/OBS, Assets, and `_ai/products`. Dry-run by default. Rules in `docs/decisions.md`.

Prep scripts for transcription and b-roll evaluation get built here during the test project.
