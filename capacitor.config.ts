import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "com.h27.honestidad27",
  appName: "H27 Honestidad27",
  webDir: "web",
  server: {
    // New URL per Android build forces WebView to request the current HTML document.
    url: "https://h27.onrender.com/?h27_apk=responsive-20261228",
    androidScheme: "https"
  }
};

export default config;
