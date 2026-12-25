// SPDX-License-Identifier: MIT
// Optional UI shared by the example sketches. The core doesn't own any pins.
#pragma once
#include <Arduino.h>
#include <BotLink.h>

namespace botlink {
class SerialConsole {
 public:
  explicit SerialConsole(Client& bot) : bot_(bot) {}

  void setForget(void (*f)()) { forget_ = f; }
  void begin() {
    bot_.onChange([](const Client& bot) {
      Serial.printf("[%s] %d\n", label(bot.state()), bot.status());
      if (!bot.id().empty() && bot.state() == State::Sending)
        Serial.printf("Request %s\n", bot.id().c_str());
      if (bot.mode() == Mode::Relay && !bot.id().empty() &&
          (bot.state() == State::TimedOut || bot.state() == State::Cancelled ||
           bot.state() == State::Failed))
        Serial.printf("Fetch without resending: /resume %s\n", bot.id().c_str());
      if (bot.state() == State::Replied) {
        // Strip ASCII terminal controls other than LF and tab.
        for (unsigned char c : bot.reply())
          if ((c >= 32 && c != 127) || c == '\n' || c == '\t') Serial.write(c);
        Serial.println();
      }
    });
    Serial.println("Send text or /cancel, /capabilities, /resume ID, /forget");
    Serial.printf("Capabilities: %s\n", bot_.capabilities().c_str());
  }

  void tick() {
    bot_.tick(millis());
    for (int n = 0; n < 64 && Serial.available(); ++n) {
      const int c = Serial.read();
      if (c < 0) break;
      if (c == '\r' || c == '\n') {
        if (overflow_) Serial.println("Message exceeds 1024 bytes.");
        else if (line_ == "/cancel") bot_.cancel();
        else if (line_ == "/capabilities")
          Serial.printf("Capabilities: %s\n", bot_.capabilities().c_str());
        else if (line_ == "/forget" && forget_) forget_();
        else if (line_ == "/resume" || line_.compare(0, 8, "/resume ") == 0) {
          const auto id = line_.size() > 8 ? line_.substr(8) : bot_.id();
          if (!bot_.resume(id, millis())) Serial.println("Resume needs an idle relay and a 32-digit hex ID.");
        }
        else if (!line_.empty() && line_[0] == '/') Serial.println("Unknown local command.");
        else if (!line_.empty()) {
          if (bot_.busy()) Serial.println("Busy. Wait for the current job.");
          else bot_.send(line_, millis());
        }
        line_.clear();
        overflow_ = false;
      } else if (line_.size() < MaxQuestion) line_ += static_cast<char>(c);
      else overflow_ = true;
    }
  }

 private:
  Client& bot_;
  std::string line_;
  bool overflow_ = false;
  void (*forget_)() = nullptr;
};
}  // namespace botlink
