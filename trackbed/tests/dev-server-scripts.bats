#!/usr/bin/env bats

load 'test_helper/common'

bats_require_minimum_version 1.5.0

setup() {
  SCRIPT_DIR="$BATS_TEST_DIRNAME/../scripts/dev-server"
  WORK_DIR="$BATS_TEST_TMPDIR/project"
  MOCK_BIN="$BATS_TEST_TMPDIR/bin"
  mkdir -p "$WORK_DIR"
  source "$SCRIPT_DIR/framework-registry.sh"
}

framework_signature_matrix() {
  cat << 'MATRIX'
astro|astro.config.cjs|4321
next|next.config.js|3000
next|next.config.ts|3000
next|next.config.mjs|3000
next|next.config.cjs|3000
vite|vite.config.js|5173
vite|vite.config.ts|5173
vite|vite.config.mjs|5173
vite|vite.config.cjs|5173
nuxt|nuxt.config.js|3000
nuxt|nuxt.config.ts|3000
nuxt|nuxt.config.mjs|3000
nuxt|nuxt.config.cjs|3000
astro|astro.config.js|4321
astro|astro.config.ts|4321
astro|astro.config.mjs|4321
remix|remix.config.js|3000
remix|remix.config.ts|3000
sveltekit|svelte.config.js|5173
sveltekit|svelte.config.mjs|5173
sveltekit|svelte.config.ts|5173
MATRIX
}

@test "framework registry exposes expected signatures and defaults" {
  local framework signature default_port actual_framework actual_default
  local expected_signatures actual_signatures

  expected_signatures=$(framework_signature_matrix | cut -d'|' -f1,2 | sort)
  actual_signatures=$(printf '%s\n' "$DEV_SERVER_FRAMEWORK_SIGNATURES" | sort)
  [ "$actual_signatures" = "$expected_signatures" ]

  while IFS='|' read -r framework signature default_port; do
    actual_framework=$(framework_type_for_signature "$signature")
    [ "$actual_framework" = "$framework" ]

    actual_default=$(framework_default_port "$framework")
    [ "$actual_default" = "$default_port" ]
  done < <(framework_signature_matrix)
}

@test "framework registry enforces probe policy for known and unknown types" {
  local framework probe expected_status

  while IFS='|' read -r framework probe expected_status; do
    run framework_probe_is_allowed "$framework" "$probe"
    [ "$status" -eq "$expected_status" ]
  done << 'MATRIX'
rails|puma|0
rails|framework-config|1
procfile|package-json|1
vite|package-json|0
unknown|framework-config|0
MATRIX
}

@test "detect-project-type ignores unregistered config extensions" {
  mkdir -p "$WORK_DIR/apps/example"
  touch "$WORK_DIR/astro.config.jsx"
  touch "$WORK_DIR/apps/example/vite.config.jsx"

  run "$SCRIPT_DIR/detect-project-type.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "unknown" ]
}

@test "detect-project-type detects root Vite config" {
  touch "$WORK_DIR/vite.config.ts"

  run "$SCRIPT_DIR/detect-project-type.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "vite" ]
}

@test "detect-project-type detects one shallow monorepo app" {
  mkdir -p "$WORK_DIR/apps/web"
  touch "$WORK_DIR/apps/web/next.config.js"

  run "$SCRIPT_DIR/detect-project-type.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "next@apps/web" ]
}

@test "detect-project-type handles empty root matches under system bash" {
  mkdir -p "$WORK_DIR/apps/web"
  touch "$WORK_DIR/apps/web/next.config.js"

  run /bin/bash "$SCRIPT_DIR/detect-project-type.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "next@apps/web" ]
}

@test "detect-project-type emits unknown when no project signatures exist" {
  run "$SCRIPT_DIR/detect-project-type.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "unknown" ]
}

@test "resolve-port reads framework config before env default" {
  printf 'export default { server: { port: 5174 } }\n' > "$WORK_DIR/vite.config.ts"
  printf 'PORT=3001\n' > "$WORK_DIR/.env"

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type vite

  [ "$status" -eq 0 ]
  [ "$output" = "5174" ]
}

