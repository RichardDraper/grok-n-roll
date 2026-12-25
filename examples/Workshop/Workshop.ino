// SPDX-License-Identifier: MIT
// Offline driver test. Wire a button, LED and potentiometer per docs/HARDWARE.md.
// Enable additional hardware only after verifying the wiring and power supplies.
#include <GrokNRoll.h>
#include <botlink/plugins/Devices.h>
#include <botlink/plugins/Oled.h>

namespace hw = botlink::plugins;
constexpr bool useDisplay = false;
constexpr bool useBuzzer = false;
constexpr bool useServo = false;
constexpr auto pins = hw::Reference;
hw::Registry devices;
hw::Button button(pins.button, 1000);
hw::Led led(pins.led);
hw::AnalogSensor sensor(pins.sensor);
hw::Oled display(pins.sda, pins.scl);
hw::Buzzer piezo(pins.buzzer);
hw::ServoPointer pointer(pins.servo);

void setup() {
  Serial.begin(115200);
  delay(1000);
  devices.add(button);
  devices.add(led);
  devices.add(sensor);
  if (useDisplay && !devices.add(display)) Serial.println("Display missing");
  if (useBuzzer && !devices.add(piezo)) Serial.println("Piezo unavailable");
  if (useServo && !devices.add(pointer)) Serial.println("Servo unavailable");
  Serial.println("Workshop/1 READY");
  Serial.printf("Capabilities: %s\n", devices.capabilities());
  devices.notify(botlink::State::Idle, "Turn dial and press", millis());
}

void loop() {
  devices.tick(millis());
  if (button.pressed()) {
    const std::string reading = "ADC " + std::to_string(sensor.sample()) + " / 4095";
    Serial.println(reading.c_str());
    devices.notify(botlink::State::Accepted, reading, millis());
    if (useBuzzer) piezo.chirp(millis());
    if (useServo) pointer.tap(millis());
  }
  delay(5);
}
