# shellcheck shell=sh
#
# Create, check, and remove the directories that reserve issue IDs.
#
# Sourced by ../siw-issue-reservation.sh, whose header holds the locking and
# recovery contract. Tests: trackbed/tests/siw-issue-reservation.bats

prepare_reservation_root() {
  reservation_root=$1
  [ ! -L "$reservation_root" ] || fail "reservation root must not be a symlink: $reservation_root"
  if [ -e "$reservation_root" ]; then
    [ -d "$reservation_root" ] || fail "reservation root is not a directory: $reservation_root"
    return
  fi
  if ! mkdir_error=$(mkdir "$reservation_root" 2>&1); then
    [ -d "$reservation_root" ] && return
    fail "could not create reservation root $reservation_root: $mkdir_error"
  fi
}

require_enumerable_directory() {
  directory=$1
  [ -d "$directory" ] || fail "directory does not exist: $directory"
  [ -x "$directory" ] || fail "could not enumerate directory: $directory"
  ls -A "$directory" > /dev/null 2>&1 || fail "could not enumerate directory: $directory"
}

require_no_owned_reservations() {
  siw_dir=$1
  owner=$2
  reservation_root="$siw_dir/.issue-id-reservations"
  if [ ! -e "$reservation_root" ] && [ ! -L "$reservation_root" ]; then
    return
  fi
  [ ! -L "$reservation_root" ] || fail "reservation root must not be a symlink: $reservation_root"
  require_enumerable_directory "$reservation_root"
  for reservation_dir in "$reservation_root"/ISSUE-*; do
    if [ ! -e "$reservation_dir" ] && [ ! -L "$reservation_dir" ]; then
      continue
    fi
    read_owner "$reservation_dir"
    [ "$recorded_owner" != "$owner" ] || fail "release or abandon owned issue reservations before releasing publication: ${reservation_dir##*/}"
  done
}

validate_reservation_state() {
  siw_dir=$1
  reservation_root="$siw_dir/.issue-id-reservations"
  if [ ! -e "$reservation_root" ] && [ ! -L "$reservation_root" ]; then
    return
  fi
  [ ! -L "$reservation_root" ] || fail "reservation root must not be a symlink: $reservation_root"
  [ -d "$reservation_root" ] || fail "reservation root is not a directory: $reservation_root"
  require_enumerable_directory "$reservation_root"
  scan_reservation_claims "$reservation_root" ''
}

locate_issue_file() {
  siw_dir=$1
  issue_id=$2
  require_enumerable_directory "$siw_dir/issues"
  issue_file=
  for issue_path in "$siw_dir"/issues/ISSUE-"$issue_id"-*.md; do
    if [ ! -e "$issue_path" ] && [ ! -L "$issue_path" ]; then
      continue
    fi
    [ -f "$issue_path" ] && [ ! -L "$issue_path" ] || fail "issue path is not a regular file: $issue_path"
    [ -z "$issue_file" ] || fail "multiple issue files exist for $issue_id"
    issue_file=$issue_path
  done
}

overview_high_watermark() {
  overview=$1
  prefix=$2
  [ -f "$overview" ] || {
    echo 0
    return
  }
  awk -F '|' -v prefix="$prefix" '
    /^[[:space:]]*\|/ {
      token = $2
      gsub(/^[[:space:]]+|[[:space:]]+$/, "", token)
      sub(/^ISSUE-/, "", token)
      if (token ~ ("^" prefix "-[0-9][0-9][0-9]+$")) {
        sub(("^" prefix "-"), "", token)
        value = token + 0
        if (value > high) high = value
      }
    }
    END { print high + 0 }
  ' "$overview"
}

