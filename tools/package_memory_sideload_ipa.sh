#!/usr/bin/env bash
# Package the generic app with an entitlement request that a sideloader can read.
set -euo pipefail

app_source=${1:?Usage: package_memory_sideload_ipa.sh APP ENTITLEMENTS OUTPUT_IPA}
entitlements=${2:?Missing entitlements plist}
output=${3:?Missing output IPA}
output_dir=$(cd "$(dirname "$output")" && pwd)
output="$output_dir/$(basename "$output")"
[[ ! -e "$output" ]]
[[ ! -e "$app_source/embedded.mobileprovision" ]]
[[ ! -e "$app_source/_CodeSignature" ]]
# This workflow only handles the generic app, which contains no nested native modules.
[[ ! -d "$app_source/Frameworks" ]]

scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
mkdir "$scratch/Payload"
app="$scratch/Payload/SSDProbe.app"
ditto "$app_source" "$app"
codesign --force --sign - --entitlements "$entitlements" --generate-entitlement-der "$app"
codesign --verify --strict "$app"
codesign --display --entitlements - "$app" > "$scratch/entitlements.plist"
key=com.apple.developer.kernel.increased-memory-limit
[[ $(/usr/libexec/PlistBuddy -c "Print :$key" "$scratch/entitlements.plist") == true ]]
(cd "$scratch" && zip -qr app.ipa Payload)
unzip -tq "$scratch/app.ipa"
cp -n "$scratch/app.ipa" "$output"
