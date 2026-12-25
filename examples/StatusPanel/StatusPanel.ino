// SPDX-License-Identifier: MIT
// See docs/HARDWARE.md. Upload, then provision as TwoWay using the USB tool.
#include <GrokNRoll.h>
#include <botlink/UsbSession.h>
#include <botlink/plugins/Devices.h>
#include <botlink/plugins/Oled.h>

namespace hw = botlink::plugins;
constexpr auto pins = hw::Reference;
hw::Registry devices;
hw::Button button(pins.button);
hw::Led led(pins.led);
hw::Oled display(pins.sda, pins.scl);
botlink::UsbSession session(botlink::Mode::Relay);

void setup() {
  devices.add(button);
  devices.add(led);
  devices.add(display);  // No display? Continue with the LED and USB console.
  session.setCapabilities(devices.capabilities());
  session.begin();
  if (!devices.has("display")) Serial.println("No OLED. Check wiring and reset.");
  devices.notify(session.online() ? botlink::State::Idle : botlink::State::Failed,
                 session.online() ? "Press for a fact" : "Check USB setup", millis());
}

void loop() {
  session.tick();
  devices.tick(millis());
  auto& bot = session.client();
  if (button.pressed() && session.online() && !bot.busy()) {
    devices.notify(botlink::State::Sending, "", millis());
    bot.send("Tell me a space fact in fewer than 100 ASCII characters.", millis());
  }
  devices.observe(bot, millis());
  delay(5);
}
