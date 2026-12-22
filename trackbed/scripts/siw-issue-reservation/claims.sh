# shellcheck shell=sh
#
# Take, check, and release the publication and operation locks, each recorded in a
# claim file that names its owner. Also removes this run's temporary files on exit.
#
# Sourced by ../siw-issue-reservation.sh, whose header holds the locking and
# recovery contract. Tests: trackbed/tests/siw-issue-reservation.bats

read_claim() {
  claim_file=$1
  missing_policy=${2:-fail}
  case "$missing_policy" in
    fail | allow-missing) ;;
    *) fail "invalid ownership claim read policy: $missing_policy" ;;
  esac
  if [ ! -e "$claim_file" ] && [ ! -L "$claim_file" ]; then
    [ "$missing_policy" = allow-missing ] && return 1
    fail "ownership claim is not a regular file: $claim_file"
  fi
  [ ! -L "$claim_file" ] || fail "ownership claim must not be a symlink: $claim_file"
  if [ ! -f "$claim_file" ]; then
    if [ "$missing_policy" = allow-missing ] && [ ! -e "$claim_file" ] && [ ! -L "$claim_file" ]; then
      return 1
    fi
    fail "ownership claim is not a regular file: $claim_file"
  fi
  if ! claim_result=$(
    recorded_owner=
    recorded_request_key=
    extra_claim_data=
    has_extra_claim_record=
    exec 3< "$claim_file" || exit 1
    IFS= read -r recorded_owner <&3 || true
    IFS= read -r recorded_request_key <&3 || true
    if IFS= read -r extra_claim_data <&3 || [ -n "$extra_claim_data" ]; then
      has_extra_claim_record=1
    fi
    exec 3<&-
    printf '%s|%s|%s' "$recorded_owner" "$recorded_request_key" "$has_extra_claim_record"
  ) 2> /dev/null; then
    [ "$missing_policy" = allow-missing ] && return 1
    fail "could not read ownership claim: $claim_file"
  fi
  recorded_owner=${claim_result%%|*}
  claim_result=${claim_result#*|}
  recorded_request_key=${claim_result%%|*}
  has_extra_claim_record=${claim_result#*|}
  [ -n "$recorded_owner" ] || fail "ownership claim has an empty token: $claim_file"
  validate_owner "$recorded_owner"
  [ -z "$has_extra_claim_record" ] || fail "ownership claim has unexpected data: $claim_file"
  if [ -n "$recorded_request_key" ]; then
    validate_request_key "$recorded_request_key"
  fi
}

read_owner() {
  read_claim "$1"
}

require_owner() {
  claim_file=$1
  expected_owner=$2
  read_owner "$claim_file"
  [ "$recorded_owner" = "$expected_owner" ] || fail "reservation belongs to a different owner"
}

# Decode an already validated claim payload without reading files or changing caller
# variables. Empty stdout denotes a legacy claim; otherwise stdout is one SHA-256
# hash plus a newline. The second argument is used only in validation diagnostics.
decode_publication_claim() (
  case "$1" in
    state:*)
      decoded_baseline_hash=${1#state:}
      validate_hash "$decoded_baseline_hash" "publication baseline hash"
      printf '%s\n' "$decoded_baseline_hash"
      ;;
    '') ;;
    *) fail "publication ownership claim has an invalid state record: $2" ;;
  esac
)

require_publication_owner() {
  claim_file=$1
  expected_owner=$2
  require_owner "$claim_file" "$expected_owner"
  publication_baseline_hash=$(decode_publication_claim "$recorded_request_key" "$claim_file")
}

unlink_temp() {
  unlink_temp_path=${1:-}
  if [ -n "$unlink_temp_path" ] && { [ -e "$unlink_temp_path" ] || [ -L "$unlink_temp_path" ]; }; then
    unlink "$unlink_temp_path" 2> /dev/null || true
  fi
}

cleanup_claim_temp() {
  unlink_temp "${claim_temp:-}"
  claim_temp=
}

cleanup_state_temp() {
  unlink_temp "${state_temp:-}"
  state_temp=
}

cleanup_remainder_temps() {
  unlink_temp "${overview_remainder_temp:-}"
  unlink_temp "${log_remainder_temp:-}"
  overview_remainder_temp=
  log_remainder_temp=
}