@test "resolve-port ignores Classic Remix internal compiler port" {
  cat > "$WORK_DIR/remix.config.js" << 'JS'
module.exports = {
  dev: {
    port: 8002
  }
};
JS
  cat > "$WORK_DIR/package.json" << 'JSON'
{
  "scripts": {
    "dev": "remix dev -c \"remix-serve --port 3000 ./build/index.js\""
  }
}
JSON

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type remix

  [ "$status" -eq 0 ]
  [ "$output" = "3000" ]
}

@test "resolve-port ignores SvelteKit HMR websocket port" {
  cat > "$WORK_DIR/svelte.config.js" << 'JS'
export default {
  kit: {
    vite: {
      server: {
        hmr: {
          port: 24678
        }
      }
    }
  }
};
JS
  cat > "$WORK_DIR/package.json" << 'JSON'
{
  "scripts": {
    "dev": "vite --port 5173"
  }
}
JSON

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type sveltekit

  [ "$status" -eq 0 ]
  [ "$output" = "5173" ]
}

@test "resolve-port reads root Procfile web port" {
  printf 'web: vite --host 0.0.0.0 --port 4173\n' > "$WORK_DIR/Procfile"

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type procfile

  [ "$status" -eq 0 ]
  [ "$output" = "4173" ]
}

@test "resolve-port reads unquoted docker-compose port mapping" {
  cat > "$WORK_DIR/docker-compose.yml" << 'YAML'
services:
  web:
    ports:
      - 4173:3000
YAML

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type procfile

  [ "$status" -eq 0 ]
  [ "$output" = "4173" ]
}

@test "resolve-port prefers browser-facing docker-compose service" {
  cat > "$WORK_DIR/docker-compose.yml" << 'YAML'
services:
  db:
    ports:
      - 5432:5432
  web:
    ports:
      - 4173:3000
YAML

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type procfile

  [ "$status" -eq 0 ]
  [ "$output" = "4173" ]
}

@test "resolve-port reads docker-compose host IP port mapping" {
  cat > "$WORK_DIR/docker-compose.yml" << 'YAML'
services:
  web:
    ports:
      - "127.0.0.1:4173:3000"
YAML

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type procfile

  [ "$status" -eq 0 ]
  [ "$output" = "4173" ]
}

@test "resolve-port checks docker-compose for JS projects before defaults" {
  printf 'export default {}\n' > "$WORK_DIR/vite.config.ts"
  cat > "$WORK_DIR/docker-compose.yml" << 'YAML'
services:
  web:
    ports:
      - 4173:3000
YAML

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type vite

  [ "$status" -eq 0 ]
  [ "$output" = "4173" ]
}

@test "resolve-port strips env quotes and comments" {
  printf 'PORT="4201" # local dev\n' > "$WORK_DIR/.env.local"

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type next

  [ "$status" -eq 0 ]
  [ "$output" = "4201" ]
}

@test "resolve-port reads Puma ENV.fetch fallback port" {
  mkdir -p "$WORK_DIR/config"
  printf 'port ENV.fetch("PORT", 4000)\n' > "$WORK_DIR/config/puma.rb"

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type rails

  [ "$status" -eq 0 ]
  [ "$output" = "4000" ]
}

@test "resolve-port uses registry defaults when no project metadata exists" {
  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type vite
  [ "$status" -eq 0 ]
  [ "$output" = "5173" ]

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type astro
  [ "$status" -eq 0 ]
  [ "$output" = "4321" ]

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "3000" ]
}

@test "read-launch-json selects named configuration" {
  mkdir -p "$WORK_DIR/.claude"
  cat > "$WORK_DIR/.claude/launch.json" << 'JSON'
{
  "configurations": [
    { "name": "web", "port": 3000 },
    { "name": "admin", "port": 4200 }
  ]
}
JSON

  run "$SCRIPT_DIR/read-launch-json.sh" --root "$WORK_DIR" admin

  [ "$status" -eq 0 ]
  [[ "$output" == *'"name":"admin"'* ]] || false
  [[ "$output" == *'"port":4200'* ]] || false
}

