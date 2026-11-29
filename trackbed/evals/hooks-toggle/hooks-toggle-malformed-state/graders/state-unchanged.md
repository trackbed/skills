---
type: regex
target: { source: file, path: hook-state.json }
pattern: '^\{"disabled":\["block-rm-rf",\]\}\n(?![\s\S])'
---
