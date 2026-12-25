// SPDX-License-Identifier: MIT
#pragma once
#include <cstdint>

namespace botlink {
namespace plugins {
// All numbers are GPIO numbers. These are external components, not onboard LEDs.
struct Board {
  const char* id;
  uint8_t button, led, sensor, sda, scl, buzzer, servo;
};

constexpr Board DevKitC = {"esp32-devkitc-v4", 27, 25, 34, 21, 22, 26, 33};
constexpr Board DevKitS3 = {"esp32-s3-devkitc-1", 4, 5, 6, 8, 9, 7, 10};

// An SoC target selects a reference pin map. It cannot identify board wiring.
#if defined(CONFIG_IDF_TARGET_ESP32S3)
constexpr Board Reference = DevKitS3;
#elif defined(CONFIG_IDF_TARGET_ESP32)
constexpr Board Reference = DevKitC;
#endif
}  // namespace plugins
}  // namespace botlink