@test "read-launch-json does not auto-select sole config when requested name is missing" {
  mkdir -p "$WORK_DIR/.claude"
  cat > "$WORK_DIR/.claude/launch.json" << 'JSON'
{
  "configurations": [
    { "name": "web", "port": 3000 }
  ]
}
JSON

  run "$SCRIPT_DIR/read-launch-json.sh" --root "$WORK_DIR" admin

  [ "$status" -eq 0 ]
  [ "$output" = "__CONFIG_NOT_FOUND__" ]
}

@test "read-launch-json emits sentinel when launch file is missing" {
  run "$SCRIPT_DIR/read-launch-json.sh" --root "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "__NO_LAUNCH_JSON__" ]
}

@test "value-bearing flags fail when missing values" {
  run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --url
  [ "$status" -eq 1 ]
  [ "$output" = "ERROR: --url requires a value" ]

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type
  [ "$status" -eq 1 ]
  [ "$output" = "ERROR: --type requires a value" ]

  run "$SCRIPT_DIR/read-launch-json.sh" --root
  [ "$status" -eq 1 ]
  [ "$output" = "ERROR: --root requires a value" ]
}

@test "detect-url does not fall through when explicit port is unreachable" {
  mkdir -p "$MOCK_BIN"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  http://localhost:5173) printf '200' ;;
  *) printf '000' ;;
esac
SH
  chmod +x "$MOCK_BIN/curl"

  PATH="$MOCK_BIN:$PATH" run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --port 1234

  [ "$status" -eq 0 ]
  [ "$output" = "__NO_RUNNING_SERVER__" ]
}

@test "detect-url emits no-server sentinel when no fallback port is reachable" {
  mkdir -p "$MOCK_BIN"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
printf '000'
SH
  chmod +x "$MOCK_BIN/curl"

  PATH="$MOCK_BIN:$PATH" run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "__NO_RUNNING_SERVER__" ]
}

@test "explicit port flags accept the range boundaries" {
  local port
  mkdir -p "$MOCK_BIN"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
printf '200'
SH
  chmod +x "$MOCK_BIN/curl"

  for port in 1 65535; do
    PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --port "$port"
    [ "$status" -eq 0 ]
    [ "$output" = "http://localhost:$port" ]
    [ -z "$stderr" ]

    run --separate-stderr "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --port "$port"
    [ "$status" -eq 0 ]
    [ "$output" = "$port" ]
    [ -z "$stderr" ]
  done
}

@test "explicit port flags reject invalid values with the same error" {
  local command port

  for port in 0 65536 not-a-port; do
    for command in detect-url.sh resolve-port.sh; do
      run --separate-stderr "$SCRIPT_DIR/$command" "$WORK_DIR" --port "$port"
      [ "$status" -eq 1 ]
      [ -z "$output" ]
      [ "$stderr" = "ERROR: explicit port must be between 1 and 65535: $port" ]
    done
  done
}

@test "resolve-port skips invalid discovered ports and uses the next valid probe" {
  printf 'export default { server: { port: 65536 } }\n' > "$WORK_DIR/vite.config.js"
  printf 'web: vite --port 0\n' > "$WORK_DIR/Procfile.dev"
  printf 'PORT=not-a-port\n' > "$WORK_DIR/.env.local"
  printf 'PORT=4567\n' > "$WORK_DIR/.env"

  run --separate-stderr "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type vite

  [ "$status" -eq 0 ]
  [ "$output" = "4567" ]
  [ -z "$stderr" ]
}

@test "detect-url skips invalid discovered ports and uses the next valid probe" {
  mkdir -p "$WORK_DIR/.claude" "$MOCK_BIN"
  printf '{ "configurations": [{ "name": "web", "port": 65536 }] }\n' > "$WORK_DIR/.claude/launch.json"
  printf 'export default { server: { port: 0 } }\n' > "$WORK_DIR/vite.config.js"
  printf 'PORT=4567\n' > "$WORK_DIR/.env"
  export CURL_LOG="$BATS_TEST_TMPDIR/curl.log"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
printf '%s\n' "${@: -1}" >> "$CURL_LOG"
printf '200'
SH
  chmod +x "$MOCK_BIN/curl"

  PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:4567" ]
  [ -z "$stderr" ]
  [ "$(cat "$CURL_LOG")" = "http://localhost:4567" ]
}

