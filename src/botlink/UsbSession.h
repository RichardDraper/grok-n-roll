// SPDX-License-Identifier: MIT
#pragma once
#include <BotLinkESP32.h>
#include "ExampleWiFi.h"
#include "SerialConsole.h"
#include "SecureStore.h"
#if defined(GNR_SIGNED_UPDATES)
#include "SignedUpdate.h"
#endif
#if defined(CORE_DEBUG_LEVEL) && CORE_DEBUG_LEVEL > 0
#error "Select Core Debug Level: None. Debug logs may expose URLs or credentials."
#endif

namespace botlink {
class UsbSession {
 public:
  explicit UsbSession(Mode mode) : mode_(mode),
      link_(settings_.endpoint, settings_.token, settings_.ca),
      bot_(link_, mode), console_(bot_) {}
  bool setCapabilities(const std::string& csv) { return bot_.setCapabilities(csv); }
  bool online() const { return online_ && WiFi.status() == WL_CONNECTED; }
  Client& client() { return bot_; }
  void tick() { if (online_) console_.tick(); }

  void begin() {
    Serial.setRxBufferSize(8192);
    Serial.begin(115200);
    Serial.setDebugOutput(false);
    Serial.setTimeout(3000);
    const bool direct = mode_ == Mode::Direct;
    console_.setForget([](){
      if (!SecureStore::forget()) {
        Serial.println("Storage unavailable or erase failed.");
        return;
      }
      Serial.println("Saved sessions erased. Restarting.");
      Serial.flush();
      ESP.restart();
    });
    bool saved = SecureStore::read(direct, settings_);
    if (saved) {
      const uint32_t start = millis();
      while (millis() - start < 5000) {
        Serial.println(direct ? "BotLink/1 Direct SAVED" : "BotLink/1 TwoWay SAVED");
        delay(250);
        if (Serial.available() && Serial.read() == '!') {
          saved = false;
          break;
        }
      }
      if (saved && joinNetwork(settings_.name, settings_.password)) {
        connected();
        return;
      }
      settings_.clear();
    }
    while (Serial.available() <= 0) {
      Serial.println(direct ? "BotLink/1 Direct READY" : "BotLink/1 TwoWay READY");
      delay(300);
    }
    char magic[4];
    if (Serial.readBytes(magic, 4) != 4) { failed(); return; }
    if (!memcmp(magic, "GNUP", 4)) {
#ifdef GNR_SIGNED_UPDATES
      if (receiveUpdate()) {
        Serial.println("GNR update OK");
        Serial.flush();
        delay(250);
        ESP.restart();
      }
#endif
      Serial.println("GNR update rejected. Reset board.");
      return;
    }
    const bool persist = !memcmp(magic, direct ? "BL2D" : "BL2R", 4);
    if ((!persist && memcmp(magic, direct ? "BL1D" : "BL1R", 4)) ||
        !field(settings_.name) || !field(settings_.password) ||
        !field(settings_.endpoint) || !field(settings_.token) ||
        !field(settings_.ca) || !settings_.valid()) {
      failed();
      return;
    }
    if (persist && !SecureStore::available()) {
      settings_.clear();
      Serial.println("Storage unavailable. Use RAM mode and reset.");
      return;
    }
    if (!joinNetwork(settings_.name, settings_.password)) {
      settings_.clear();
      return;
    }
    if (persist && !SecureStore::write(direct, settings_)) {
      settings_.clear();
      Serial.println("Storage failed. Reset board.");
      return;
    }
    connected();
  }

 private:
  void failed() {
    settings_.clear();
    Serial.println("Bad USB settings. Reset board.");
  }
  void connected() {
    mbedtls_platform_zeroize(settings_.password, sizeof(settings_.password));
    online_ = true;
    Serial.println("BotLink/1 OK");
    console_.begin();
  }
  template<size_t N> static bool field(char (&data)[N]) {
    uint8_t size[2];
    if (Serial.readBytes(size, 2) != 2) return false;
    const size_t length = (size[0] << 8) | size[1];
    if (length == 0 || length >= N || Serial.readBytes(data, length) != length ||
        memchr(data, 0, length)) return false;
    data[length] = 0;
    return true;
  }
  Settings settings_ = {};
  const Mode mode_;
  Esp32Https link_;
  Client bot_;
  SerialConsole console_;
  bool online_ = false;
};
}  // namespace botlink
