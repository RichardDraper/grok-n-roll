# Grok ’n’ Roll hardware gallery

Start with **DeskButton** for the shortest path from a physical press to a Grok Bot routine. **Workshop** lets you try the drivers without Wi-Fi or a Grok account. All three examples use Arduino-ESP32 3.3.13 and its bundled libraries. They use external components and require no PSRAM.

| Example | Fit these components | USB setup | What to expect |
| --- | --- | --- | --- |
| [DeskButton](../examples/DeskButton/DeskButton.ino) | Button and LED | Direct | One press requests an ocean fact. The answer appears in your Bot chat. |
| [StatusPanel](../examples/StatusPanel/StatusPanel.ino) | Button, LED and 128×64 SSD1306 | TwoWay | The OLED shows the job state, then a preview of a short space fact. The complete reply appears on USB. |
| [Workshop](../examples/Workshop/Workshop.ino) | Button, LED and 10 kΩ potentiometer | Serial Monitor at 115200 baud | Turn the dial and press to read the ADC. Optional local extras add a display, beep and moving pointer. |

These pin maps target the two reference boards below. Their chip families select a default map when compiled. Firmware cannot identify the wiring of a carrier board or clone. Compare the silkscreen with the manufacturer's pinout before connecting anything. Use the USB-to-UART connector on these boards for the default build. Use a 2.4 GHz network for live sketches.

## Wire the reference projects

Disconnect all power while wiring. Use the **GPIO numbers**, even when the header positions differ. Power the ESP32 from USB only. Use 3.3 V logic and a common ground. Keep 5 V away from all GPIOs, including I²C pull-ups.

| Signal | [ESP32-DevKitC V4, WROOM-32E](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html) | [ESP32-S3-DevKitC-1](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp-dev-kits-en-master-esp32s3.pdf#page=10) | Wiring |
| --- | ---: | ---: | --- |
| Button | 27 | 4 | Normally open momentary switch from GPIO to GND. The driver enables the internal pull-up. |
| LED | 25 | 5 | GPIO through a 470 Ω resistor to the red LED anode. Cathode to GND. |
| Sensor | 34 | 6 | Potentiometer wiper to ADC1. Two outer legs to 3V3 and GND. |
| OLED SDA | 21 | 8 | Data to SDA. Use a dedicated 3.3 V module with onboard reset and pull-ups. |
| OLED SCL | 22 | 9 | Clock to SCL. Connect display VCC to 3V3 and GND to GND. |
| Buzzer input | 26 | 7 | Signal input of a low-current 3.3 V passive piezo module with onboard driver. VCC to 3V3, GND to GND. |
| Servo signal | 33 | 10 | Only the control input of a compatible positional servo. See power notes below. |

## Try DeskButton

1. With power disconnected, wire just the first two rows. Four-leg buttons often have two permanently connected pairs. Use contacts that connect only while pressed.
2. Upload **DeskButton** for your board. Follow the [Direct setup](../README.md) to enter your own settings over USB. Leave the button released until the console is ready.
3. Press once, then release. The LED stays on during the physical request. A steady 1.2-second tail and an accepted status mean the trigger was received. Check Grok Bot for the result. Three short flashes indicate a failure or cancellation. Check the Bot history before trying again.
4. Change the question in `bot.send(...)` and upload again for your own read-only routine. The USB console also accepts typed questions.

The button waits for a stable release before arming. It debounces both edges for 35 ms and fires once per press with a five-second cooldown. Holding it never repeats. A sampled press during a busy job or cooldown is discarded. A short press during a blocking HTTPS operation can be missed. These limits apply to the physical input only.

## Return text with StatusPanel

Configure the [relay](../extras/relay/README.md), upload **StatusPanel** and provision it as **TwoWay**. The driver checks address `0x3C` only. For a known `0x3D` display, pass `0x3d` as the third constructor argument. An address acknowledgement cannot identify the chip. Use a known SSD1306 on this bus. A missing display leaves the console, button and LED usable.

The display shows an inverted heading and seven rows of 21 characters. Text wraps by character, becomes uppercase and ends in three dots if truncated. Unsupported glyphs become question marks. Check the full USB text if numbers or punctuation matter.

## Try the optional local drivers

**Workshop** reports the average of eight uncalibrated 12-bit samples when pressed, with a one-second cooldown. Readings may saturate near either rail. The example sends nothing to a network. Enable optional modules individually by changing `useDisplay`, `useBuzzer` or `useServo` to `true` in the sketch and rebuilding. The buzzer sounds at 2 kHz for about 80 ms. A bare loudspeaker requires an amplifier and a different driver.

Use an unloaded **50 Hz positional servo** rated for 3.3 V control and 1,500–1,650 µs pulses. Use a separate low-voltage supply rated for the servo's voltage and stall current. Join its ground to ESP32 ground. Keep its positive lead separate from the ESP32 power rails. Leave the horn off during first tests and keep clear of the shaft. The local button requests a small deflection, then centre, then stops pulses after roughly 650 ms. Servos can move on power-up and may keep holding position. Disconnect their supply before handling. See [servo power guidance](https://learn.adafruit.com/circuitpython-essentials/circuitpython-servo).

## Extend the framework

The [registry](../src/botlink/plugins/Plugins.h) initialises up to eight drivers. Call `devices.add(driver)` before provisioning. Each driver needs a stable, unique lowercase ID of up to 32 characters and a `begin()` method returning success. Optional `tick(now)` handles input and timing. Optional `changed(state, text, now)` handles status. Keep drivers alive while registered.

```cpp
struct Counter : botlink::plugins::Plugin {
  unsigned replies = 0;
  const char* id() const override { return "counter"; }
  bool begin() override { return true; }
  void changed(botlink::State state, const std::string&, uint32_t) override {
    if (state == botlink::State::Replied) ++replies;
  }
};
Counter counter;  // Add devices.add(counter) before setCapabilities() in StatusPanel.
```

Only initialised drivers enter `devices.capabilities()`. GPIO-only components are declared by the sketch, since an unpressed switch and an empty pin can look identical. These names describe available features and grant no permissions. The servo and buzzer respond only to local Workshop code. Treat all Bot replies as untrusted display text.

To port a board, replace `hw::Reference` with an explicit `hw::Board` value using the [field order](../src/botlink/plugins/Boards.h). Check flash, boot, USB and ADC restrictions. Add a matching [profile](../profiles/boards.json), link the board manufacturer's pinout, run the host checks and report which functions you verified on hardware. The reference sketches have not been bench-tested here.
