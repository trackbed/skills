# shellcheck shell=sh
#
# Hash the files that a publication covers, with whichever SHA-256 command is
# installed. Only reads the hashed files.
#
# Sourced by ../siw-issue-reservation.sh, whose header holds the locking and
# recovery contract. Tests: trackbed/tests/siw-issue-reservation.bats

hash_pair_delimiter=$(printf '\t')

validate_hash() {
  hash_value=$1
  hash_label=$2
  case "$hash_value" in
    '' | *[!0-9a-f]*) fail "$hash_label must be a lowercase SHA-256 hash" ;;
  esac
  [ "${#hash_value}" -eq 64 ] || fail "$hash_label must be a lowercase SHA-256 hash"
}

hash_file() {
  hash_path=$1
  select_hash_backend
  case "$hash_backend" in
    sha256sum)
      hash_output=$("$hash_backend_command" "$hash_path") || fail "could not hash file: $hash_path"
      calculated_hash=${hash_output%% *}
      calculated_hash=${calculated_hash#\\}
      ;;
    shasum)
      hash_output=$("$hash_backend_command" -a 256 "$hash_path") || fail "could not hash file: $hash_path"
      calculated_hash=${hash_output%% *}
      calculated_hash=${calculated_hash#\\}
      ;;
    openssl)
      hash_output=$("$hash_backend_command" dgst -sha256 "$hash_path") || fail "could not hash file: $hash_path"
      calculated_hash=${hash_output##* }
      ;;
  esac
  validate_hash "$calculated_hash" "calculated hash"
}

select_hash_backend() {
  [ -z "${hash_backend:-}" ] || return 0
  if command -v sha256sum > /dev/null 2>&1; then
    hash_backend=sha256sum
  elif command -v shasum > /dev/null 2>&1; then
    hash_backend=shasum
  elif command -v openssl > /dev/null 2>&1; then
    hash_backend=openssl
  else
    fail "could not hash SIW publication state; install sha256sum, shasum, or openssl"
  fi
  hash_backend_command=$(command -v "$hash_backend")
}

hash_files() {
  hashes_output=$1
  shift
  [ "$#" -ge 1 ] || fail "could not hash an empty publication file set"
  for hash_files_path in "$@"; do
    case "$hash_files_path" in
      *"$hash_pair_delimiter"* | *'
'*) fail "could not hash a publication file path containing an unsupported character: $hash_files_path" ;;
    esac
  done
  select_hash_backend
  hash_batch_raw=$(umask 077 && mktemp "${TMPDIR:-/tmp}/siw-hash-output.XXXXXX") \
    || fail "could not prepare batched hash output"
  install_cleanup_traps
  case "$hash_backend" in
    sha256sum) "$hash_backend_command" "$@" > "$hash_batch_raw" || fail "could not hash SIW publication files" ;;
    shasum) "$hash_backend_command" -a 256 "$@" > "$hash_batch_raw" || fail "could not hash SIW publication files" ;;
    openssl) "$hash_backend_command" dgst -sha256 "$@" > "$hash_batch_raw" || fail "could not hash SIW publication files" ;;
  esac
  hash_batch_line_count=$(awk 'END { print NR }' "$hash_batch_raw") || fail "could not normalize batched hashes"
  [ "$hash_batch_line_count" -eq "$#" ] \
    || fail "could not normalize batched hashes: expected $# record(s), got $hash_batch_line_count"
  exec 4< "$hash_batch_raw" || fail "could not read batched hash output"
  : > "$hashes_output" || fail "could not normalize batched hashes"
  for hash_files_path in "$@"; do
    IFS= read -r hash_batch_line <&4 || fail "missing batched hash output for $hash_files_path"
    case "$hash_backend" in
      openssl) hash_files_hash=${hash_batch_line##* } ;;
      *)
        hash_files_hash=${hash_batch_line%% *}
        hash_files_hash=${hash_files_hash#\\}
        ;;
    esac
    validate_hash "$hash_files_hash" "calculated hash"
    printf '%s%s%s\n' "$hash_files_hash" "$hash_pair_delimiter" "$hash_files_path" >> "$hashes_output" \
      || fail "could not normalize batched hashes"
  done
  exec 4<&-
  unlink "$hash_batch_raw" || fail "could not remove temporary batched hash output"
  hash_batch_raw=
}

read_publication_hash_pair() {
  hash_pair_expected_path=$1
  hash_pair_label=$2
  IFS= read -r hash_pair_line <&3 || fail "missing $hash_pair_label hash from batched publication state"
  hash_pair_hash=${hash_pair_line%%"$hash_pair_delimiter"*}
  hash_pair_path=${hash_pair_line#*"$hash_pair_delimiter"}
  validate_hash "$hash_pair_hash" "calculated $hash_pair_label hash"
  [ "$hash_pair_path" = "$hash_pair_expected_path" ] \
    || fail "publication hash batch attributed a hash to the wrong file: expected $hash_pair_expected_path, got $hash_pair_path"
}