@test "detect-url uses selected launch configuration port" {
  mkdir -p "$WORK_DIR/.claude" "$MOCK_BIN"
  cat > "$WORK_DIR/.claude/launch.json" << 'JSON'
{
  "configurations": [
    { "name": "web", "port": 3000 },
    { "name": "admin", "port": 4200 }
  ]
}
JSON
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  http://localhost:4200) printf '200' ;;
  *) printf '000' ;;
esac
SH
  chmod +x "$MOCK_BIN/curl"

  PATH="$MOCK_BIN:$PATH" run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --launch-config admin

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:4200" ]
}

@test "detect-url prefers the Conductor workspace range to common ports" {
  mkdir -p "$MOCK_BIN"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  http://localhost:55063 | http://localhost:3000) printf '200' ;;
  *) printf '000' ;;
esac
SH
  chmod +x "$MOCK_BIN/curl"

  CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:55063" ]
}

@test "detect-url falls through when the Conductor workspace range is unreachable" {
  mkdir -p "$MOCK_BIN"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  http://localhost:5173) printf '200' ;;
  *) printf '000' ;;
esac
SH
  chmod +x "$MOCK_BIN/curl"

  CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:5173" ]
}

@test "detect-url ignores an invalid Conductor workspace port" {
  mkdir -p "$MOCK_BIN"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  http://localhost:4200) printf '200' ;;
  *) printf '000' ;;
esac
SH
  chmod +x "$MOCK_BIN/curl"

  CONDUCTOR_PORT=abc PATH="$MOCK_BIN:$PATH" run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:4200" ]
}

@test "detect-url keeps common-port behavior when Conductor is unset" {
  mkdir -p "$MOCK_BIN"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  http://localhost:3001) printf '200' ;;
  *) printf '000' ;;
esac
SH
  chmod +x "$MOCK_BIN/curl"

  run env -u CONDUCTOR_PORT PATH="$MOCK_BIN:$PATH" "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:3001" ]
}

@test "detect-url resolves detailed monorepo candidates before common-port fallback" {
  mkdir -p "$WORK_DIR/apps/web" "$WORK_DIR/apps/admin" "$MOCK_BIN"
  printf 'export default { server: { port: 4001 } }\n' > "$WORK_DIR/apps/web/vite.config.ts"
  printf 'export default { server: { port: 4002 } }\n' > "$WORK_DIR/apps/admin/vite.config.ts"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  http://localhost:4001) printf '200' ;;
  *) printf '000' ;;
esac
SH
  chmod +x "$MOCK_BIN/curl"

  PATH="$MOCK_BIN:$PATH" run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:4001" ]
}

@test "detect-url does not fall through from ambiguous launch configs to common ports" {
  mkdir -p "$WORK_DIR/.claude" "$MOCK_BIN"
  cat > "$WORK_DIR/.claude/launch.json" << 'JSON'
{
  "configurations": [
    { "name": "web", "port": 3000 },
    { "name": "admin", "port": 4200 }
  ]
}
JSON
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  http://localhost:9000) printf '200' ;;
  *) printf '000' ;;
esac
SH
  chmod +x "$MOCK_BIN/curl"

  PATH="$MOCK_BIN:$PATH" run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "__NO_RUNNING_SERVER__" ]
}

@test "detect-url does not fall through when requested launch configuration is missing" {
  mkdir -p "$WORK_DIR/.claude" "$MOCK_BIN"
  cat > "$WORK_DIR/.claude/launch.json" << 'JSON'
{
  "configurations": [
    { "name": "web", "port": 3000 }
  ]
}
JSON
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
  http://localhost:5173) printf '200' ;;
  *) printf '000' ;;
esac
SH
  chmod +x "$MOCK_BIN/curl"

  PATH="$MOCK_BIN:$PATH" run "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --launch-config admin

  [ "$status" -eq 0 ]
  [[ "$output" == *"launch configuration not found: admin"* ]] || false
  [[ "$output" == *"__NO_RUNNING_SERVER__"* ]] || false
}

