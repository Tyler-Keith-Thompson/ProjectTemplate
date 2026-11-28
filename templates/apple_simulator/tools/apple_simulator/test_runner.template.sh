#!/bin/bash
# Runs a hostless watchOS, tvOS or visionOS test bundle in the simulator
# (tools/apple_simulator/test_runner.bzl). The placeholders are filled twice: the simulator's by the
# runner rule, the rest by the watchos_unit_test, tvos_unit_test or visionos_unit_test.
set -euo pipefail

device_type="%(device_type)s"
os_version="%(os_version)s"
platform="%(platform)s"
platform_name="%(platform_name)s"
runtime_prefix="%(runtime_prefix)s"
simulator_directory="%(simulator_directory)s"
test_bundle_path="%(test_bundle_path)s"
test_env="%(test_env)s"
test_env_inherit=%(test_env_inherit)s

work="$(mktemp -d "${TEST_TMPDIR:-${TMPDIR:-/tmp}}/${platform}_test.XXXXXX")"
trap 'rm -rf "$work"' EXIT

if [[ "$test_bundle_path" == *.xctest ]]; then
  cp -cRL "$test_bundle_path" "$work"
else
  unzip -qq -d "$work" "$test_bundle_path"
fi
bundle="$(find "$work" -maxdepth 1 -name '*.xctest' -type d -print -quit)"
# Bazel's outputs are read-only, and the agent writes beside the bundle.
chmod -R u+w "$bundle"

runtime="com.apple.CoreSimulator.SimRuntime.${runtime_prefix}-${os_version//./-}"
if ! xcrun simctl list runtimes | grep -qF "$runtime"; then
  echo "error: the $platform_name $os_version simulator runtime, which Xcode's $platform_name SDK needs, isn't installed." >&2
  echo "Install it with \`xcodebuild -downloadPlatform $platform_name\`, or in Xcode's Settings > Components." >&2
  exit 1
fi

# One simulator per device type and version, made the first time and kept, so later runs only boot
# it. Named after both, so a new Xcode makes a new one rather than reusing the old. Every Bazel
# server on the Mac (each worktree's, a mutation run's copy) shares it: it is never shut down here,
# as another server's test may be running in it, and finding, creating and booting it happen under
# one lock, so two servers don't make two of the same name or boot it twice.
name="bazel-${platform}-test-${device_type//[^A-Za-z0-9]/-}-${os_version}"
lock="/tmp/${name}.lock"
/usr/bin/perl -MFcntl=:flock -e '
  my ($lock, $name, $device_type, $runtime, $platform_name, $os_version, $out) = @ARGV;
  open(my $handle, ">>", $lock) or die "error: cannot open the simulator lock $lock: $!\n";
  flock($handle, LOCK_EX) or die "error: cannot lock $lock: $!\n";
  my ($udid) = `xcrun simctl list devices "$platform_name $os_version"` =~ /^\s+\Q$name\E \(([0-9A-F-]{36})\)/m;
  if (!$udid) {
    chomp($udid = `xcrun simctl create "$name" "$device_type" "$runtime"`);
    die "error: xcrun simctl create \"$name\" \"$device_type\" $runtime failed\n" if $? or !$udid;
  }
  system("xcrun simctl bootstatus $udid -b >/dev/null") == 0
    or die "error: the simulator $name ($udid) did not boot\n";
  open(my $result, ">", $out) or die "error: cannot write $out: $!\n";
  print $result $udid;
' "$lock" "$name" "$device_type" "$runtime" "$platform_name" "$os_version" "$work/udid"
udid="$(cat "$work/udid")"

# The test's environment reaches the process in the simulator as SIMCTL_CHILD_ variables.
child_env=()
if [[ -n "$test_env" ]]; then
  IFS=',' read -r -a pairs <<<"$test_env"
  for pair in "${pairs[@]}"; do
    child_env+=("SIMCTL_CHILD_$pair")
  done
fi
for variable in "${test_env_inherit[@]:-}"; do
  if [[ -n "$variable" && -n "${!variable+set}" ]]; then
    child_env+=("SIMCTL_CHILD_$variable=${!variable}")
  fi
done

developer="${DEVELOPER_DIR:-$(xcode-select -p)}/Platforms/$simulator_directory.platform/Developer"
log="$work/test.log"
status=0
# pipefail: the agent's status, not tee's.
env "${child_env[@]+"${child_env[@]}"}" \
  SIMCTL_CHILD_DYLD_LIBRARY_PATH="$developer/usr/lib" \
  SIMCTL_CHILD_DYLD_FALLBACK_FRAMEWORK_PATH="$developer/Library/Frameworks" \
  xcrun simctl spawn "$udid" "$developer/Library/Xcode/Agents/xctest" -XCTest All "$bundle" \
  2>&1 | tee "$log" || status=$?
if [[ "$status" -ne 0 ]]; then
  echo "error: the tests exited with $status" >&2
  exit "$status"
fi

# The agent can exit 0 though a test failed: Swift Testing's failures don't reach its status. So the
# log decides, after the status.
if grep -qE 'Test run with [0-9]+ tests?.* failed|Executed [0-9]+ tests?, with [1-9][0-9]* failures?' "$log"; then
  echo "error: tests failed" >&2
  exit 1
fi
# A bundle that ran nothing passes the agent, as does a crash after the last test finished.
if ! grep -qE 'Test run with [1-9][0-9]* tests?|Executed [1-9][0-9]* tests?' "$log"; then
  echo "error: no tests ran; is the bundle empty, or every test left out?" >&2
  exit 1
fi
if grep -qE '(^|: )Fatal error:|^libc\+\+abi(\.dylib)?: terminating' "$log"; then
  echo "error: the log holds a crash after the tests reported" >&2
  exit 1
fi
