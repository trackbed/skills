# shellcheck shell=sh
#
# Validate the arguments of every subcommand, and stop with an error message on
# bad input. Defines fail(), which the other modules use.
#
# Sourced by ../siw-issue-reservation.sh, whose header holds the locking and
# recovery contract. Tests: trackbed/tests/siw-issue-reservation.bats

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

validate_owner() {
  case "$1" in
    '' | *[!A-Za-z0-9._:-]*) fail "owner token must use only letters, digits, '.', '_', ':', or '-'" ;;
  esac
}

validate_prefix() {
  case "$1" in
    G) return ;;
    P*) phase_number=${1#P} ;;
    *) fail "issue prefix must be G or P followed by a positive phase number" ;;
  esac
  case "$phase_number" in
    '' | *[!0-9]* | 0 | 0*) fail "issue prefix must be G or P followed by a positive phase number" ;;
  esac
}

is_valid_issue_id() {
  candidate_issue_prefix=${1%-*}
  candidate_issue_number=${1##*-}
  case "$candidate_issue_prefix" in
    G) ;;
    P*)
      candidate_phase_number=${candidate_issue_prefix#P}
      case "$candidate_phase_number" in
        '' | *[!0-9]* | 0 | 0*) return 1 ;;
      esac
      ;;
    *) return 1 ;;
  esac
  case "$candidate_issue_number" in
    '' | *[!0-9]* | ? | ??) return 1 ;;
  esac
}

validate_issue_id() {
  is_valid_issue_id "$1" || fail "issue ID must look like G-001 or P1-001"
  issue_prefix=${1%-*}
  issue_number=${1##*-}
}

validate_attempts() {
  case "$1" in
    '' | *[!0-9]* | 0) fail "max attempts must be a positive integer" ;;
  esac
}

validate_request_key() {
  case "$1" in
    '' | *[!A-Za-z0-9._:-]*) fail "request key must use only letters, digits, '.', '_', ':', or '-'" ;;
  esac
}

normalize_issue_id() {
  normalized_issue_id=${1#ISSUE-}
  validate_issue_id "$normalized_issue_id"
}

new_owner() {
  if command -v uuidgen > /dev/null 2>&1; then
    owner=$(uuidgen | tr '[:upper:]' '[:lower:]')
  elif [ -r /dev/urandom ] && command -v od > /dev/null 2>&1; then
    owner=$(LC_ALL=C od -An -N16 -tx1 /dev/urandom | tr -d ' \n')
  else
    fail "could not generate a unique owner token; install uuidgen or provide /dev/urandom and od"
  fi
  validate_owner "$owner"
  printf '%s\n' "$owner"
}

resolve_siw_root() {
  requested_dir=$1
  [ -d "$requested_dir" ] || fail "SIW directory does not exist: $requested_dir"
  siw_dir=$(CDPATH='' cd "$requested_dir" && pwd -P)
  [ "${siw_dir##*/}" = siw ] || fail "SIW directory must be named 'siw': $requested_dir"
}

resolve_siw_dir() {
  resolve_siw_root "$1"
  [ -f "$siw_dir/OPEN_ISSUES_OVERVIEW.md" ] || fail "SIW overview does not exist: $siw_dir/OPEN_ISSUES_OVERVIEW.md"
}