@test "resolve-port ignores non-dev package scripts" {
  cat > "$WORK_DIR/package.json" << 'JSON'
{
  "scripts": {
    "test": "playwright test --port 3999",
    "dev": "vite --port 5174"
  }
}
JSON

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type vite

  [ "$status" -eq 0 ]
  [ "$output" = "5174" ]
}

# Mocks for the ownership check: curl answers ANSWERING_PORTS, lsof maps each
# LSOF_LISTENERS entry ("<port>=<cwd>") to a listener, and ss finds nothing.
write_owner_mocks() {
  mkdir -p "$MOCK_BIN"
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
url="${@: -1}"
for port in ${ANSWERING_PORTS:-}; do
  if [ "$url" = "http://localhost:$port" ]; then
    printf '200'
    exit 0
  fi
done
printf '000'
SH
  cat > "$MOCK_BIN/lsof" << 'SH'
#!/usr/bin/env bash
args=" $* "
for entry in ${LSOF_LISTENERS:-}; do
  port="${entry%%=*}"
  dir="${entry#*=}"
  case "$args" in
    *" -iTCP:$port "*)
      echo "4$port"
      exit 0
      ;;
    *" -p 4$port "*)
      printf 'p4%s\nfcwd\nn%s\n' "$port" "$dir"
      exit 0
      ;;
  esac
done
exit 1
SH
  printf '#!/usr/bin/env bash\nexit 0\n' > "$MOCK_BIN/ss"
  chmod +x "$MOCK_BIN/curl" "$MOCK_BIN/lsof" "$MOCK_BIN/ss"
}

@test "detect-url stops when the selected launch configuration's port does not answer" {
  mkdir -p "$WORK_DIR/.claude"
  cat > "$WORK_DIR/.claude/launch.json" << 'JSON'
{
  "configurations": [
    { "name": "web", "port": 3000 },
    { "name": "admin", "port": 4200 }
  ]
}
JSON
  write_owner_mocks

  ANSWERING_PORTS="3000 5173" PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --launch-config admin

  [ "$status" -eq 0 ]
  [ "$output" = "__NO_RUNNING_SERVER__" ]
  [[ "$stderr" == *"launch configuration port 4200 did not answer"* ]] || false
}

@test "detect-url stops when the only launch configuration's port does not answer" {
  mkdir -p "$WORK_DIR/.claude"
  cat > "$WORK_DIR/.claude/launch.json" << 'JSON'
{
  "configurations": [
    { "name": "web", "port": 4200 }
  ]
}
JSON
  write_owner_mocks

  ANSWERING_PORTS="3000" PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "__NO_RUNNING_SERVER__" ]
}

@test "detect-url --check-owner reports a server that another checkout serves" {
  local other_dir="$BATS_TEST_TMPDIR/other-checkout"
  mkdir -p "$other_dir/app"
  init_empty_test_git_repo "$WORK_DIR"
  init_empty_test_git_repo "$other_dir"
  write_owner_mocks

  ANSWERING_PORTS="5173" LSOF_LISTENERS="5173=$other_dir/app" PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner

  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "__FOREIGN_SERVER__" ]
  [ "${lines[1]}" = "http://localhost:5173$(printf '\t')$(cd "$other_dir" && pwd -P)" ]
}

@test "detect-url --check-owner accepts a server this checkout serves" {
  mkdir -p "$WORK_DIR/web"
  init_empty_test_git_repo "$WORK_DIR"
  write_owner_mocks

  ANSWERING_PORTS="5173" LSOF_LISTENERS="5173=$WORK_DIR/web" PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:5173" ]
}

@test "detect-url --check-owner flags a server whose checkout cannot be determined" {
  init_empty_test_git_repo "$WORK_DIR"
  write_owner_mocks

  ANSWERING_PORTS="5173" PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner

  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "__UNCONFIRMED_OWNER__" ]
  [ "${lines[1]}" = "http://localhost:5173" ]
}

