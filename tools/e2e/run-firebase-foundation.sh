#!/bin/zsh
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: tools/e2e/run-firebase-foundation.sh [--platform ios|macos] [--dotnet net10.0|net11.0] [--allow-xcode-mismatch] [--package-dir output/firebase13] [--configuration Release] [--enable-nullability-validation] [--runtime-drift-case <id|all>] [--binding-surface-target <target|all>] [--firestore-emulator]

--platform macos builds the native macOS host and runs it directly on this Mac, with no
simulator. It supports the default smoke lane and --binding-surface-target, which then covers
only the packages that build for macOS.
--dotnet picks the .NET version the app under test is built for; the default is net10.0.
--allow-xcode-mismatch skips the .NET SDK's Xcode version check for a local run. Results from
such a run are provisional; release validation never passes it.

--firestore-emulator starts a disposable local Firestore for cloudfirestore-aggregate-query
or cloudfirestore-query-filters. Requires firebase-tools and Java 21 or newer.
EOF
}

repo_root="$(cd "$(dirname "$0")/../.." && pwd)"
project_dir="$repo_root/tests/E2E/Firebase.Foundation/FirebaseFoundationE2E"
project_file="$project_dir/FirebaseFoundationE2E.csproj"
bundle_id="com.googleapisforioscomponents.tests.firebase.e2e"
configuration="Release"
platform="ios"
dotnet_version="net10.0"
allow_xcode_mismatch="false"
mac_project_file="$repo_root/tests/E2E/Firebase.Foundation/FirebaseFoundationE2E.Mac/FirebaseFoundationE2E.Mac.csproj"
original_args=("$@")
firestore_emulator="false"
enable_nullability_validation="false"
runtime_drift_case=""
binding_surface_target=""
package_dir="$repo_root/output/firebase13"
artifacts_dir="$repo_root/tests/E2E/Firebase.Foundation/artifacts"
log_file="$artifacts_dir/firebase-foundation-sim.log"
result_file="$artifacts_dir/firebase-foundation-result.json"
restore_config="$artifacts_dir/NuGet.generated.config"
repo_restore_config="$repo_root/tests/E2E/Firebase.Foundation/NuGet.config"
packages_cache_dir="$artifacts_dir/packages"
runtime_drift_manifest="$repo_root/tests/E2E/Firebase.Foundation/runtime-drift-cases.json"
runtime_drift_props="$artifacts_dir/runtime-drift-case.generated.props"
runtime_drift_info="$artifacts_dir/runtime-drift-case.info"
runtime_drift_method=""
runtime_drift_binding_package=""
runtime_drift_case_count=""
binding_surface_manifest="$repo_root/tests/E2E/Firebase.Foundation/binding-surface-coverage.json"
binding_surface_document="$artifacts_dir/binding-surface-coverage.generated.json"
binding_surface_props="$artifacts_dir/binding-surface-coverage.generated.props"
binding_surface_info="$artifacts_dir/binding-surface-coverage.info"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --package-dir)
      package_dir="$2"
      shift 2
      ;;
    --configuration)
      configuration="$2"
      shift 2
      ;;
    --platform)
      platform="$2"
      shift 2
      ;;
    --dotnet)
      dotnet_version="$2"
      shift 2
      ;;
    --allow-xcode-mismatch)
      allow_xcode_mismatch="true"
      shift
      ;;
    --enable-nullability-validation)
      enable_nullability_validation="true"
      shift
      ;;
    --runtime-drift-case)
      runtime_drift_case="$2"
      shift 2
      ;;
    --binding-surface-target)
      binding_surface_target="$2"
      shift 2
      ;;
    --firestore-emulator)
      firestore_emulator="true"
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

# This allow-list is intentionally narrow: other lanes still parse hosted plist options
# and use services that are not emulated here. Audit both before adding another lane.
if [[ "$firestore_emulator" == "true" ]]; then
  case "$runtime_drift_case" in
    cloudfirestore-aggregate-query|cloudfirestore-query-filters) ;;
    *)
      echo "--firestore-emulator requires --runtime-drift-case cloudfirestore-aggregate-query or cloudfirestore-query-filters." >&2
      exit 1
      ;;
  esac