path_high_watermark() {
  pattern_dir=$1
  prefix=$2
  suffix=$3
  high=0
  seen_issue_numbers=
  require_enumerable_directory "$pattern_dir"
  for path in "$pattern_dir"/ISSUE-"$prefix"-*"$suffix"; do
    if [ ! -e "$path" ] && [ ! -L "$path" ]; then
      continue
    fi
    [ -f "$path" ] && [ ! -L "$path" ] || fail "issue path is not a regular file: $path"
    name=${path##*/}
    number=${name#ISSUE-"$prefix"-}
    if [ -n "$suffix" ]; then
      number=${number%"$suffix"}
    fi
    number=${number%%-*}
    case "$number" in
      '' | *[!0-9]*) continue ;;
    esac
    value=$number
    while [ "${value#0}" != "$value" ]; do
      value=${value#0}
    done
    [ -n "$value" ] || value=0
    case " $seen_issue_numbers " in
      *" $value "*) fail "multiple issue files exist for $prefix-$(printf '%03d' "$value")" ;;
    esac
    seen_issue_numbers="$seen_issue_numbers $value"
    [ "$value" -gt "$high" ] && high=$value
  done
  echo "$high"
}

scan_reservation_claims() {
  reservation_root=$1
  requested_prefix=$2
  reservation_high=0
  reservation_request_mappings=

  require_enumerable_directory "$reservation_root"
  for reservation_claim in "$reservation_root"/ISSUE-*; do
    if [ ! -e "$reservation_claim" ] && [ ! -L "$reservation_claim" ]; then
      continue
    fi
    reservation_name=${reservation_claim##*/}
    reservation_issue_id=${reservation_name#ISSUE-}
    validate_issue_id "$reservation_issue_id"
    read_claim "$reservation_claim"

    if [ "$issue_prefix" = "$requested_prefix" ]; then
      value=$issue_number
      while [ "${value#0}" != "$value" ]; do
        value=${value#0}
      done
      [ -n "$value" ] || value=0
      [ "$value" -gt "$reservation_high" ] && reservation_high=$value
      if [ -n "$recorded_request_key" ]; then
        reservation_request_mappings="$reservation_request_mappings $recorded_owner|$recorded_request_key|$reservation_issue_id"
      fi
    fi
  done
}

find_request_reservation() {
  requested_owner=$1
  requested_key=$2
  reserved_issue_id=
  for reservation_mapping in $reservation_request_mappings; do
    mapping_owner=${reservation_mapping%%|*}
    mapping_rest=${reservation_mapping#*|}
    mapping_key=${mapping_rest%%|*}
    if [ "$mapping_owner" = "$requested_owner" ] && [ "$mapping_key" = "$requested_key" ]; then
      reserved_issue_id=${mapping_rest#*|}
      return
    fi
  done
}

reserve_requested_ids() {
  siw_dir=$1
  prefix=$2
  owner=$3
  max_attempts=$4
  output_mode=$5
  shift 5
  lock_claim="$siw_dir/.issue-publication.lock"
  reservation_root="$siw_dir/.issue-id-reservations"

  require_publication_owner "$lock_claim" "$owner"
  mkdir -p "$siw_dir/issues"
  prepare_reservation_root "$reservation_root"
  scan_reservation_claims "$reservation_root" "$prefix"

  overview_high=$(overview_high_watermark "$siw_dir/OPEN_ISSUES_OVERVIEW.md" "$prefix")
  issue_high=$(path_high_watermark "$siw_dir/issues" "$prefix" '.md')
  high=$overview_high
  [ "$issue_high" -gt "$high" ] && high=$issue_high
  [ "$reservation_high" -gt "$high" ] && high=$reservation_high
  candidate=$((high + 1))

  for request_key in "$@"; do
    if [ -n "$request_key" ]; then
      validate_request_key "$request_key"
      find_request_reservation "$owner" "$request_key"
      if [ -n "$reserved_issue_id" ]; then
        if [ "$output_mode" = pairs ]; then
          printf '%s %s\n' "$request_key" "$reserved_issue_id"
        else
          printf '%s\n' "$reserved_issue_id"
        fi
        continue
      fi
    fi

    attempt=1
    while [ "$attempt" -le "$max_attempts" ]; do
      number=$(printf '%03d' "$candidate")
      issue_id="$prefix-$number"
      reservation_claim="$reservation_root/ISSUE-$issue_id"
      if create_owned_claim "$reservation_claim" "$owner" "$request_key"; then
        [ -z "$request_key" ] || reservation_request_mappings="$reservation_request_mappings $owner|$request_key|$issue_id"
        if [ "$output_mode" = pairs ]; then
          printf '%s %s\n' "$request_key" "$issue_id"
        else
          printf '%s\n' "$issue_id"
        fi
        candidate=$((candidate + 1))
        break
      fi
      if [ ! -e "$reservation_claim" ] && [ ! -L "$reservation_claim" ]; then
        fail "could not create reservation $reservation_claim: $claim_error"
      fi
      if [ -n "$request_key" ] && [ -f "$reservation_claim" ] && [ ! -L "$reservation_claim" ]; then
        read_claim "$reservation_claim"
        if [ "$recorded_owner" = "$owner" ] && [ "$recorded_request_key" = "$request_key" ]; then
          reservation_request_mappings="$reservation_request_mappings $owner|$request_key|$issue_id"
          if [ "$output_mode" = pairs ]; then
            printf '%s %s\n' "$request_key" "$issue_id"
          else
            printf '%s\n' "$issue_id"
          fi
          candidate=$((candidate + 1))
          break
        fi
      fi
      candidate=$((candidate + 1))
      attempt=$((attempt + 1))
    done
    [ "$attempt" -le "$max_attempts" ] || fail "could not reserve an issue ID after $max_attempts attempts"
  done
}

reserve_id() {
  siw_dir=$1
  prefix=$2
  owner=$3
  max_attempts=$4
  request_key=${5:-}
  reserve_requested_ids "$siw_dir" "$prefix" "$owner" "$max_attempts" ids "$request_key"
}

reserve_exact_id() {
  siw_dir=$1
  issue_id=$2
  owner=$3
  lock_claim="$siw_dir/.issue-publication.lock"
  reservation_root="$siw_dir/.issue-id-reservations"
  reservation_dir="$reservation_root/ISSUE-$issue_id"

  require_publication_owner "$lock_claim" "$owner"
  mkdir -p "$siw_dir/issues"
  prepare_reservation_root "$reservation_root"
  scan_reservation_claims "$reservation_root" "$issue_prefix"
  if ! create_owned_claim "$reservation_dir" "$owner" "exact-$issue_id"; then
    if [ -e "$reservation_dir" ] || [ -L "$reservation_dir" ]; then
      read_claim "$reservation_dir"
      if [ "$recorded_owner" = "$owner" ]; then
        echo "$issue_id"
        return 0
      fi
      fail "exact issue ID is already reserved: $issue_id"
    fi
    fail "could not create reservation $reservation_dir: $claim_error"
  fi
  echo "$issue_id"
}

release_reserved_ids() {
  release_siw_dir=$1
  release_owner=$2
  shift 2
  [ "$#" -ge 1 ] || fail "release-batch requires at least one issue ID"
  require_publication_owner "$release_siw_dir/.issue-publication.lock" "$release_owner"

  release_issue_ids=
  release_claim_count=0
  for requested_issue_id in "$@"; do
    normalize_issue_id "$requested_issue_id"
    release_issue_id=$normalized_issue_id
    case " $release_issue_ids " in
      *" $release_issue_id "*) fail "release contains duplicate issue ID: $release_issue_id" ;;
    esac
    release_issue_ids="$release_issue_ids $release_issue_id"
    locate_issue_file "$release_siw_dir" "$release_issue_id"
    [ -n "$issue_file" ] \
      || fail "cannot release $release_issue_id before its issue file exists; use abandon only before publication"
    reservation_claim="$release_siw_dir/.issue-id-reservations/ISSUE-$release_issue_id"
    if [ ! -e "$reservation_claim" ] && [ ! -L "$reservation_claim" ]; then
      continue
    fi
    [ -f "$reservation_claim" ] && [ ! -L "$reservation_claim" ] \
      || fail "reservation is not a regular ownership claim: $release_issue_id"
    require_owner "$reservation_claim" "$release_owner"
    release_claim_count=$((release_claim_count + 1))
  done

  [ "$release_claim_count" -gt 0 ] || return 0
  require_publication_evidence "$release_siw_dir" "$release_owner" "$@"
  for release_issue_id in $release_issue_ids; do
    reservation_claim="$release_siw_dir/.issue-id-reservations/ISSUE-$release_issue_id"
    if [ ! -e "$reservation_claim" ] && [ ! -L "$reservation_claim" ]; then
      continue
    fi
    remove_owned_claim "$reservation_claim" "$release_owner"
  done
}
