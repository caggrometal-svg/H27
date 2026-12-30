import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "com.h27.honestidad27",
  appName: "H27",
  // Bundle the interface inside the APK. The app must open even when Render is
  // waking from its Free-instance idle period or the phone is temporarily offline.
  webDir: "web",
  plugins: {
    CapacitorHttp: {
      enabled: true
    }
  }
};

export default config;
