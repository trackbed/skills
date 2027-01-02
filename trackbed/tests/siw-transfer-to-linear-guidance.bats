#!/usr/bin/env bats

load test_helper/common

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  SKILL_DIR="skills/siw:transfer-to-linear"
  SKILL="$SKILL_DIR/SKILL.md"
  RESUME="$SKILL_DIR/references/resume.md"
  MAPPING="$SKILL_DIR/references/linear-mapping.md"
  EXTRACTION="$SKILL_DIR/references/artifact-extraction.md"
}

@test "transfer-to-linear discovers blocking and related-link support separately" {
  grep -qF 'Record blocking support (`blockedBy` or `blocks`) and related-link support (`relatedTo`) separately' "$SKILL"
  grep -qF 'Blocking edges need `blockedBy` or `blocks`; related links need `relatedTo`. Run each part only when its parameter exists' "$MAPPING"
}

@test "transfer-to-linear writes each resolvable Related value as one native related link" {
  grep -qF 'Related links from each issue'"'"'s `Related:` metadata value: the SIW issue IDs it names, with ranges expanded' "$SKILL"
  grep -qF 'Related links from the `Related:` metadata value: the SIW issue IDs it names, with ranges expanded.' "$EXTRACTION"
  grep -qF 'Take only the SIW issue IDs (`Pn-NNN`, `G-NNN`) the value names, expanding ranges the same way. Ignore every other value' "$MAPPING"
  grep -qF 'Write each resolvable pair once as `relatedTo`, from the issue whose `Related:` value names the other. A pair that both issues name is still one link.' "$MAPPING"
  grep -qF 'Skip a pair that a blocking edge already joins, in either direction' "$MAPPING"
  grep -qF 'Report edges and links that reference SIW IDs absent from the ledger' "$MAPPING"
  grep -qF 'resolve each planned `Blocked by:` / `Blocks:` edge and each planned `Related:` link from SIW IDs to Linear IDs' "$SKILL"
}

@test "preview reconciles known pairs before approval and counts only remaining writes by type" {
  assert_concepts "$SKILL" "Phase 4: Build Migration Plan" "read existing relations" "verified endpoints" "unknown SIW ID"
  assert_concepts "$RESUME" "Reconcile relations" "planned create" "awaiting creation"
  assert_concepts "$RESUME" "Reconcile relations" "complete read" "uncertain" "needs decision"
  assert_concepts "$RESUME" "Reconcile relations" "planned writes" "missing pairs plus pairs awaiting creation"
  local relation
  for relation in "Blocking edges" "Related links"; do
    assert_concepts "$SKILL" "Phase 5: Review Plan" \
      "$relation" "verified" "missing" "awaiting creation" "uncertain" "text only" "unresolved" "planned writes"
  done
  assert_text_order "$SKILL" 'read existing relations' 'If `--dry-run` is set, stop after printing the plan.'
  assert_concepts "$SKILL" "Phase 6: Execute Migration" "Recheck" "approved pairs" "stop and replan"
}

@test "retry carries reused project and milestone IDs forward without description writes" {
  assert_concepts "$SKILL" "Phase 4: Build Migration Plan" "project or milestone" "explicit update"
  assert_concepts "$SKILL" "Phase 5: Review Plan" "Milestones" "{reuse_count}"
  local execute="Phase 6: Execute Migration"
  assert_concepts "$SKILL" "$execute" "project ID without writing" "Only a new project" "provisional description"
  assert_concepts "$SKILL" "$execute" "main spec summary" "only as part of an approved project create or update"
  assert_concepts "$SKILL" "$execute" "deferred project description" "approved" "create" "update"
  assert_concepts "$SKILL" "$execute" "milestone ID without writing" "approved milestone"
  assert_concepts "$SKILL" "$execute" "ordering text" "only for approved milestone" "creates or updates"
}

@test "transfer-to-linear fallback says mentions create no relation and read-back expects none" {
  grep -qF 'An identifier mentioned in a description creates no Linear relation, though Linear may show the mention as a backlink on the named issue.' "$MAPPING"
  grep -qF 'the Phase 7 read-back expects no relations from text alone' "$MAPPING"
  grep -qF 'Text alone creates none: an identifier mentioned in a description adds no Linear relation, though Linear may show the mention as a backlink.' "$SKILL"
  grep -qF 'With no relation support, expect no relations, and never count a backlink as a written relation.' "$SKILL"
  ! grep -qF 'When no relation parameters exist, text is the only record.' "$MAPPING" || false
}

@test "transfer preview reserves targets even when the marked source is excluded" {
  assert_concepts "$EXTRACTION" "Issue Discovery" "marker claims" "--skip-done"
  local section="Duplicate Detection and Retry Matching"
  assert_concepts "$MAPPING" "$section" "Reserve marked targets first" "skipped issues" "broken marker"
  assert_concepts "$MAPPING" "$section" "canonical target ID" "competing title match" "hold all conflicting rows"
  assert_concepts "$MAPPING" "$section" "Documents and milestones" "name-only" "needs decision"
  assert_concepts "$MAPPING" "$section" "title hit alone" "receipt" "explicit user mapping"
  assert_concepts "$SKILL" "Phase 4: Build Migration Plan" "references/resume.md" "candidate IDs" "uncertain outcomes"
}

@test "retry requires a fresh plan and separate approval for missing markers" {
  assert_text_order "$SKILL" 'If `--dry-run` is set, stop after printing the plan.' 'explicit consent for marker repairs'
  assert_concepts "$SKILL" "Phase 5: Review Plan" "rebuild the plan" "remaining counts" "explicit consent"
  assert_concepts "$SKILL" "Phase 6: Execute Migration" "references/resume.md" "stop and replan"
  assert_concepts "$SKILL" "Phase 6: Execute Migration" "marker" "verify it by reading"
  assert_concepts "$RESUME" "Reconstruct the last attempt" \
    "hold the entire uncertain batch" "without prompting or writing"
  assert_concepts "$RESUME" "Decide each attempted create" \
    "verify type" "exclusive ownership"
  assert_concepts "$RESUME" "Decide each attempted create" \
    "read it back" "Never overwrite a conflicting marker"
}

@test "transfer verifies existing pairs and withholds cleanup on incomplete evidence" {
  assert_concepts "$MAPPING" "Dependencies" "Phase 4" "blocking direction" "unordered related pairs"
  assert_concepts "$MAPPING" "Dependencies" "Phase 6" "verified pairs" "append only missing ones"
  assert_concepts "$SKILL" "Phase 7: Verify and Prompt Removal" \
    "unreadable evidence" "Withhold the removal prompt"
  assert_concepts "$SKILL" "Phase 7: Verify and Prompt Removal" "previously verified pairs" "degraded"
}