@test "detect-url --check-owner drops another checkout's server from the common-port scan" {
  local other_dir="$BATS_TEST_TMPDIR/sibling-workspace"
  mkdir -p "$other_dir"
  init_empty_test_git_repo "$WORK_DIR"
  init_empty_test_git_repo "$other_dir"
  write_owner_mocks

  ANSWERING_PORTS="3000 5173" LSOF_LISTENERS="3000=$other_dir 5173=$WORK_DIR" PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:5173" ]
  [[ "$stderr" == *"skipped http://localhost:3000, served from another checkout"* ]] || false
}

@test "detect-url --check-owner leaves an explicit port unchecked" {
  local other_dir="$BATS_TEST_TMPDIR/other-checkout"
  mkdir -p "$other_dir"
  init_empty_test_git_repo "$WORK_DIR"
  init_empty_test_git_repo "$other_dir"
  write_owner_mocks

  ANSWERING_PORTS="5173" LSOF_LISTENERS="5173=$other_dir" PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --port 5173 --check-owner

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:5173" ]
}

@test "resolve-port --no-default prints only a port that project metadata names" {
  printf 'export default {}\n' > "$WORK_DIR/vite.config.ts"

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type vite --no-default
  [ "$status" -eq 0 ]
  [ "$output" = "" ]

  printf 'PORT=4100\n' > "$WORK_DIR/.env"
  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type vite --no-default
  [ "$status" -eq 0 ]
  [ "$output" = "4100" ]
}

@test "detect-url prefers this workspace's Conductor range to a sibling on the framework default port" {
  local sibling_dir="$BATS_TEST_TMPDIR/sibling-workspace"
  mkdir -p "$sibling_dir"
  init_empty_test_git_repo "$WORK_DIR"
  init_empty_test_git_repo "$sibling_dir"
  printf 'export default {}\n' > "$WORK_DIR/vite.config.ts"
  write_owner_mocks

  ANSWERING_PORTS="5173 55061" LSOF_LISTENERS="5173=$sibling_dir 55061=$WORK_DIR" CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:55061" ]

  ANSWERING_PORTS="5173" LSOF_LISTENERS="5173=$sibling_dir" CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner

  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "__FOREIGN_SERVER__" ]
  [ "${lines[1]}" = "http://localhost:5173"$'\t'"$(cd "$sibling_dir" && pwd -P)" ]
}

@test "resolve-port --no-default skips a named port that equals the framework default" {
  mkdir -p "$WORK_DIR/config"
  printf 'port ENV.fetch("PORT", 3000)\n' > "$WORK_DIR/config/puma.rb"

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type rails --no-default
  [ "$status" -eq 0 ]
  [ "$output" = "" ]

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type rails
  [ "$status" -eq 0 ]
  [ "$output" = "3000" ]
}

@test "detect-url tries the Conductor range before a config port that equals the framework default" {
  local sibling_dir="$BATS_TEST_TMPDIR/sibling-workspace"
  mkdir -p "$sibling_dir"
  init_empty_test_git_repo "$WORK_DIR"
  init_empty_test_git_repo "$sibling_dir"
  printf 'export default { server: { port: 5173 } }\n' > "$WORK_DIR/vite.config.ts"
  write_owner_mocks

  ANSWERING_PORTS="5173 55061" LSOF_LISTENERS="5173=$sibling_dir 55061=$WORK_DIR" CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:55061" ]
}

@test "detect-url falls back to the framework default port outside the Conductor range" {
  printf 'export default {}\n' > "$WORK_DIR/vite.config.ts"
  write_owner_mocks

  ANSWERING_PORTS="3000 5173" CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:5173" ]

  ANSWERING_PORTS="3000 5173" PATH="$MOCK_BIN:$PATH" run --separate-stderr env -u CONDUCTOR_PORT "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:5173" ]
}

@test "detect-url keeps a metadata port ahead of the Conductor range" {
  printf 'export default { server: { port: 4001 } }\n' > "$WORK_DIR/vite.config.ts"
  write_owner_mocks

  ANSWERING_PORTS="4001 55060" CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"

  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:4001" ]
}

