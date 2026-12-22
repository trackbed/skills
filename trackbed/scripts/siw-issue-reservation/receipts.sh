# shellcheck shell=sh
#
# Write, check, and clear the receipt that proves what a publication wrote.
#
# Sourced by ../siw-issue-reservation.sh, whose header holds the locking and
# recovery contract. Tests: trackbed/tests/siw-issue-reservation.bats

clear_stale_publication_receipt() {
  receipt_file="$1/.issue-publication.receipt"
  if [ ! -e "$receipt_file" ] && [ ! -L "$receipt_file" ]; then
    return
  fi
  [ -f "$receipt_file" ] && [ ! -L "$receipt_file" ] \
    || fail "publication receipt is not a regular file: $receipt_file"
  unlink "$receipt_file" || fail "could not remove stale publication receipt: $receipt_file"
}

read_publication_receipt_owner() {
  receipt_file=$1
  [ -f "$receipt_file" ] && [ ! -L "$receipt_file" ] \
    || fail "publication receipt is not a regular file: $receipt_file"
  if ! exec 3< "$receipt_file"; then
    fail "could not read publication receipt: $receipt_file"
  fi
  receipt_record=
  receipt_value=
  receipt_extra=
  IFS=' ' read -r receipt_record receipt_value receipt_extra <&3 || true
  [ "$receipt_record" = version ] \
    && { [ "$receipt_value" = 1 ] || [ "$receipt_value" = 2 ]; } \
    && [ -z "$receipt_extra" ] \
    || fail "publication receipt has an invalid version record"
  IFS=' ' read -r receipt_record receipt_value receipt_extra <&3 || true
  exec 3<&-
  [ "$receipt_record" = owner ] && [ -n "$receipt_value" ] && [ -z "$receipt_extra" ] \
    || fail "publication receipt has an invalid owner record"
  validate_owner "$receipt_value"
  publication_receipt_owner=$receipt_value
}

clear_foreign_publication_receipt() {
  receipt_file="$1/.issue-publication.receipt"
  expected_owner=$2
  if [ ! -e "$receipt_file" ] && [ ! -L "$receipt_file" ]; then
    return
  fi
  read_publication_receipt_owner "$receipt_file"
  if [ "$publication_receipt_owner" = "$expected_owner" ]; then
    return
  fi
  unlink "$receipt_file" || fail "could not remove stale publication receipt: $receipt_file"
}

remove_owned_publication_receipt() {
  receipt_file="$1/.issue-publication.receipt"
  expected_owner=$2
  if [ ! -e "$receipt_file" ] && [ ! -L "$receipt_file" ]; then
    return
  fi
  read_publication_receipt_owner "$receipt_file"
  [ "$publication_receipt_owner" = "$expected_owner" ] \
    || fail "publication receipt belongs to a different owner"
  unlink "$receipt_file" || fail "could not remove publication receipt: $receipt_file"
}

normalize_receipt_issue_ids() {
  receipt_issue_ids=
  for requested_issue_id in "$@"; do
    normalize_issue_id "$requested_issue_id"
    case " $receipt_issue_ids " in
      *" $normalized_issue_id "*) fail "publication receipt contains duplicate issue ID: $normalized_issue_id" ;;
    esac
    receipt_issue_ids="$receipt_issue_ids $normalized_issue_id"
  done
}

require_receipt_reservation_coverage() {
  coverage_siw_dir=$1
  coverage_owner=$2
  coverage_issue_ids=$3
  reservation_root="$coverage_siw_dir/.issue-id-reservations"
  if [ ! -e "$reservation_root" ] && [ ! -L "$reservation_root" ]; then
    return
  fi
  [ ! -L "$reservation_root" ] || fail "reservation root must not be a symlink: $reservation_root"
  require_enumerable_directory "$reservation_root"
  for reservation_claim in "$reservation_root"/ISSUE-*; do
    if [ ! -e "$reservation_claim" ] && [ ! -L "$reservation_claim" ]; then
      continue
    fi
    reservation_issue_id=${reservation_claim##*/ISSUE-}
    validate_issue_id "$reservation_issue_id"
    read_claim "$reservation_claim"
    case " $coverage_issue_ids " in
      *" $reservation_issue_id "*)
        [ "$recorded_owner" = "$coverage_owner" ] \
          || fail "publication receipt issue ID is reserved by a different owner: $reservation_issue_id"
        ;;
      *)
        [ "$recorded_owner" != "$coverage_owner" ] \
          || fail "publication receipt omits owned reservation: $reservation_issue_id"
        ;;
    esac
  done
}

