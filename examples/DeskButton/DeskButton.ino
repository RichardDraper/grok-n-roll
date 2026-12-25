// SPDX-License-Identifier: MIT
// See docs/HARDWARE.md. Upload, then provision as Direct using the USB tool.
#include <GrokNRoll.h>
#include <botlink/UsbSession.h>
#include <botlink/plugins/Devices.h>

namespace hw = botlink::plugins;
constexpr auto pins = hw::Reference;
hw::Registry devices;
hw::Button button(pins.button);
hw::Led led(pins.led);
botlink::UsbSession session(botlink::Mode::Direct);

void setup() {
  devices.add(button);
  devices.add(led);
  session.setCapabilities(devices.capabilities());
  session.begin();
}

void loop() {
  session.tick();
  devices.tick(millis());
  auto& bot = session.client();
  if (button.pressed() && session.online() && !bot.busy()) {
    devices.notify(botlink::State::Sending, "", millis());
    bot.send("Give me one surprising fact about the ocean in a sentence.", millis());
  }
  devices.observe(bot, millis());
  delay(5);
}
