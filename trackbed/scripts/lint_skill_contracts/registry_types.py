"""Static type of the decoded synced-contracts registry.

This module imports nothing from the package, so every module that receives
the registry can import it without an import cycle.
"""

from __future__ import annotations

from typing import TypedDict


class Registry(TypedDict, total=False):
    """Top-level synced-contracts.yaml sections that the linter reads.

    ``io.load_registry`` checks the outer object only, so each section is an
    ``object`` until its reader narrows it. The comments name that reader, which
    defines the fields a section may have and reports a malformed one.
    """

    contract_schema: object  # schema.py
    # readme.py, also used by catalog.py
    readme_skill_sync: object
    readme_agent_sync: object
    readme_hook_sync: object
    component_catalog: object  # catalog.py
    # checks/basic.py
    text_contracts: object
    ordered_heading_contracts: object
    required_file_contracts: object
    # checks/mechanical.py
    mechanical: object
    skill_contract_coverage: object
    # The module in checks/ that is named after the section, or noted beside it
    base_diff_scope: object
    decision_reviews: object
    epilogue_forbidden: object  # checks/epilogue.py
    function_docs: object
    hooks_json: object
    import_boundaries: object
    invocation_graph: object
    marker_implies_manifest: object  # checks/marker_manifest.py
    readme_prose: object
    routing_distinctness: object
    shell_block_baseline: object  # checks/shell_blocks.py
    source_provenance: object
    ui_relevance_contracts: object  # checks/ui_relevance.py
