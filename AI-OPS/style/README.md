# Style guides: standard location

This folder is the standard entry point for style. Every AI reads here first.

- `gotechgeek-tokens.json`: machine-readable colors, fonts, card types.
  Extracted from the full guide. If the guide changes, update this file.
- `graphics-guidelines.md`: when and where graphics go, placement rules,
  a-roll evaluation, price rules.
- Full GoTechGeek graphics guide (source of truth, do not copy, it drifts):
  `D:\AI\AI-OPS\toolkit\skills\gotechgeek-video-graphics.md`
- Fonts: `AI-OPS\toolkit\gtg-style-2026\` woff2 files.
  Copy into each HyperFrames card's assets and load with @font-face.
- HyperFrames: `D:\AI\hyperframes\hyperframes.cmd`, version 0.10.2,
  shared install, readable by every account. Do not rely on npx cache.
- Brand kits also exist in `C:\Users\mckay\.hyperframes-studio\`
  (McKay account only, Muse SSH cannot read them).
