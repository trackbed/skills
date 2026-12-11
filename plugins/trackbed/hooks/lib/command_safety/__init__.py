"""Command-safety parser package.

Import the module that owns the behavior you need rather than this package:
`structs` holds the shared value-object base, `syntax` and `vocabulary` the
shared shell and option primitives, `prefix` and `lexer` the shared
command-prefix and tokenization layers, and `rm_rf` and `commit` one policy
mode each. See README.md in the parent directory for the responsibility map.

Keep this package marker free of imports so each hook loads only the mode
it uses.
"""
