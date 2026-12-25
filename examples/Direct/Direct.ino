// SPDX-License-Identifier: MIT
// After upload, use tools/connect.py Direct --port YOUR_PORT.
#include <GrokNRoll.h>
#include <botlink/UsbSession.h>

botlink::UsbSession session(botlink::Mode::Direct);

void setup() { session.begin(); }

void loop() {
  session.tick();
  delay(5);
}
