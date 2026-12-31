# shellcheck shell=sh
#
# Classify the lines of the SIW overview and log, so that issue records and the
# rest of each file can be hashed separately, and store the hashes from before a
# publication as its baseline.
#
# Sourced by ../siw-issue-reservation.sh, whose header holds the locking and
# recovery contract. Tests: trackbed/tests/siw-issue-reservation.bats

# Both hash remainder and issue records use this classification. Emit source
# lines unchanged, in source order, including repeated issue IDs in log entries.
classify_publication_view() {
  awk -v view="$1" -v output="$2" '
    {
      line = $0
      if (view == "overview") {
        if (line ~ /^##[[:space:]]+General([[:space:]]|$)/) in_general = 1
        else if (line ~ /^##[[:space:]]+/) in_general = 0
        if (output == "issues" && in_general && line ~ /^[[:space:]]*\*\*Parallelization:\*\*/) {
          print "overview-general-parallelization\t" line
        }
        token = ""
        if (line ~ /^[[:space:]]*\|/) {
          token = line
          sub(/^[[:space:]]*\|[[:space:]]*/, "", token)
          sub(/[[:space:]]*\|.*/, "", token)
          sub(/^ISSUE-/, "", token)
        }
        if (token ~ /^(G|P[1-9][0-9]*)-[0-9][0-9][0-9]+$/) {
          if (output == "issues") print "overview-issue " token "\t" line
          next
        }
        if (output == "issues") next
        if (line ~ /^[[:space:]]*$/) next
        if (line ~ /^#[[:space:]]+Open Issues([[:space:]]+Overview)?[[:space:]]*$/) next
        if (line ~ /^##[[:space:]]+General([[:space:]]|$)/) next
        if (line ~ /^##[[:space:]]+Phase[[:space:]]+[1-9][0-9]*([[:space:]]|:|$)/) next
        if (line ~ /^[[:space:]]*\*\*Parallelization:\*\*/) next
        if (token == "#" || token == "_None_" || token ~ /^[-:]+$/) next
      } else {
        if (line ~ /^##[[:space:]]+Current Progress([[:space:]]|$)/) {
          in_progress = 1
          next
        }
        if (line ~ /^##[[:space:]]+/) in_progress = 0
        accepted = (line ~ /^[[:space:]]*-[[:space:]]+(Created|Updated)[[:space:]]+/)
        if (in_progress && line ~ /^[[:space:]]*-[[:space:]]+/) accepted = 1
        has_issue_id = 0
        if (accepted) {
          rest = line
          while (match(rest, /(ISSUE-)?(G|P[1-9][0-9]*)-[0-9][0-9][0-9]+/)) {
            token = substr(rest, RSTART, RLENGTH)
            sub(/^ISSUE-/, "", token)
            if (output == "issues") print "log-issue " token "\t" line
            has_issue_id = 1
            rest = substr(rest, RSTART + RLENGTH)
          }
        }
        if (output == "issues" || has_issue_id) next
        if (line ~ /^[[:space:]]*$/ || line ~ /^#[[:space:]]+Log[[:space:]]*$/) next
      }
      print line
    }
  ' "$3"
}

calculate_publication_state() {
  publication_siw_dir=$1
  overview_path="$publication_siw_dir/OPEN_ISSUES_OVERVIEW.md"
  log_path="$publication_siw_dir/LOG.md"
  issues_path="$publication_siw_dir/issues"
  cleanup_state_temp
  cleanup_remainder_temps
  cleanup_hash_temps
  state_temp=$(umask 077 && mktemp "$publication_siw_dir/.siw-publication-state.XXXXXX") \
    || fail "could not prepare SIW publication state in $publication_siw_dir"
  hashes_temp=$(umask 077 && mktemp "${TMPDIR:-/tmp}/siw-publication-hashes.XXXXXX") \
    || fail "could not prepare batched publication hashes"
  install_cleanup_traps

  [ -f "$overview_path" ] && [ ! -L "$overview_path" ] \
    || fail "SIW overview must be a non-symlink regular file: $overview_path"

  if [ ! -e "$log_path" ] && [ ! -L "$log_path" ]; then
    publication_log_missing=1
  else
    [ -f "$log_path" ] && [ ! -L "$log_path" ] \
      || fail "SIW log must be a non-symlink regular file: $log_path"
    publication_log_missing=
  fi

  overview_remainder_temp=$(umask 077 && mktemp "${TMPDIR:-/tmp}/siw-overview-remainder.XXXXXX") \
    || fail "could not prepare normalized SIW overview"
  classify_publication_view overview remainder "$overview_path" > "$overview_remainder_temp" \
    || fail "could not normalize SIW overview"

  log_remainder_temp=
  if [ -z "$publication_log_missing" ]; then
    log_remainder_temp=$(umask 077 && mktemp "${TMPDIR:-/tmp}/siw-log-remainder.XXXXXX") \
      || fail "could not prepare normalized SIW log"
    classify_publication_view log remainder "$log_path" > "$log_remainder_temp" \
      || fail "could not normalize SIW log"
  fi

  set -- "$overview_path"
  if [ -z "$publication_log_missing" ]; then
    set -- "$@" "$log_path"
  fi
  set -- "$@" "$overview_remainder_temp"
  if [ -z "$publication_log_missing" ]; then
    set -- "$@" "$log_remainder_temp"
  fi

  publication_issue_path_count=0
  if [ -e "$issues_path" ] || [ -L "$issues_path" ]; then
    [ -d "$issues_path" ] && [ ! -L "$issues_path" ] \
      || fail "SIW issues path must be a non-symlink directory: $issues_path"
    require_enumerable_directory "$issues_path"
    for issue_path in "$issues_path"/ISSUE-*.md; do
      if [ ! -e "$issue_path" ] && [ ! -L "$issue_path" ]; then
        continue
      fi
      [ -f "$issue_path" ] && [ ! -L "$issue_path" ] \
        || fail "issue path is not a regular file: $issue_path"
      case "${issue_path##*/}" in
        *'
'*) fail "issue filenames must not contain newlines: $issue_path" ;;
      esac
      set -- "$@" "$issue_path"
      publication_issue_path_count=$((publication_issue_path_count + 1))
    done
  fi

  hash_files "$hashes_temp" "$@"
  if ! exec 3< "$hashes_temp"; then
    fail "could not read batched publication hashes"
  fi

  read_publication_hash_pair "$overview_path" overview
  overview_hash=$hash_pair_hash
  printf 'overview %s\n' "$overview_hash" > "$state_temp" \
    || fail "could not write temporary SIW publication state: $state_temp"
  if [ -n "$publication_log_missing" ]; then
    printf 'log missing\n' >> "$state_temp" \
      || fail "could not write temporary SIW publication state: $state_temp"
  else
    read_publication_hash_pair "$log_path" log
    log_hash=$hash_pair_hash
    printf 'log %s\n' "$log_hash" >> "$state_temp" \
      || fail "could not write temporary SIW publication state: $state_temp"
  fi
  read_publication_hash_pair "$overview_remainder_temp" "normalized overview"
  overview_remainder_hash=$hash_pair_hash
  printf 'overview-remainder %s\n' "$overview_remainder_hash" >> "$state_temp" \
    || fail "could not write temporary SIW publication state: $state_temp"
  if [ -n "$publication_log_missing" ]; then
    printf 'log-remainder missing\n' >> "$state_temp" \
      || fail "could not write temporary SIW publication state: $state_temp"
  else
    read_publication_hash_pair "$log_remainder_temp" "normalized log"
    log_remainder_hash=$hash_pair_hash
    printf 'log-remainder %s\n' "$log_remainder_hash" >> "$state_temp" \
      || fail "could not write temporary SIW publication state: $state_temp"
  fi

  publication_issue_ids=
  publication_issue_pairs_read=0
  while [ "$publication_issue_pairs_read" -lt "$publication_issue_path_count" ]; do
    IFS= read -r hash_pair_line <&3 || fail "missing issue hash from batched publication state"
    issue_hash=${hash_pair_line%%"$hash_pair_delimiter"*}
    issue_path=${hash_pair_line#*"$hash_pair_delimiter"}
    validate_hash "$issue_hash" "calculated issue hash"
    publication_issue_pairs_read=$((publication_issue_pairs_read + 1))

    issue_name=${issue_path##*/}
    issue_stem=${issue_name#ISSUE-}
    issue_stem=${issue_stem%.md}
    candidate_prefix=${issue_stem%%-*}
    candidate_rest=${issue_stem#*-}
    candidate_number=${candidate_rest%%-*}
    candidate_title=${candidate_rest#*-}
    candidate_id="$candidate_prefix-$candidate_number"
    if [ "$candidate_rest" = "$issue_stem" ] || [ "$candidate_title" = "$candidate_rest" ] \
      || [ -z "$candidate_title" ] || ! is_valid_issue_id "$candidate_id"; then
      printf 'other-issue %s %s\n' "$issue_hash" "$issue_name" >> "$state_temp" \
        || fail "could not write temporary SIW publication state: $state_temp"
      continue
    fi
    case " $publication_issue_ids " in
      *" $candidate_id "*) fail "multiple issue files exist for $candidate_id" ;;
    esac
    publication_issue_ids="$publication_issue_ids $candidate_id"
    issue_heading=
    IFS= read -r issue_heading < "$issue_path" || true
    case "$issue_heading" in
      "# ISSUE-$candidate_id: "*) heading_valid=1 ;;
      *) heading_valid=0 ;;
    esac
    printf 'issue %s %s %s %s\n' "$candidate_id" "$heading_valid" "$issue_hash" "$issue_name" >> "$state_temp" \
      || fail "could not write temporary SIW publication state: $state_temp"
  done
  extra_hash=
  if IFS= read -r extra_hash <&3 || [ -n "$extra_hash" ]; then
    fail "unexpected extra hash in batched publication state"
  fi
  exec 3<&-
  cleanup_hash_temps
  cleanup_remainder_temps

  classify_publication_view overview issues "$overview_path" >> "$state_temp" \
    || fail "could not index SIW overview issue rows"

  if [ -z "$publication_log_missing" ]; then
    classify_publication_view log issues "$log_path" >> "$state_temp" \
      || fail "could not index SIW log issue entries"
  fi

  hash_file "$state_temp"
  publication_state_hash=$calculated_hash
}

write_publication_baseline() {
  baseline_siw_dir=$1
  baseline_owner=$2
  baseline_hash=$3
  baseline_manifest_to_write=$4
  baseline_file="$baseline_siw_dir/.issue-publication.baseline"
  baseline_temp=$(umask 077 && mktemp "$baseline_siw_dir/.siw-publication-baseline.XXXXXX") \
    || fail "could not prepare publication baseline in $baseline_siw_dir"
  install_cleanup_traps
  {
    printf 'version 1\n'
    printf 'owner %s\n' "$baseline_owner"
    printf 'state %s\n' "$baseline_hash"
    while IFS= read -r baseline_line || [ -n "$baseline_line" ]; do
      printf '%s\n' "$baseline_line"
    done < "$baseline_manifest_to_write"
  } > "$baseline_temp" || fail "could not prepare publication baseline: $baseline_temp"
  mv "$baseline_temp" "$baseline_file" || fail "could not publish baseline: $baseline_file"
  baseline_temp=
}

read_publication_baseline() {
  baseline_file=$1
  [ -f "$baseline_file" ] && [ ! -L "$baseline_file" ] \
    || fail "publication baseline is not a regular file: $baseline_file"
  cleanup_baseline_temps
  baseline_state_temp=$(umask 077 && mktemp "${TMPDIR:-/tmp}/siw-publication-baseline-state.XXXXXX") \
    || fail "could not prepare publication baseline validation"
  install_cleanup_traps
  if ! exec 3< "$baseline_file"; then
    fail "could not read publication baseline: $baseline_file"
  fi
  IFS=' ' read -r baseline_record baseline_value baseline_extra <&3 || true
  [ "$baseline_record" = version ] && [ "$baseline_value" = 1 ] && [ -z "$baseline_extra" ] \
    || fail "publication baseline has an invalid version record"
  IFS=' ' read -r baseline_record baseline_value baseline_extra <&3 || true
  [ "$baseline_record" = owner ] && [ -n "$baseline_value" ] && [ -z "$baseline_extra" ] \
    || fail "publication baseline has an invalid owner record"
  validate_owner "$baseline_value"
  publication_baseline_owner=$baseline_value
  IFS=' ' read -r baseline_record baseline_value baseline_extra <&3 || true
  [ "$baseline_record" = state ] && [ -z "$baseline_extra" ] \
    || fail "publication baseline has an invalid state record"
  validate_hash "$baseline_value" "publication baseline state hash"
  publication_baseline_state_hash=$baseline_value
  while IFS= read -r baseline_line <&3 || [ -n "$baseline_line" ]; do
    printf '%s\n' "$baseline_line" >> "$baseline_state_temp" \
      || fail "could not copy publication baseline state"
  done
  exec 3<&-
  hash_file "$baseline_state_temp"
  [ "$calculated_hash" = "$publication_baseline_state_hash" ] \
    || fail "publication baseline state is corrupted"
}

ensure_publication_baseline() {
  [ "$#" -eq 5 ] || fail "publication baseline requires explicit current state"
  baseline_siw_dir=$1
  baseline_owner=$2
  expected_baseline_hash=$3
  baseline_current_hash=$4
  baseline_current_manifest=$5
  baseline_file="$baseline_siw_dir/.issue-publication.baseline"
  if [ -e "$baseline_file" ] || [ -L "$baseline_file" ]; then
    read_publication_baseline "$baseline_file"
    if [ "$publication_baseline_owner" = "$baseline_owner" ] \
      && [ "$publication_baseline_state_hash" = "$expected_baseline_hash" ]; then
      return
    fi
    unlink "$baseline_file" || fail "could not remove stale publication baseline: $baseline_file"
    cleanup_baseline_temps
  fi
  [ "$baseline_current_hash" = "$expected_baseline_hash" ] \
    || fail "publication baseline is missing after SIW state changed; preserve ownership for manual recovery"
  write_publication_baseline "$baseline_siw_dir" "$baseline_owner" "$expected_baseline_hash" "$baseline_current_manifest"
  read_publication_baseline "$baseline_file"
}

remove_owned_publication_baseline() {
  baseline_siw_dir=$1
  expected_owner=$2
  baseline_file="$baseline_siw_dir/.issue-publication.baseline"
  if [ ! -e "$baseline_file" ] && [ ! -L "$baseline_file" ]; then
    return
  fi
  read_publication_baseline "$baseline_file"
  [ "$publication_baseline_owner" = "$expected_owner" ] \
    || fail "publication baseline belongs to a different owner"
  cleanup_baseline_temps
  unlink "$baseline_file" || fail "could not remove publication baseline: $baseline_file"
}

clear_stale_publication_baseline() {
  baseline_file="$1/.issue-publication.baseline"
  if [ ! -e "$baseline_file" ] && [ ! -L "$baseline_file" ]; then
    return
  fi
  [ -f "$baseline_file" ] && [ ! -L "$baseline_file" ] \
    || fail "publication baseline is not a regular file: $baseline_file"
  unlink "$baseline_file" || fail "could not remove stale publication baseline: $baseline_file"
}