validate_receipt_views() {
  view_state_file=$1
  view_issue_ids=$2
  view_baseline_file=${3:-}
  [ -n "$view_baseline_file" ] || view_baseline_file=/dev/null
  if ! view_error=$(awk -v requested="$view_issue_ids" -v baseline_file="$view_baseline_file" '
    BEGIN {
      count = split(requested, values, /[[:space:]]+/)
      for (idx = 1; idx <= count; idx++) {
        if (values[idx] != "") {
          ids[++id_count] = values[idx]
          wanted[values[idx]] = 1
        }
      }
    }
    FILENAME == baseline_file {
      if ($1 == "issue" && wanted[$2]) {
        baseline_issue_count[$2]++
        if ($3 == "1") baseline_heading_valid[$2]++
      } else if ($1 == "overview-issue" && wanted[$2]) {
        baseline_overview_count[$2]++
      } else if ($1 == "log-issue" && wanted[$2]) {
        baseline_log_count[$2]++
      }
      next
    }
    $1 == "issue" && wanted[$2] {
      issue_count[$2]++
      if ($3 == "1") heading_valid[$2]++
    }
    $1 == "overview-issue" && wanted[$2] { overview_count[$2]++ }
    $1 == "log-issue" && wanted[$2] { log_count[$2]++ }
    END {
      for (idx = 1; idx <= id_count; idx++) {
        id = ids[idx]
        if (issue_count[id] == 0) {
          removed_from_current_views = overview_count[id] == 0
          canonical_in_baseline = baseline_issue_count[id] == 1 \
            && baseline_heading_valid[id] == 1 \
            && baseline_overview_count[id] == 1 \
            && baseline_log_count[id] > 0
          if (removed_from_current_views && canonical_in_baseline) {
            continue
          }
          print "cannot publish receipt before the issue file exists: " id
          exit 1
        }
        if (issue_count[id] != 1) {
          print "multiple issue files exist for " id
          exit 1
        }
        if (heading_valid[id] != 1) {
          print "issue file heading does not identify " id
          exit 1
        }
        if (overview_count[id] == 0) {
          print "overview does not reference " id " in an issue row"
          exit 1
        }
        if (overview_count[id] != 1) {
          print "overview contains multiple issue rows for " id
          exit 1
        }
        if (log_count[id] == 0) {
          print "log does not reference " id " in a publication entry"
          exit 1
        }
      }
    }
  ' "$view_baseline_file" "$view_state_file"); then
    fail "$view_error"
  fi
}

derive_changed_issue_ids() {
  baseline_manifest=$1
  current_manifest=$2
  cleanup_changed_ids_temp
  changed_ids_temp=$(umask 077 && mktemp "${TMPDIR:-/tmp}/siw-publication-changed-ids.XXXXXX") \
    || fail "could not prepare changed issue validation"
  install_cleanup_traps
  awk '
    function remember(side, kind, id, line, key) {
      key = kind SUBSEP id
      all_ids[id] = 1
      if (side == "baseline") baseline[key] = baseline[key] line "\n"
      else current[key] = current[key] line "\n"
    }
    function consume(side, line, kind, id, key, record_key) {
      kind = $1
      if (kind == "overview" || kind == "log") {
        if (side == "baseline") raw_baseline[kind] = $2
        else raw_current[kind] = $2
      } else if (kind == "overview-remainder" || kind == "log-remainder") {
        if (side == "baseline") remainder_baseline[kind] = $2
        else remainder_current[kind] = $2
      } else if (kind == "overview-general-parallelization") {
        if (side == "baseline") baseline_general_parallelization = baseline_general_parallelization line "\n"
        else current_general_parallelization = current_general_parallelization line "\n"
      } else if (kind == "issue" || kind == "overview-issue" || kind == "log-issue") {
        remember(side, kind, $2, line)
        if (kind == "log-issue") {
          record_key = $2 SUBSEP line
          if (side == "baseline") baseline_log_records[record_key]++
          else current_log_records[record_key]++
        }
      } else if (kind == "other-issue") {
        key = line
        all_other[key] = 1
        if (side == "baseline") baseline_other[key] = 1
        else current_other[key] = 1
      }
    }
    FNR == NR { consume("baseline", $0); next }
    { consume("current", $0) }
    END {
      for (key in current_log_records) {
        if (current_log_records[key] > baseline_log_records[key]) {
          split(key, record_parts, SUBSEP)
          has_new_log_record[record_parts[1]] = 1
        }
      }
      for (id in all_ids) {
        issue_key = "issue" SUBSEP id
        overview_key = "overview-issue" SUBSEP id
        log_key = "log-issue" SUBSEP id
        issue_changed = baseline[issue_key] != current[issue_key]
        overview_changed = baseline[overview_key] != current[overview_key]
        log_changed = baseline[log_key] != current[log_key]
        if (issue_changed || overview_changed || log_changed) changed[id] = 1
        if (overview_changed && current[issue_key] != "" && !has_new_log_record[id]) {
          missing_log_record[id] = 1
        }
      }
      if (baseline_general_parallelization != current_general_parallelization) {
        for (id in all_ids) {
          issue_key = "issue" SUBSEP id
          if (id ~ /^G-/ && baseline[issue_key] != current[issue_key]) {
            general_parallelization_attributed = 1
          }
        }
        if (!general_parallelization_attributed) unattributed_overview = 1
      }
      for (key in all_other) {
        if (baseline_other[key] != current_other[key]) other_changed = 1
      }
      for (id in changed) print id
      for (id in missing_log_record) print "__MISSING_LOG_UPDATE__:" id
      if (remainder_baseline["overview-remainder"] != remainder_current["overview-remainder"]) {
        unattributed_overview = 1
      }
      if (unattributed_overview) print "__UNATTRIBUTED_OVERVIEW__"
      if (raw_baseline["log"] != "missing" \
        && remainder_baseline["log-remainder"] != remainder_current["log-remainder"]) {
        print "__UNATTRIBUTED_LOG__"
      }
      if (other_changed) print "__UNATTRIBUTED_ISSUE__"
    }
  ' "$baseline_manifest" "$current_manifest" > "$changed_ids_temp" \
    || fail "could not compare publication baseline with current state"
}

require_changed_ids_in_receipt() {
  changed_receipt_issue_ids=$1
  derive_changed_issue_ids "$2" "$3"
  while IFS= read -r changed_issue_id || [ -n "$changed_issue_id" ]; do
    case "$changed_issue_id" in
      __MISSING_LOG_UPDATE__:*)
        missing_log_issue_id=${changed_issue_id#__MISSING_LOG_UPDATE__:}
        fail "overview issue row changed without a new log publication entry: $missing_log_issue_id"
        ;;
      __UNATTRIBUTED_OVERVIEW__)
        fail "overview changed without a canonical issue-row change"
        ;;
      __UNATTRIBUTED_LOG__)
        fail "log changed without a recognized publication entry"
        ;;
      __UNATTRIBUTED_ISSUE__)
        fail "a noncanonical issue file changed during publication"
        ;;
    esac
    case " $changed_receipt_issue_ids " in
      *" $changed_issue_id "*) ;;
      *) fail "publication receipt omits changed issue ID: $changed_issue_id" ;;
    esac
  done < "$changed_ids_temp"
}