fi

case "$dotnet_version" in
  net10.0|net11.0) ;;
  *)
    echo "Unknown .NET version: $dotnet_version (expected net10.0 or net11.0)." >&2
    exit 1
    ;;
esac

case "$platform" in
  ios) ;;
  macos)
    if [[ "$firestore_emulator" == "true" || "$enable_nullability_validation" == "true" || -n "$runtime_drift_case" ]]; then
      echo "--platform macos supports only the smoke and binding surface coverage lanes." >&2
      exit 1
    fi
    project_file="$mac_project_file"
    project_dir="$(dirname "$mac_project_file")"
    log_file="$artifacts_dir/firebase-foundation-macos.log"
    result_file="$artifacts_dir/firebase-foundation-macos-result.json"
    # Separate names keep the iOS lane's inventory available for diagnostics.
    binding_surface_document="$artifacts_dir/binding-surface-coverage-macos.generated.json"
    binding_surface_props="$artifacts_dir/binding-surface-coverage-macos.generated.props"
    binding_surface_info="$artifacts_dir/binding-surface-coverage-macos.info"
    ;;
  *)
    echo "Unknown platform: $platform (expected ios or macos)." >&2
    exit 1
    ;;
esac

if [[ "$package_dir" != /* ]]; then
  package_dir="$repo_root/$package_dir"
fi


selected_modes=0
[[ "$enable_nullability_validation" == "true" ]] && selected_modes=$((selected_modes + 1))
[[ -n "$runtime_drift_case" ]] && selected_modes=$((selected_modes + 1))
[[ -n "$binding_surface_target" ]] && selected_modes=$((selected_modes + 1))
if (( selected_modes > 1 )); then
  echo "--enable-nullability-validation, --runtime-drift-case, and --binding-surface-target are mutually exclusive." >&2
  exit 1
fi

mkdir -p "$artifacts_dir"
: > "$log_file"

rm -rf "$packages_cache_dir"
mkdir -p "$packages_cache_dir"


required_packages=(
  "AdamE.Firebase.iOS.Core"
  "AdamE.Firebase.iOS.Installations"
  "AdamE.Firebase.iOS.Analytics"
  "AdamE.Google.iOS.GoogleAppMeasurement"
  "AdamE.Google.iOS.GoogleDataTransport"
  "AdamE.Google.iOS.GoogleUtilities"
  "AdamE.Google.iOS.Nanopb"
  "AdamE.Google.iOS.PromisesObjC"
)

msbuild_args=("-p:E2EDotnetVersion=$dotnet_version")
restore_args=()
if [[ "$allow_xcode_mismatch" == "true" ]]; then
  msbuild_args+=("-p:ValidateXcodeVersion=false")
fi
if [[ "$platform" == "macos" ]]; then
  # Restore, clean and build must agree on the runtime identifier.
  mac_rid="${E2E_MACOS_RUNTIME_IDENTIFIER:-osx-arm64}"
  msbuild_args+=("-p:RuntimeIdentifier=$mac_rid")
fi
if [[ "$firestore_emulator" == "true" ]]; then
  msbuild_args+=("-p:EnableFirestoreEmulator=true")
fi
if [[ "$enable_nullability_validation" == "true" ]]; then
  required_packages+=(
    "AdamE.Firebase.iOS.AppCheck"
    "AdamE.Firebase.iOS.CloudFirestore"
    "AdamE.Firebase.iOS.CloudMessaging"
    "AdamE.Firebase.iOS.Crashlytics"
    "AdamE.Firebase.iOS.Database"
    "AdamE.Firebase.iOS.PerformanceMonitoring"
  )
  msbuild_args+=("-p:EnableNullabilityValidation=true")
fi

if [[ -n "$runtime_drift_case" ]]; then
  if [[ ! -f "$runtime_drift_manifest" ]]; then
    echo "Missing runtime drift manifest: $runtime_drift_manifest" >&2
    exit 1
  fi

  python3 - "$runtime_drift_manifest" "$runtime_drift_case" "$runtime_drift_props" "$project_dir/FirebaseFoundationE2E.csproj" > "$runtime_drift_info" <<'PY'
import json
import pathlib
import re
import sys
from xml.sax.saxutils import escape

manifest_path = pathlib.Path(sys.argv[1])
case_id = sys.argv[2]
props_path = pathlib.Path(sys.argv[3])
host_project_path = pathlib.Path(sys.argv[4])
host_project = host_project_path.read_text() if host_project_path.exists() else ""
# The version defaults the host project defines.
host_versions = dict(re.findall(r"<(\w+PackageVersion)>([^<]+)</\1>", host_project))
manifest = json.loads(manifest_path.read_text())
cases = manifest.get("cases", [])

if case_id == "all":
    selected_cases = cases
else:
    case = next((entry for entry in cases if entry.get("id") == case_id), None)
    if case is None:
        available = ", ".join(sorted(entry.get("id", "<missing>") for entry in cases))
        raise SystemExit(f"Unknown runtime drift case '{case_id}'. Available cases: {available}, all")
    selected_cases = [case]

if not selected_cases:
    raise SystemExit("Runtime drift manifest does not contain any cases.")

package_versions = {}
required_package_ids = set()

# A package with no version takes its family's default, which the host project defines. That keeps
# the cases on the SDK version the hosts are on without repeating it here. A version written out is
# an override and is used as it stands.
def default_version(package_id):
    if package_id == "AdamE.Google.iOS.GoogleAppMeasurement":
        return "$(GoogleAppMeasurementPackageVersion)"
    if package_id.startswith("AdamE.Firebase.iOS."):
        return "$(FirebasePackageVersion)"
    raise SystemExit(
        f"Runtime drift package '{package_id}' has no version, and it belongs to no family with a default. Give it a version."
    )

def effective_version(version):
    return re.sub(r"\$\((\w+)\)", lambda match: host_versions.get(match.group(1), match.group(0)), version)

def add_package(package):
    package_id = package.get("id")
    if not package_id:
        raise SystemExit("Runtime drift package entries must include id.")
    version = package.get("version") or default_version(package_id)

    existing = package_versions.get(package_id)
    # A default and a pin agree when the pin is the host's current value.
    if existing is not None and effective_version(existing) != effective_version(version):
        raise SystemExit(
            f"Runtime drift manifest contains conflicting versions for '{package_id}': "
            f"'{effective_version(existing)}' and '{effective_version(version)}'."
        )

    package_versions.setdefault(package_id, version)
    required_package_ids.add(package_id)

case_entries = []
symbols = []
binding_packages = []

for selected_case in selected_cases:
    selected_case_id = selected_case.get("id")
    method = selected_case.get("method")
    binding_package = selected_case.get("bindingPackage")
    packages = selected_case.get("packages", [])

    if not selected_case_id or not method or not binding_package or packages is None:
        raise SystemExit(f"Runtime drift case '{selected_case_id or '<missing>'}' is missing required manifest fields.")

    binding_packages.append(binding_package)
    required_package_ids.add(binding_package)
    case_entries.append(f"{selected_case_id}={method}")
    symbols.append("ENABLE_RUNTIME_DRIFT_CASE_" + re.sub(r"[^A-Za-z0-9]+", "_", selected_case_id).strip("_").upper())

    for package in packages:
        add_package(package)

runtime_cases = ",".join(case_entries)
define_constants = "$(DefineConstants);ENABLE_RUNTIME_DRIFT_CASE;" + ";".join(symbols)
single_method = selected_cases[0].get("method") if len(selected_cases) == 1 else ""
props_path.write_text(
    "<Project>\n"
    "  <PropertyGroup>\n"
    f"    <RuntimeDriftCase>{escape(case_id)}</RuntimeDriftCase>\n"
    f"    <RuntimeDriftCaseMethod>{escape(single_method)}</RuntimeDriftCaseMethod>\n"
    f"    <RuntimeDriftCases>{escape(runtime_cases)}</RuntimeDriftCases>\n"
    f"    <DefineConstants>{escape(define_constants)}</DefineConstants>\n"
    "  </PropertyGroup>\n"
    "  <ItemGroup>\n"
    # The host's own references come after this file is imported, and it may reference one of these
    # packages itself. Each is handed over as a HostBasePackage item, which the host puts in place of
    # any reference of its own, so no package is referenced twice.
    + "".join(
        f"    <HostBasePackage Include=\"{escape(package_id)}\" Version=\"{escape(package_versions[package_id])}\" />\n"
        for package_id in sorted(package_versions)
    )
    + "  </ItemGroup>\n"
    "</Project>\n"
)

print(f"case-count|{len(selected_cases)}")
if len(selected_cases) == 1:
    print(f"method|{selected_cases[0]['method']}")
for selected_case in selected_cases:
    print(f"case|{selected_case['id']}")
for binding_package in sorted(set(binding_packages)):
    print(f"binding-package|{binding_package}")
for package_id in sorted(required_package_ids):
    print(f"package|{package_id}")
PY

  runtime_drift_details=("${(@f)$(<"$runtime_drift_info")}")
  for runtime_drift_detail in "${runtime_drift_details[@]}"; do
    runtime_drift_key="${runtime_drift_detail%%|*}"
    runtime_drift_value="${runtime_drift_detail#*|}"
    case "$runtime_drift_key" in
      case-count)
        runtime_drift_case_count="$runtime_drift_value"
        ;;
      method)
        runtime_drift_method="$runtime_drift_value"
        ;;
      binding-package)
        if [[ -z "$runtime_drift_binding_package" ]]; then
          runtime_drift_binding_package="$runtime_drift_value"
        else
          runtime_drift_binding_package="$runtime_drift_binding_package,$runtime_drift_value"
        fi
        required_packages+=("$runtime_drift_value")
        ;;
      package)
        required_packages+=("$runtime_drift_value")
        ;;
    esac
  done

  msbuild_args+=(
    "-p:RuntimeDriftCase=$runtime_drift_case"
    "-p:RuntimeDriftCaseMethod=$runtime_drift_method"
    "-p:RuntimeDriftCasePropsPath=$runtime_drift_props"
  )
  restore_args+=("--force-evaluate")

  if [[ "$runtime_drift_case" == "all" ]]; then
    echo "Runtime drift cases: all ($runtime_drift_case_count cases)"
  else
    echo "Runtime drift case: $runtime_drift_case ($runtime_drift_binding_package)"
  fi
fi

if [[ -n "$binding_surface_target" ]]; then
  if [[ ! -f "$binding_surface_manifest" ]]; then
    echo "Missing binding surface coverage manifest: $binding_surface_manifest" >&2
    exit 1
  fi

  echo "Generating binding surface coverage inventory for target: $binding_surface_target"
  dotnet run --project "$repo_root/scripts/FirebaseBindingAudit/FirebaseBindingAudit.csproj" -- \
    --generate-binding-surface-coverage \
    --platform "$platform" \
    --repo-root "$repo_root" \
    --coverage-manifest "$binding_surface_manifest" \
    --coverage-output "$binding_surface_document" \
    --coverage-props-output "$binding_surface_props" \
    --binding-surface-target "$binding_surface_target" \
    > "$binding_surface_info"

  python3 - "$binding_surface_document" >> "$binding_surface_info" <<'PY'
import json
import pathlib
import sys

document = json.loads(pathlib.Path(sys.argv[1]).read_text())
seen = set()
for target in document.get("targets", []):
    for package in target.get("requiredPackages", []):
        package_id = package.get("id")
        if package_id and package_id not in seen:
            seen.add(package_id)
            print(package_id)
PY

  binding_surface_details=("${(@f)$(<"$binding_surface_info")}")
  for detail in "${binding_surface_details[@]}"; do
    if [[ "$detail" == AdamE.* ]]; then
      required_packages+=("$detail")
    fi
  done

  msbuild_args+=(
    "-p:BindingSurfaceCoverageTarget=$binding_surface_target"
    "-p:BindingSurfaceCoveragePropsPath=$binding_surface_props"
  )
  restore_args+=("--force-evaluate")

  echo "Binding surface coverage target: $binding_surface_target"
fi

for package_name in "${required_packages[@]}"; do
  if ! find "$package_dir" -maxdepth 1 -name "${package_name}.*.nupkg" -print -quit | grep -q .; then
    echo "Missing package in local feed: $package_name" >&2
    exit 1
  fi
done

if [[ "$package_dir" == "$repo_root/output/firebase13" ]]; then
  restore_config="$repo_restore_config"
else
  cat > "$restore_config" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <packageSources>
    <clear />
    <add key="local-output" value="$package_dir" />
    <add key="nuget.org" value="https://api.nuget.org/v3/index.json" />
  </packageSources>
  <packageSourceMapping>
    <packageSource key="local-output">
      <package pattern="AdamE.*" />
    </packageSource>
    <packageSource key="nuget.org">
      <package pattern="*" />
    </packageSource>
  </packageSourceMapping>
</configuration>
EOF
fi

# Both hosts bundle the config file that lives beside the iOS app.
config_file="$repo_root/tests/E2E/Firebase.Foundation/FirebaseFoundationE2E/GoogleService-Info.plist"
if [[ "$firestore_emulator" != "true" && ! -f "$config_file" ]]; then
  echo "Missing Firebase config file: $config_file" >&2
  exit 1
fi


# All argument, manifest, feed, and config checks above run before emulator startup.
if [[ "$firestore_emulator" == "true" ]]; then
  if [[ "${E2E_FIRESTORE_EMULATOR_ACTIVE:-}" != "true" ]]; then
    command -v firebase >/dev/null || { echo "Install firebase-tools to use --firestore-emulator." >&2; exit 1; }
    java_version="$(java -version 2>&1)" || { echo "Java 21 or newer is required for the Firestore emulator." >&2; exit 1; }
    java_major="$(print -r -- "$java_version" | sed -nE 's/.*version "([0-9]+)[."].*/\1/p' | head -1)"
    if [[ "$java_major" != <-> ]] || (( java_major < 21 )); then
      echo "Java 21 or newer is required for the Firestore emulator; detected: $java_version" >&2
      exit 1
    fi

    # Restore the caller's environment in the consumer process, including unset values.
    consumer_command=(env -u XDG_CONFIG_HOME -u FIREBASE_EMULATORS_PATH)
    (( ${+XDG_CONFIG_HOME} )) && consumer_command+=("XDG_CONFIG_HOME=$XDG_CONFIG_HOME")
    (( ${+FIREBASE_EMULATORS_PATH} )) && consumer_command+=("FIREBASE_EMULATORS_PATH=$FIREBASE_EMULATORS_PATH")
    consumer_command+=("$repo_root/tools/e2e/run-firebase-foundation.sh" "${original_args[@]}")
    # Single-quote each argument for the POSIX shell used by firebase emulators:exec.
    quoted_consumer_command=("${(@qq)consumer_command}")
    emulator_command="${(j: :)quoted_consumer_command}"

    emulator_dir="$artifacts_dir/firestore-emulator"
    mkdir -p "$emulator_dir"
    cd "$emulator_dir"
    export XDG_CONFIG_HOME="$emulator_dir/config"
    export FIREBASE_EMULATORS_PATH="$emulator_dir/cache"
    # Other jobs on a shared machine may run their own emulators, so each run takes free
    # loopback ports instead of the checked-in defaults. The consumer receives the actual
    # Firestore endpoint from the CLI through FIRESTORE_EMULATOR_HOST.
    emulator_source="$repo_root/tests/E2E/Firebase.Foundation/emulator"
    cp "$emulator_source/firestore.rules" "$emulator_dir/firestore.rules"
    python3 - "$emulator_source/firebase.json" "$emulator_dir/firebase.json" <<'PY'
import json
import socket
import sys

config = json.load(open(sys.argv[1]))
emulators = config['emulators']
sockets = [socket.socket() for _ in range(4)]
for s in sockets:
    s.bind(('127.0.0.1', 0))
ports = [s.getsockname()[1] for s in sockets]
for s in sockets:
    s.close()
emulators['firestore']['port'], emulators['firestore']['websocketPort'], emulators['hub']['port'], emulators['logging']['port'] = ports
json.dump(config, open(sys.argv[2], 'w'), indent=2)
PY
    export E2E_FIRESTORE_EMULATOR_ACTIVE=true
    exec firebase emulators:exec --only firestore --project demo-firebase-bindings \
      --config "$emulator_dir/firebase.json" \
      --non-interactive "$emulator_command"
  fi

  emulator_endpoint="${FIRESTORE_EMULATOR_HOST:-}"
  if [[ ! "$emulator_endpoint" =~ '^127\.0\.0\.1:([0-9]{1,5})$' ]] || (( 10#${match[1]:-0} < 1 || 10#${match[1]:-0} > 65535 )); then
    echo "Expected FIRESTORE_EMULATOR_HOST to be 127.0.0.1:<port> with a valid port; refusing a non-local endpoint." >&2
    exit 1
  fi
  cd "$repo_root"
fi

echo "Restoring FirebaseFoundationE2E from $package_dir"
dotnet restore "$project_file" --configfile "$restore_config" --packages "$packages_cache_dir" "${restore_args[@]}" "${msbuild_args[@]}"

report_result() {
  local success
  success="$(/usr/bin/plutil -extract Success raw -o - "$result_file" 2>/dev/null || true)"

  echo "E2E result file: $result_file"
  cat "$result_file"
  echo
  if [[ "$success" == "true" ]]; then
    echo "Firebase foundation E2E passed."
    return 0
  fi

  echo "Firebase foundation E2E failed." >&2
  return 1
}

if [[ "$platform" == "macos" ]]; then
  echo "Cleaning FirebaseFoundationE2E for macOS ($mac_rid)"
  dotnet clean "$project_file" --configuration "$configuration" "${msbuild_args[@]}"

  echo "Building FirebaseFoundationE2E for macOS ($mac_rid)"
  dotnet build "$project_file" --configuration "$configuration" --no-restore "${msbuild_args[@]}"

  app_path="$(find "$project_dir/bin" -path "*$configuration/$dotnet_version-macos/$mac_rid/FirebaseFoundationE2E.app" -print -quit)"
  if [[ ! -d "$app_path" ]]; then
    echo "Built app not found under $project_dir/bin" >&2
    exit 1
  fi

  app_pid=""
  # Never leave the host running on a shared machine: ask it to stop, then force it.
  stop_host() {
    [[ -n "$app_pid" ]] || return 0
    if kill -0 "$app_pid" >/dev/null 2>&1; then
      kill "$app_pid" >/dev/null 2>&1 || true
      for _ in 1 2 3 4 5; do
        kill -0 "$app_pid" >/dev/null 2>&1 || break
        sleep 1
      done
      kill -9 "$app_pid" >/dev/null 2>&1 || true
    fi
    wait "$app_pid" >/dev/null 2>&1 || true
    app_pid=""
  }
  trap stop_host EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM

  timeout_seconds="${E2E_TIMEOUT_SECONDS:-90}"
  rm -f "$result_file"
  echo "Launching $app_path (up to $timeout_seconds seconds)"
  E2E_RESULT_FILE="$result_file" "$app_path/Contents/MacOS/FirebaseFoundationE2E" > "$log_file" 2>&1 &
  app_pid="$!"

  elapsed=0
  while kill -0 "$app_pid" >/dev/null 2>&1; do
    if (( elapsed >= timeout_seconds )); then
      stop_host
      cat "$log_file"
      echo "Timed out waiting for the macOS E2E host to exit." >&2
      exit 1
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done

  app_exit=0
  wait "$app_pid" || app_exit="$?"
  app_pid=""
  cat "$log_file"
  if [[ ! -f "$result_file" ]]; then
    echo "The macOS E2E host exited with code $app_exit without writing a result file." >&2
    exit 1
  fi

  lane_status=0
  report_result || lane_status="$?"
  # A result written before a crash during teardown is not a pass.
  if (( app_exit != 0 )); then
    echo "The macOS E2E host exited with code $app_exit." >&2
    exit 1
  fi
  exit "$lane_status"
fi

echo "Cleaning FirebaseFoundationE2E for iOS simulator"
dotnet clean "$project_file" \
  --configuration "$configuration" \
  --framework "$dotnet_version-ios" \
  -p:Platform=iPhoneSimulator \
  -p:RuntimeIdentifier=iossimulator-arm64 \
  "${msbuild_args[@]}"

echo "Building FirebaseFoundationE2E for iOS simulator"
dotnet build "$project_file" \
  --configuration "$configuration" \
  --framework "$dotnet_version-ios" \
  --no-restore \
  -p:Platform=iPhoneSimulator \
  -p:RuntimeIdentifier=iossimulator-arm64 \
  "${msbuild_args[@]}"

app_path="$(find "$project_dir/bin" -path "*iPhoneSimulator/$configuration/$dotnet_version-ios/iossimulator-arm64/FirebaseFoundationE2E.app" -print -quit)"
if [[ ! -d "$app_path" ]]; then
  echo "Built app not found: $app_path" >&2
  exit 1
fi

simulator_udid="$("$repo_root/tools/e2e/select-simulator.sh")"

echo "Using simulator: $simulator_udid"
xcrun simctl boot "$simulator_udid" >/dev/null 2>&1 || true
xcrun simctl bootstatus "$simulator_udid" -b

log_pid=""
cleanup() {
  if [[ -n "$log_pid" ]] && kill -0 "$log_pid" >/dev/null 2>&1; then
    kill "$log_pid" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

(xcrun simctl spawn "$simulator_udid" log stream \
  --style compact \
  --level debug \
  --predicate "processImagePath ENDSWITH[c] 'FirebaseFoundationE2E' OR eventMessage CONTAINS[c] 'E2E_STATUS:' OR eventMessage CONTAINS[c] 'E2E_RESULT:'" \
  > "$log_file" 2>&1) &
log_pid="$!"

echo "Installing app"
xcrun simctl uninstall "$simulator_udid" "$bundle_id" >/dev/null 2>&1 || true
xcrun simctl install "$simulator_udid" "$app_path"

echo "Launching app"
if [[ "$firestore_emulator" == "true" ]]; then
  export SIMCTL_CHILD_E2E_FIRESTORE_EMULATOR_HOST="$FIRESTORE_EMULATOR_HOST"
fi
xcrun simctl launch --terminate-running-process "$simulator_udid" "$bundle_id" >> "$log_file" 2>&1

data_container="$(xcrun simctl get_app_container "$simulator_udid" "$bundle_id" data)"
container_result_file="$data_container/Library/Caches/firebase-foundation-e2e-result.json"

default_timeout_seconds=90
timeout_seconds="${E2E_TIMEOUT_SECONDS:-$default_timeout_seconds}"
if [[ -z "${E2E_TIMEOUT_SECONDS:-}" && "$runtime_drift_case" == "all" && "$runtime_drift_case_count" == <-> ]]; then
  timeout_seconds=$((default_timeout_seconds + runtime_drift_case_count * 10))
fi
echo "Waiting up to $timeout_seconds seconds for E2E result"

elapsed=0
while [[ ! -f "$container_result_file" ]]; do
  if (( elapsed >= timeout_seconds )); then
    echo "Timed out waiting for E2E result file: $container_result_file" >&2
    exit 1
  fi

  sleep 2
  elapsed=$((elapsed + 2))
done

cp "$container_result_file" "$result_file"

if report_result; then
  xcrun simctl terminate "$simulator_udid" "$bundle_id" >/dev/null 2>&1 || true
  exit 0
fi

xcrun simctl terminate "$simulator_udid" "$bundle_id" >/dev/null 2>&1 || true
exit 1
