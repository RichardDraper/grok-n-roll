// SPDX-License-Identifier: MIT
#pragma once
#include <Arduino.h>
#include "Boards.h"
#include "Plugins.h"

namespace botlink {
namespace plugins {
class Button final : public Plugin {
 public:
  explicit Button(uint8_t pin, uint32_t cooldownMs = 5000)
      : pin_(pin), gate_(cooldownMs) {}
  const char* id() const override { return "button"; }
  bool begin() override {
    pinMode(pin_, INPUT_PULLUP);
    return true;
  }
  void tick(uint32_t now) override { event_ = gate_.sample(digitalRead(pin_) == LOW, now); }
  bool pressed() {
    const bool result = event_;
    event_ = false;
    return result;
  }
 private:
  uint8_t pin_;
  PressGate gate_;
  bool event_ = false;
};

class Led final : public Plugin {
 public:
  explicit Led(uint8_t pin) : pin_(pin) {}
  const char* id() const override { return "led"; }
  bool begin() override {
    pinMode(pin_, OUTPUT);
    digitalWrite(pin_, LOW);
    return true;
  }
  void changed(State state, const std::string&, uint32_t now) override {
    since_ = now;
    state_ = state;
    if (state == State::Idle) digitalWrite(pin_, LOW);
    tick(now);
  }
  void tick(uint32_t now) override {
    if (state_ == State::Idle) return;
    const uint32_t elapsed = now - since_;
    bool on = false;
    if (state_ == State::Waiting || state_ == State::Sending) on = true;
    else if (elapsed < 1200) {
      const bool success = state_ == State::Accepted || state_ == State::Replied;
      on = success || (elapsed % 400 < 150);
    } else state_ = State::Idle;
    digitalWrite(pin_, on ? HIGH : LOW);
  }
 private:
  uint8_t pin_;
  State state_ = State::Idle;
  uint32_t since_ = 0;
};

// Read a 3.3 V potentiometer or compatible analogue sensor on an ADC1 input.
// The return value is an uncalibrated ADC code. This plugin never transmits it.
class AnalogSensor final : public Plugin {
 public:
  explicit AnalogSensor(uint8_t pin) : pin_(pin) {}
  const char* id() const override { return "sensor"; }
  bool begin() override {
    analogReadResolution(12);
    return true;
  }
  uint16_t sample() const {
    uint32_t sum = 0;
    for (int i = 0; i < 8; ++i) sum += analogRead(pin_);
    return static_cast<uint16_t>(sum / 8);
  }
 private:
  uint8_t pin_;
};

// Use a passive piezo module with a logic-level driver. Only local sketch code
// calls chirp(). Avoid blocking or doing a network operation during the pulse.
class Buzzer final : public Plugin {
 public:
  explicit Buzzer(uint8_t pin) : pin_(pin) {}
  const char* id() const override { return "buzzer"; }
  bool begin() override {
    ready_ = ledcAttach(pin_, 2000, 10) && ledcWrite(pin_, 0);
    return ready_;
  }
  void chirp(uint32_t now) {
    if (ready_ && !active_) {
      start_ = now;
      active_ = ledcWrite(pin_, 512);
    }
  }
  void tick(uint32_t now) override {
    if (active_ && now - start_ >= 80 && ledcWrite(pin_, 0)) active_ = false;
  }
 private:
  uint8_t pin_;
  bool ready_ = false, active_ = false;
  uint32_t start_ = 0;
};

// For an unloaded, externally powered 50 Hz positional servo. The actuator
// remains silent on startup. Only the physical button in Workshop pulses it.
class ServoPointer final : public Plugin {
 public:
  explicit ServoPointer(uint8_t pin) : pin_(pin) {}
  const char* id() const override { return "servo"; }
  bool begin() override {
    ready_ = ledcAttach(pin_, 50, 14) && ledcWrite(pin_, 0);
    return ready_;
  }
  void tap(uint32_t now) {
    if (ready_ && !phase_ && ledcWrite(pin_, pointerDuty(150))) {
      start_ = now;
      phase_ = 1;
    }
  }
  void tick(uint32_t now) override {
    if (!phase_) return;
    if (now - start_ >= 650) {
      if (ledcWrite(pin_, 0)) phase_ = 0;
    } else if (phase_ == 1 && now - start_ >= 300 && ledcWrite(pin_, pointerDuty(0))) {
      phase_ = 2;
    }
  }
 private:
  uint8_t pin_, phase_ = 0;
  bool ready_ = false;
  uint32_t start_ = 0;
};

}  // namespace plugins
}  // namespace botlink
