// SPDX-License-Identifier: MIT
// An offline replacement for the network connection. No Wi-Fi or account.
#include <GrokNRoll.h>
#include <botlink/SerialConsole.h>

class Echo : public botlink::Connection {
 public:
  void randomBytes(uint8_t out[16]) override {
    for (int i = 0; i < 16; ++i) out[i] = random(256); // demo only
  }
  botlink::Response post(const std::string&, const char*, const std::string& text) override {
    reply = "Echo: " + text;
    return {202, ""};
  }
  botlink::Response get(const std::string&) override { return {200, reply}; }

 private:
  std::string reply;
};

Echo echo;
botlink::Client bot(echo, botlink::Mode::Relay);
botlink::SerialConsole consoleUI(bot);

void setup() {
  Serial.begin(115200);
  delay(1000);
  consoleUI.begin();
}

void loop() {
  consoleUI.tick();
  delay(5);
}