# All state inputs are required arguments, including an empty baseline hash for a
# legacy claim. Never fall back to values left by a previous calculation.
verify_publication_receipt_against_state() {
  [ "$#" -eq 8 ] || fail "publication receipt verification requires explicit current state"
  siw_dir=$1
  owner=$2
  requested_receipt_issue_ids=$3
  receipt_current_state_hash=$4
  receipt_current_overview_hash=$5
  receipt_current_log_hash=$6
  receipt_current_manifest=$7
  receipt_baseline_hash=$8
  validate_hash "$receipt_current_state_hash" "current publication state hash"
  validate_hash "$receipt_current_overview_hash" "current publication overview hash"
  validate_hash "$receipt_current_log_hash" "current publication log hash"
  [ -f "$receipt_current_manifest" ] && [ ! -L "$receipt_current_manifest" ] \
    || fail "current publication state manifest is required"
  if [ -n "$receipt_baseline_hash" ]; then
    validate_hash "$receipt_baseline_hash" "publication baseline hash"
  fi
  receipt_file="$siw_dir/.issue-publication.receipt"
  [ -f "$receipt_file" ] && [ ! -L "$receipt_file" ] \
    || fail "publication receipt is required before ownership can be released"
  if ! exec 3< "$receipt_file"; then
    fail "could not read publication receipt: $receipt_file"
  fi
  IFS=' ' read -r receipt_record receipt_value receipt_extra <&3 || true
  [ "$receipt_record" = version ] && [ "$receipt_value" = 2 ] && [ -z "$receipt_extra" ] \
    || fail "publication receipt has an invalid version record"
  IFS=' ' read -r receipt_record receipt_value receipt_extra <&3 || true
  [ "$receipt_record" = owner ] && [ -n "$receipt_value" ] && [ -z "$receipt_extra" ] \
    || fail "publication receipt has an invalid owner record"
  validate_owner "$receipt_value"
  [ "$receipt_value" = "$owner" ] || fail "publication receipt belongs to a different owner"
  IFS=' ' read -r receipt_record receipt_value receipt_extra <&3 || true
  [ "$receipt_record" = state ] && [ -z "$receipt_extra" ] \
    || fail "publication receipt has an invalid state record"
  validate_hash "$receipt_value" "publication receipt state hash"
  receipt_state_hash=$receipt_value
  IFS=' ' read -r receipt_record receipt_value receipt_extra <&3 || true
  [ "$receipt_record" = overview ] && [ -z "$receipt_extra" ] \
    || fail "publication receipt has an invalid overview record"
  validate_hash "$receipt_value" "publication receipt overview hash"
  receipt_overview_hash=$receipt_value
  IFS=' ' read -r receipt_record receipt_value receipt_extra <&3 || true
  [ "$receipt_record" = log ] && [ -z "$receipt_extra" ] \
    || fail "publication receipt has an invalid log record"
  validate_hash "$receipt_value" "publication receipt log hash"
  receipt_log_hash=$receipt_value

  verified_receipt_issue_ids=
  receipt_issue_count=0
  while
    receipt_record=
    receipt_issue_id=
    receipt_extra=
    IFS=' ' read -r receipt_record receipt_issue_id receipt_extra <&3 \
      || [ -n "$receipt_record$receipt_issue_id$receipt_extra" ]
  do
    [ "$receipt_record" = issue ] && [ -n "$receipt_issue_id" ] && [ -z "$receipt_extra" ] \
      || fail "publication receipt has an invalid issue record"
    validate_issue_id "$receipt_issue_id"
    case " $verified_receipt_issue_ids " in
      *" $receipt_issue_id "*) fail "publication receipt contains duplicate issue ID: $receipt_issue_id" ;;
    esac
    verified_receipt_issue_ids="$verified_receipt_issue_ids $receipt_issue_id"
    receipt_issue_count=$((receipt_issue_count + 1))
  done
  exec 3<&-

  [ "$receipt_current_overview_hash" = "$receipt_overview_hash" ] \
    || fail "publication receipt does not match the current overview"
  [ "$receipt_current_log_hash" = "$receipt_log_hash" ] \
    || fail "publication receipt does not match the current log"
  [ "$receipt_current_state_hash" = "$receipt_state_hash" ] \
    || fail "publication receipt does not match the current SIW issue state"
  if [ "$receipt_issue_count" -eq 0 ] && [ -n "$receipt_baseline_hash" ]; then
    fail "publication receipt must contain at least one issue record for non-legacy publication"
  fi
  for requested_issue_id in $requested_receipt_issue_ids; do
    case " $verified_receipt_issue_ids " in
      *" $requested_issue_id "*) ;;
      *) fail "publication receipt does not include issue ID: $requested_issue_id" ;;
    esac
  done
  require_receipt_reservation_coverage "$siw_dir" "$owner" "$verified_receipt_issue_ids"
  receipt_baseline_manifest=
  if [ -n "$receipt_baseline_hash" ]; then
    ensure_publication_baseline "$siw_dir" "$owner" "$receipt_baseline_hash" \
      "$receipt_current_state_hash" "$receipt_current_manifest"
    receipt_baseline_manifest=$baseline_state_temp
  fi
  validate_receipt_views "$receipt_current_manifest" "$verified_receipt_issue_ids" "$receipt_baseline_manifest"
  if [ -n "$receipt_baseline_hash" ]; then
    require_changed_ids_in_receipt "$verified_receipt_issue_ids" "$receipt_baseline_manifest" "$receipt_current_manifest"
  fi
}