cleanup_baseline_temps() {
  unlink_temp "${baseline_temp:-}"
  unlink_temp "${baseline_state_temp:-}"
  baseline_temp=
  baseline_state_temp=
}

cleanup_hash_temps() {
  unlink_temp "${hash_batch_raw:-}"
  unlink_temp "${hashes_temp:-}"
  hash_batch_raw=
  hashes_temp=
}

cleanup_changed_ids_temp() {
  unlink_temp "${changed_ids_temp:-}"
  changed_ids_temp=
}

cleanup_receipt_temp() {
  unlink_temp "${receipt_temp:-}"
  receipt_temp=
}

# Unlink a claim only if it still records the given owner and token when re-read,
# so a claim another helper has since created at the same path is left in place.
# The read and the unlink are not atomic: callers must keep other helpers from
# replacing the claim in between. A claim that vanishes before it is read is skipped.
unlink_claim_if_matches() {
  match_claim=$1
  match_owner=$2
  match_token=$3
  if [ -f "$match_claim" ] && [ ! -L "$match_claim" ]; then
    current_claim_owner=
    current_claim_token=
    {
      IFS= read -r current_claim_owner || true
      IFS= read -r current_claim_token || true
    } 2> /dev/null < "$match_claim" || return 0
    if [ "$current_claim_owner" = "$match_owner" ] && [ "$current_claim_token" = "$match_token" ]; then
      unlink "$match_claim" 2> /dev/null || true
    fi
  fi
}

cleanup_operation_lock() {
  if [ -z "${operation_lock_held:-}" ]; then
    return
  fi
  unlink_claim_if_matches "$operation_claim" "$operation_owner" "$operation_token"
  operation_lock_held=
}

cleanup_operation_guard() {
  if [ -z "${operation_guard_held:-}" ]; then
    return
  fi
  unlink_claim_if_matches "$operation_guard" "$operation_owner" "$operation_token"
  operation_guard_held=
}

finish_operation_lock() {
  cleanup_operation_lock
  trap - 0 1 2 15
}

cleanup_all() {
  cleanup_claim_temp
  cleanup_state_temp
  cleanup_remainder_temps
  cleanup_baseline_temps
  cleanup_hash_temps
  cleanup_changed_ids_temp
  cleanup_receipt_temp
  cleanup_operation_guard
  cleanup_operation_lock
}

install_cleanup_traps() {
  trap 'cleanup_all' 0
  trap 'cleanup_all; exit 1' 1 2 15
}

finish_claim_temp() {
  cleanup_claim_temp
  if [ -n "${operation_lock_held:-}" ]; then
    install_cleanup_traps
  else
    trap - 0 1 2 15
  fi
}

create_owned_claim() {
  claim_file=$1
  claim_owner=$2
  claim_request_key=${3:-}
  claim_parent=${claim_file%/*}
  claim_temp=
  claim_error=

  if [ -d "$claim_file" ]; then
    claim_error="ownership claim path is a directory"
    return 1
  fi
  claim_temp=$(umask 077 && mktemp "$claim_parent/.siw-owner-claim.XXXXXX") || fail "could not prepare temporary ownership claim in $claim_parent"
  install_cleanup_traps
  if [ -n "$claim_request_key" ]; then
    printf '%s\n%s\n' "$claim_owner" "$claim_request_key" > "$claim_temp" || fail "could not prepare ownership claim: $claim_temp"
  else
    printf '%s\n' "$claim_owner" > "$claim_temp" || fail "could not prepare ownership claim: $claim_temp"
  fi

  link_attempt=1
  while [ "$link_attempt" -le 2 ]; do
    if claim_error=$(ln "$claim_temp" "$claim_file" 2>&1); then
      if [ -f "$claim_file" ] && [ ! -L "$claim_file" ]; then
        finish_claim_temp
        return 0
      fi
      nested_claim="$claim_file/${claim_temp##*/}"
      [ ! -f "$nested_claim" ] || unlink "$nested_claim" || true
      finish_claim_temp
      claim_error="ownership claim path changed type during creation"
      return 1
    fi
    if [ -e "$claim_file" ] || [ -L "$claim_file" ]; then
      finish_claim_temp
      return 1
    fi
    link_attempt=$((link_attempt + 1))
  done
  finish_claim_temp
  fail "could not create ownership claim after retry $claim_file: $claim_error"
}

