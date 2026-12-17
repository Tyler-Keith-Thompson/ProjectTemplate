#!/usr/bin/env bash
# Prints which development profile signs the app for this iPhone, as Apps/ProjectName/BUILD.bazel's
# signing_profile define takes it: `app` for "iOS Team Provisioning Profile: <bundle identifier>",
# `wildcard` for "iOS Team Provisioning Profile: *". Xcode's automatic signing makes the first, but
# signs with the second instead when the team already has it and the app needs no capability, so
# either can be the one that holds the iPhone. The bundle identifier's comes first when both do.
# Fails, naming both, when neither includes the iPhone.
#
# The phone recipes ask it for the iPhone app and, when the app embeds a watch app, once more for
# that (<bundle identifier>.watchkitapp), whose profile Xcode picks on its own: an iPhone app with a
# capability gets its own profile while a watch app without one takes the wildcard. That answer is
# the watch app's watch_signing_profile define. Xcode's team profiles hold every
# device the team registered, so one that includes the iPhone is current for the paired watch too.
#
# usage: signing-profile.sh <bundle identifier> [udid]
set -euo pipefail

identifier=$1
udid=${2:-}
[[ -n "$udid" ]] || udid=$(bash "$(dirname "$0")/connected-iphone.sh")

found=
for profile in "$HOME"/Library/Developer/Xcode/UserData/Provisioning\ Profiles/*.mobileprovision \
    "$HOME"/Library/MobileDevice/Provisioning\ Profiles/*.mobileprovision; do
    [[ -f "$profile" ]] || continue
    plist=$(security cms -D -i "$profile" 2>/dev/null) || continue
    case $(plutil -extract Name raw - <<<"$plist" 2>/dev/null) in
        "iOS Team Provisioning Profile: $identifier") kind=app ;;
        "iOS Team Provisioning Profile: *") kind=wildcard ;;
        *) continue ;;
    esac
    plutil -extract ProvisionedDevices json -o - - <<<"$plist" 2>/dev/null | grep -q "\"$udid\"" || continue
    [[ "$kind" == app ]] && { echo app; exit 0; }
    found=wildcard
done

[[ -n "$found" ]] && { echo "$found"; exit 0; }
echo "Neither \"iOS Team Provisioning Profile: $identifier\" nor \"iOS Team Provisioning Profile: *\" is on this Mac with this iPhone in it." >&2
echo "No provisioning profile includes this iPhone ($udid). Run just phone-provision first." >&2
exit 1
