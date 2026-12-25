// SPDX-License-Identifier: MIT
#pragma once
#include <Arduino.h>
#include <Wire.h>
#include "Plugins.h"
#include "PanelText.h"

namespace botlink {
namespace plugins {
// Use a dedicated I2C bus and a known 128x64 SSD1306 with onboard reset.
// An ACK indicates that the selected address responds, not a controller ID.
class Oled final : public Plugin {
 public:
  Oled(uint8_t sda, uint8_t scl, uint8_t address = 0x3c)
      : sda_(sda), scl_(scl), address_(address) {}
  const char* id() const override { return "display"; }
  bool begin() override {
    if ((address_ != 0x3c && address_ != 0x3d) || !Wire.begin(sda_, scl_, 400000)) return false;
    delay(50);
    Wire.beginTransmission(address_);
    if (Wire.endTransmission() != 0) return false;
    // Display off, 64 rows, internal charge pump, page mode, flipped mount.
    const uint8_t setup[] = {0xae,0xd5,0x80,0xa8,63,0xd3,0,0x40,0x8d,0x14,
      0x20,2,0xa1,0xc8,0xda,0x12,0x81,0x65,0xd9,0xf1,0xdb,0x20,0xa4,0xa6,0x2e};
    const uint8_t on[] = {0xaf};
    return send(0, setup, sizeof(setup)) && draw("BOOT", "Starting") && send(0, on, 1);
  }
  void changed(State state, const std::string& text, uint32_t) override {
    if (!draw(label(state), text)) Serial.println("OLED write failed");
  }
 private:
  bool draw(const std::string& title, const std::string& body) {
    const auto heading = panel::preview(title);
    const auto content = panel::preview(body);
    for (unsigned page = 0; page < 8; ++page) {
      const uint8_t pos[] = {static_cast<uint8_t>(0xb0 + page),0,0x10};
      if (!send(0, pos, sizeof(pos))) return false;
      uint8_t pixels[128];
      if (page == 0) {
        panel::raster(heading, 0, pixels);
        for (auto& column : pixels) column ^= 0xff;
      } else {
        panel::raster(content, (page - 1) * panel::Width, pixels);
      }
      for (unsigned i = 0; i < 128; i += 16)
        if (!send(0x40, pixels + i, 16)) return false;
    }
    return true;
  }
  bool send(uint8_t control, const uint8_t* data, size_t count) {
    Wire.beginTransmission(address_);
    const bool complete = Wire.write(control) == 1 && Wire.write(data, count) == count;
    return Wire.endTransmission() == 0 && complete;
  }
  uint8_t sda_, scl_, address_;
};
}  // namespace plugins
}  // namespace botlink
