import posthog from "posthog-js";

// Old legacy note: mixpanel.track("legacy_visit") should NOT be flagged because it is a comment!

export function AppRootLayout({ userId }: { userId: string }) {
  // Drift #1: Initializes PostHog unconditionally before any consent banner
  posthog.init("phc_demo_novapulse_key", {
    api_host: "https://us.i.posthog.com",
  });

  // Drift #2: Writes tracking cookie immediately on mount without consent
  document.cookie = `np_ad_track=${userId}; path=/; max-age=2592000`;

  return "NovaPulse Root Mounted";
}