acquire_operation_lock() {
  siw_dir=$1
  operation_owner=$2
  operation_claim="$siw_dir/.issue-reservation-operation.lock"
  operation_guard="$siw_dir/.issue-reservation-operation.guard"
  operation_nonce=$(new_owner)
  operation_token="operation:$$:$operation_nonce"
  operation_attempt=1
  operation_max_attempts=${SIW_OPERATION_MAX_ATTEMPTS:-300}

  validate_attempts "$operation_max_attempts"
  while [ "$operation_attempt" -le "$operation_max_attempts" ]; do
    if create_owned_claim "$operation_claim" "$operation_owner" "$operation_token"; then
      operation_lock_held=1
      install_cleanup_traps
      return
    fi
    if [ -f "$operation_claim" ] && [ ! -L "$operation_claim" ]; then
      if ! read_claim "$operation_claim" allow-missing; then
        operation_attempt=$((operation_attempt + 1))
        continue
      fi
      case "$recorded_request_key" in
        operation:[0-9]*:*)
          operation_pid=${recorded_request_key#operation:}
          operation_pid=${operation_pid%%:*}
          ;;
        *) fail "reservation operation claim is malformed: $operation_claim" ;;
      esac
      case "$operation_pid" in
        '' | *[!0-9]*) fail "reservation operation claim is malformed: $operation_claim" ;;
      esac
      if [ "$operation_pid" = "$$" ] || ! kill -0 "$operation_pid" 2> /dev/null; then
        if recover_stale_operation_lock "$recorded_owner" "$recorded_request_key"; then
          operation_attempt=$((operation_attempt + 1))
          continue
        fi
      fi
    elif [ -e "$operation_claim" ] || [ -L "$operation_claim" ]; then
      fail "reservation operation claim is not a regular ownership claim: $operation_claim"
    fi
    operation_attempt=$((operation_attempt + 1))
    [ "$operation_attempt" -le "$operation_max_attempts" ] && sleep "${SIW_OPERATION_RETRY_DELAY:-0.01}"
  done
  if [ -e "$operation_guard" ] || [ -L "$operation_guard" ]; then
    fail "stale operation lock recovery is blocked by $operation_guard; if no reservation helper is running, remove it and retry"
  fi
  fail "another reservation helper operation is still running; wait for it to finish before retrying"
}

# Delete a stale operation lock under an exclusive guard. Between reading the lock
# and deleting it, another helper may have recovered it and created its own live
# lock, so delete only while the lock still records the dead holder's owner and
# operation:PID:nonce token. Returns nonzero when the guard cannot be taken, for
# example while another helper holds it. A helper that dies here before its cleanup
# traps cover the guard, or by SIGKILL or a crash, leaves it for manual removal.
recover_stale_operation_lock() {
  stale_owner=$1
  stale_token=$2
  if ! create_owned_claim "$operation_guard" "$operation_owner" "$operation_token"; then
    return 1
  fi
  operation_guard_held=1
  install_cleanup_traps
  unlink_claim_if_matches "$operation_claim" "$stale_owner" "$stale_token"
  cleanup_operation_guard
  trap - 0 1 2 15
}

remove_owned_claim() {
  claim_file=$1
  owner=$2
  require_owner "$claim_file" "$owner"
  unlink "$claim_file" || fail "could not remove ownership claim: $claim_file"
}

