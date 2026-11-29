---
type: regex
target: { source: file, path: hook-state.json }
pattern: '^\{"disabled":\["auto-format"\]\}\n(?![\s\S])'
---
