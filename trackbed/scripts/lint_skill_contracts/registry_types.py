"""Static type of the decoded synced-contracts registry.

This module imports nothing from the package, so every module that receives
the registry can import it without an import cycle.
"""

from __future__ import annotations

from typing import TypedDict


class Registry(TypedDict, total=False):
    """Top-level synced-contracts.yaml sections that the linter reads.

    ``io.load_registry`` checks the outer object only. Readers narrow
    each section before consuming it.
    """

    text_contracts: object
    contract_schema: object
    base_diff_scope: object
    ui_relevance_contracts: object
    ordered_heading_contracts: object
    required_file_contracts: object
    marker_implies_manifest: object
    source_provenance: object
    epilogue_forbidden: object
    hooks_json: object
    readme_prose: object
    readme_skill_sync: object
    readme_agent_sync: object
    readme_hook_sync: object
    skill_contract_coverage: object
    component_catalog: object
    routing_distinctness: object
    invocation_graph: object
    shell_block_baseline: object
    decision_reviews: object
    import_boundaries: object
    mechanical: object