acquire_publication() {
  siw_dir=$1
  owner=$2
  max_attempts=$3
  lock_claim="$siw_dir/.issue-publication.lock"
  attempt=1
  last_claim_error=

  [ ! -L "$lock_claim" ] || fail "publication lock must not be a symlink: $lock_claim"
  while [ "$attempt" -le "$max_attempts" ]; do
    publication_lock_present=
    if [ -f "$lock_claim" ] && [ ! -L "$lock_claim" ]; then
      read_claim "$lock_claim"
      publication_baseline_hash=$(decode_publication_claim "$recorded_request_key" "$lock_claim")
      if [ "$recorded_owner" = "$owner" ]; then
        clear_foreign_publication_receipt "$siw_dir" "$owner"
        if [ -n "$publication_baseline_hash" ]; then
          calculate_publication_state "$siw_dir"
          ensure_publication_baseline "$siw_dir" "$owner" "$publication_baseline_hash" "$publication_state_hash" "$state_temp"
        else
          clear_stale_publication_baseline "$siw_dir"
        fi
        validate_reservation_state "$siw_dir"
        return 0
      fi
      publication_lock_present=1
      last_claim_error="publication lock already exists"
    fi
    if [ -z "$publication_lock_present" ]; then
      calculate_publication_state "$siw_dir"
      if create_owned_claim "$lock_claim" "$owner" "state:$publication_state_hash"; then
        clear_stale_publication_receipt "$siw_dir"
        clear_stale_publication_baseline "$siw_dir"
        publication_baseline_hash=$publication_state_hash
        write_publication_baseline "$siw_dir" "$owner" "$publication_baseline_hash" "$state_temp"
        validate_reservation_state "$siw_dir"
        return 0
      fi
      last_claim_error=$claim_error
      if [ -f "$lock_claim" ] && [ ! -L "$lock_claim" ]; then
        read_claim "$lock_claim"
        publication_baseline_hash=$(decode_publication_claim "$recorded_request_key" "$lock_claim")
        if [ "$recorded_owner" = "$owner" ]; then
          clear_foreign_publication_receipt "$siw_dir" "$owner"
          if [ -n "$publication_baseline_hash" ]; then
            calculate_publication_state "$siw_dir"
            ensure_publication_baseline "$siw_dir" "$owner" "$publication_baseline_hash" "$publication_state_hash" "$state_temp"
          else
            clear_stale_publication_baseline "$siw_dir"
          fi
          validate_reservation_state "$siw_dir"
          return 0
        fi
      fi
    fi
    attempt=$((attempt + 1))
    if [ "$attempt" -le "$max_attempts" ]; then
      finish_operation_lock
      sleep "${SIW_RESERVATION_RETRY_DELAY:-1}"
      sleep "${SIW_OPERATION_RETRY_DELAY:-0.01}"
      acquire_operation_lock "$siw_dir" "$owner"
    fi
  done

  if [ -f "$lock_claim" ] && [ ! -L "$lock_claim" ]; then
    read_claim "$lock_claim"
    publication_baseline_hash=$(decode_publication_claim "$recorded_request_key" "$lock_claim")
    fail "publication is owned by another writer; preserve the lock for owner-guided recovery"
  fi
  if [ -e "$lock_claim" ] || [ -L "$lock_claim" ]; then
    fail "publication lock is not a regular ownership claim; preserve it for owner-guided recovery"
  fi
  fail "could not create publication lock $lock_claim: $last_claim_error"
}

# Remove this helper's files before cleanup deletes the views they protect. A held lock
# needs the lock ID that a refused call printed: it ties the user's confirmation to that
# publication without exposing the owner token, which would let the caller take it over.
# The lock goes last, so an interrupted retirement can still be confirmed and retried.
retire_publication() {
  siw_dir=$1
  confirmed_lock_id=$2
  lock_claim="$siw_dir/.issue-publication.lock"
  reservation_root="$siw_dir/.issue-id-reservations"

  validate_reservation_state "$siw_dir"
  reserved_ids=
  for reservation_claim in "$reservation_root"/ISSUE-*; do
    [ -f "$reservation_claim" ] || continue
    reserved_ids="$reserved_ids ${reservation_claim##*/ISSUE-}"
  done
  if [ -e "$lock_claim" ] || [ -L "$lock_claim" ]; then
    read_claim "$lock_claim"
    hash_file "$lock_claim"
    [ "$calculated_hash" = "$confirmed_lock_id" ] \
      || fail "publication is held by another writer (reserved issue IDs:${reserved_ids:- none}); if the user confirms abandoning it, retry with lock ID $calculated_hash"
  fi

  for reserved_id in $reserved_ids; do
    unlink "$reservation_root/ISSUE-$reserved_id" || fail "could not remove reservation: $reserved_id"
  done
  # Anything else in the directory is not this helper's, so leave it and its parent.
  [ ! -d "$reservation_root" ] || rmdir "$reservation_root" 2> /dev/null || true
  clear_stale_publication_receipt "$siw_dir"
  clear_stale_publication_baseline "$siw_dir"
  if [ -f "$lock_claim" ]; then
    unlink "$lock_claim" || fail "could not remove ownership claim: $lock_claim"
  fi
}
