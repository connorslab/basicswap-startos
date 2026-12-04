ARCHES := x86
include node_modules/@start9labs/start-sdk/s9pk.mk

# The SDK includes this directory as an ingredient even for packages with no assets.
assets:
	mkdir -p "$@"