publish_receipt() {
  siw_dir=$1
  owner=$2
  shift 2
  require_publication_owner "$siw_dir/.issue-publication.lock" "$owner"
  cleanup_baseline_temps
  normalize_receipt_issue_ids "$@"
  if [ -z "$receipt_issue_ids" ] && [ -n "$publication_baseline_hash" ]; then
    fail "publish-receipt requires at least one issue ID for non-legacy publication"
  fi
  calculate_publication_state "$siw_dir"
  [ -z "$publication_log_missing" ] \
    || fail "SIW log must exist before a publication receipt can be written"
  if [ -n "$publication_baseline_hash" ]; then
    ensure_publication_baseline "$siw_dir" "$owner" "$publication_baseline_hash" "$publication_state_hash" "$state_temp"
  fi
  require_receipt_reservation_coverage "$siw_dir" "$owner" "$receipt_issue_ids"
  validate_receipt_views "$state_temp" "$receipt_issue_ids" "${baseline_state_temp:-}"
  if [ -n "$publication_baseline_hash" ]; then
    require_changed_ids_in_receipt "$receipt_issue_ids" "$baseline_state_temp" "$state_temp"
  fi

  receipt_file="$siw_dir/.issue-publication.receipt"
  if [ -e "$receipt_file" ] || [ -L "$receipt_file" ]; then
    [ -f "$receipt_file" ] && [ ! -L "$receipt_file" ] \
      || fail "publication receipt is not a regular file: $receipt_file"
  fi
  receipt_temp=$(umask 077 && mktemp "$siw_dir/.siw-publication-receipt.XXXXXX") \
    || fail "could not prepare publication receipt in $siw_dir"
  install_cleanup_traps
  {
    printf 'version 2\n'
    printf 'owner %s\n' "$owner"
    printf 'state %s\n' "$publication_state_hash"
    printf 'overview %s\n' "$overview_hash"
    printf 'log %s\n' "$log_hash"
    for receipt_issue_id in $receipt_issue_ids; do
      printf 'issue %s\n' "$receipt_issue_id"
    done
  } > "$receipt_temp" || fail "could not prepare publication receipt: $receipt_temp"
  mv "$receipt_temp" "$receipt_file" || fail "could not publish receipt: $receipt_file"
  receipt_temp=
  verify_publication_receipt_against_state "$siw_dir" "$owner" "$receipt_issue_ids" \
    "$publication_state_hash" "$overview_hash" "$log_hash" "$state_temp" \
    "$publication_baseline_hash"
}