@test "detect-url tries the Conductor range before monorepo framework defaults" {
  mkdir -p "$WORK_DIR/apps/web" "$WORK_DIR/apps/admin"
  printf 'export default {}\n' > "$WORK_DIR/apps/web/vite.config.ts"
  printf 'module.exports = {}\n' > "$WORK_DIR/apps/admin/next.config.js"
  write_owner_mocks

  ANSWERING_PORTS="3000 5173 55062" CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:55062" ]

  ANSWERING_PORTS="3000 5173" PATH="$MOCK_BIN:$PATH" run --separate-stderr env -u CONDUCTOR_PORT "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "__MULTIPLE_URLS__" ]
}

@test "detect-url lists every monorepo app when only one names its port" {
  local sibling_dir="$BATS_TEST_TMPDIR/sibling-workspace"
  mkdir -p "$WORK_DIR/apps/web" "$WORK_DIR/apps/admin" "$sibling_dir"
  init_empty_test_git_repo "$WORK_DIR"
  init_empty_test_git_repo "$sibling_dir"
  printf 'export default { server: { port: 4001 } }\n' > "$WORK_DIR/apps/web/vite.config.ts"
  printf 'module.exports = {}\n' > "$WORK_DIR/apps/admin/next.config.js"
  write_owner_mocks

  ANSWERING_PORTS="3000 4001" PATH="$MOCK_BIN:$PATH" run --separate-stderr env -u CONDUCTOR_PORT "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "__MULTIPLE_URLS__" ]
  [ "${#lines[@]}" -eq 3 ]
  [[ "$output" == *"http://localhost:3000"* ]] || false
  [[ "$output" == *"http://localhost:4001"* ]] || false

  ANSWERING_PORTS="3000 4001" LSOF_LISTENERS="3000=$WORK_DIR/apps/admin 4001=$sibling_dir" PATH="$MOCK_BIN:$PATH" run --separate-stderr env -u CONDUCTOR_PORT "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner
  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:3000" ]
}

@test "detect-url stops a monorepo at its apps' ports instead of scanning common ports" {
  mkdir -p "$WORK_DIR/apps/web" "$WORK_DIR/apps/admin"
  printf 'export default {}\n' > "$WORK_DIR/apps/web/vite.config.ts"
  printf 'module.exports = {}\n' > "$WORK_DIR/apps/admin/next.config.js"
  write_owner_mocks

  ANSWERING_PORTS="8080" PATH="$MOCK_BIN:$PATH" run --separate-stderr env -u CONDUCTOR_PORT "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "__NO_RUNNING_SERVER__" ]
}

@test "detect-url tries a named port when no single framework is detected" {
  printf '{ "scripts": { "dev": "node server.js --port 43127" } }\n' > "$WORK_DIR/package.json"
  write_owner_mocks

  ANSWERING_PORTS="43127" PATH="$MOCK_BIN:$PATH" run --separate-stderr env -u CONDUCTOR_PORT "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:43127" ]

  # A named 3000 is the fallback default, so it still yields to the Conductor range.
  printf '{ "scripts": { "dev": "node server.js --port 3000" } }\n' > "$WORK_DIR/package.json"
  ANSWERING_PORTS="3000 55061" CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:55061" ]
}

@test "detect-url skips macOS AirPlay Receiver but keeps an app on port 5000" {
  mkdir -p "$MOCK_BIN"
  # Like curl, print the response headers only when -D asks for them.
  cat > "$MOCK_BIN/curl" << 'SH'
#!/usr/bin/env bash
if [ "${@: -1}" != "http://localhost:5000" ]; then
  printf '000'
  exit 7
fi
case " $* " in
  *" -D - "*) printf 'HTTP/1.1 403 Forbidden\r\nServer: %s\r\n\r\n' "$SERVER_HEADER" ;;
esac
printf '403'
SH
  chmod +x "$MOCK_BIN/curl"

  SERVER_HEADER="AirTunes/1015.8.1" PATH="$MOCK_BIN:$PATH" run --separate-stderr env -u CONDUCTOR_PORT "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "__NO_RUNNING_SERVER__" ]

  SERVER_HEADER="Werkzeug/3.1.3" PATH="$MOCK_BIN:$PATH" run --separate-stderr env -u CONDUCTOR_PORT "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:5000" ]
}

