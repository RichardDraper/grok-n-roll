// SPDX-License-Identifier: MIT
// Wi-Fi and clock setup for the example sketches only.
#pragma once
#include <WiFi.h>
#include <time.h>
namespace botlink {
inline bool joinNetwork(const char* ssid, const char* password) {
  WiFi.persistent(false);  // Keep this session out of the Wi-Fi flash store.
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(ssid, password);
  uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 25000) delay(200);
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Wi-Fi failed. Check credentials and reset.");
    return false;
  }
  configTime(0, 0, "pool.ntp.org", "time.cloudflare.com");
  start = millis();
  while (time(nullptr) < 1735689600 && millis() - start < 20000) delay(200);
  if (time(nullptr) < 1735689600) {
    Serial.println("Clock sync failed. Check NTP and reset.");
    return false;
  }
  return true;
}
}  // namespace botlink
