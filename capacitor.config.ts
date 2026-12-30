import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "com.h27.honestidad27",
  appName: "H27",
  webDir: "web",
  server: {
    // New URL per Android build forces WebView to request the current HTML document.
    url: "https://h27.onrender.com/?h27_apk=identity-20261230",
    androidScheme: "https"
  }
};

export default config;