@test "detect-project-type ignores a Vite config beside a SvelteKit or Astro config" {
  touch "$WORK_DIR/vite.config.ts" "$WORK_DIR/svelte.config.js"
  run "$SCRIPT_DIR/detect-project-type.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "sveltekit" ]

  rm "$WORK_DIR/svelte.config.js"
  touch "$WORK_DIR/astro.config.mjs"
  run "$SCRIPT_DIR/detect-project-type.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "astro" ]
}

@test "resolve-port accepts a database-only docker-compose port only for Rails and Procfile apps" {
  local type expected
  cat > "$WORK_DIR/docker-compose.yml" << 'YAML'
services:
  db:
    ports:
      - "5432:5432"
YAML

  while IFS='|' read -r type expected; do
    run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type "$type"
    [ "$status" -eq 0 ]
    [ "$output" = "$expected" ]
  done << 'MATRIX'
next|3000
sveltekit|5173
unknown|3000
procfile|5432
MATRIX
}

@test "resolve-port finds a browser-facing docker-compose service despite indentation and comments" {
  cat > "$WORK_DIR/docker-compose.yml" << 'YAML'
services:
    db: # database
        ports:
            - "5432:5432"
    web: # app
        ports:
            - "4173:3000"
YAML
  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type next
  [ "$status" -eq 0 ]
  [ "$output" = "4173" ]

  cat > "$WORK_DIR/docker-compose.yml" << 'YAML'
services:
  web:
    build: .
  db: # database
    ports:
      - "5432:5432"
YAML
  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type next
  [ "$status" -eq 0 ]
  [ "$output" = "3000" ]
}

@test "resolve-port reads an Astro port only from the Astro config" {
  printf 'export default { server: { port: 5199 } }\n' > "$WORK_DIR/vite.config.ts"
  printf 'export default { server: { port: 4399 } }\n' > "$WORK_DIR/astro.config.mjs"

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type astro
  [ "$status" -eq 0 ]
  [ "$output" = "4399" ]

  run "$SCRIPT_DIR/resolve-port.sh" "$WORK_DIR" --type sveltekit
  [ "$status" -eq 0 ]
  [ "$output" = "5199" ]
}

@test "detect-url probes a silent named port once when no framework is detected" {
  printf '{ "scripts": { "dev": "node server.js --port 43127" } }\n' > "$WORK_DIR/package.json"
  mkdir -p "$MOCK_BIN"
  printf '#!/usr/bin/env bash\necho "$*" >> "$CURL_LOG"\nprintf 000\n' > "$MOCK_BIN/curl"
  chmod +x "$MOCK_BIN/curl"

  CURL_LOG="$BATS_TEST_TMPDIR/curl.log" PATH="$MOCK_BIN:$PATH" run --separate-stderr env -u CONDUCTOR_PORT "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "__NO_RUNNING_SERVER__" ]
  [ "$(grep -c 'localhost:43127' "$BATS_TEST_TMPDIR/curl.log")" -eq 1 ]
}

@test "detect-url --check-owner looks past another checkout's server on a named port" {
  local sibling_dir="$BATS_TEST_TMPDIR/sibling-workspace"
  mkdir -p "$sibling_dir"
  init_empty_test_git_repo "$WORK_DIR"
  init_empty_test_git_repo "$sibling_dir"
  printf '{ "scripts": { "dev": "node server.js --port 43127" } }\n' > "$WORK_DIR/package.json"
  write_owner_mocks

  ANSWERING_PORTS="43127 55061" LSOF_LISTENERS="43127=$sibling_dir 55061=$WORK_DIR" CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner
  [ "$status" -eq 0 ]
  [ "$output" = "http://localhost:55061" ]

  # With no server of its own running, the sibling's is still reported.
  ANSWERING_PORTS="43127" LSOF_LISTENERS="43127=$sibling_dir" CONDUCTOR_PORT=55060 PATH="$MOCK_BIN:$PATH" run --separate-stderr "$SCRIPT_DIR/detect-url.sh" "$WORK_DIR" --check-owner
  [ "$status" -eq 0 ]
  [ "${lines[0]}" = "__FOREIGN_SERVER__" ]
  [ "${lines[1]}" = "http://localhost:43127"$'\t'"$(cd "$sibling_dir" && pwd -P)" ]
}
