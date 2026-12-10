// Copy to secrets.h (git-ignored) and fill in. The c3-wifi and c3-cloud builds use it.
#pragma once
#define TAPLINK_SSID "your-network"
#define TAPLINK_PASS "your-password"
// c3-cloud only: the relay's host name (no https://) and the device token set with
// `npx wrangler secret put DEVICE_TOKEN` (cloud/README or wrangler.toml)
#define TAPLINK_CLOUD_HOST "taplink.your-account.workers.dev"
#define TAPLINK_DEVICE_TOKEN "paste-the-device-token"