verify_publication_receipt() {
  siw_dir=$1
  owner=$2
  shift 2
  require_publication_owner "$siw_dir/.issue-publication.lock" "$owner"
  cleanup_baseline_temps
  normalize_receipt_issue_ids "$@"
  calculate_publication_state "$siw_dir"
  [ -z "$publication_log_missing" ] \
    || fail "publication receipt does not match the current log"
  verify_publication_receipt_against_state "$siw_dir" "$owner" "$receipt_issue_ids" \
    "$publication_state_hash" "$overview_hash" "$log_hash" "$state_temp" \
    "$publication_baseline_hash"
}

require_publication_evidence() {
  siw_dir=$1
  owner=$2
  shift 2
  receipt_file="$siw_dir/.issue-publication.receipt"
  if [ -e "$receipt_file" ] || [ -L "$receipt_file" ]; then
    verify_publication_receipt "$siw_dir" "$owner" "$@"
    return
  fi
  require_publication_owner "$siw_dir/.issue-publication.lock" "$owner"
  [ -n "$publication_baseline_hash" ] \
    || fail "publication receipt is required before ownership can be released"
  calculate_publication_state "$siw_dir"
  ensure_publication_baseline "$siw_dir" "$owner" "$publication_baseline_hash" "$publication_state_hash" "$state_temp"
  [ "$publication_state_hash" = "$publication_baseline_hash" ] \
    || fail "publication receipt is required because SIW state changed"
}
