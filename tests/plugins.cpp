// SPDX-License-Identifier: MIT
#include <botlink/plugins/Boards.h>
#include <botlink/plugins/PanelText.h>
#include <botlink/plugins/Plugins.h>
#include <cassert>
#include <iostream>
using namespace botlink;
using namespace botlink::plugins;

struct Recorder : Plugin {
  explicit Recorder(const char* name) : key(name) {}
  const char* id() const override { return key; }
  bool begin() override { ++starts; return connected; }
  void tick(uint32_t t) override { last = t; }
  void changed(State state, const std::string& text, uint32_t) override {
    ++changes;
    seen = state;
    message = text;
  }
  const char* key;
  bool connected = true;
  int starts = 0, changes = 0;
  uint32_t last = 0;
  State seen = State::Idle;
  std::string message;
};

struct Mock : Connection {
  uint8_t next = 0;
  std::string json;
  void randomBytes(uint8_t out[16]) override {
    for (int i = 0; i < 16; ++i) out[i] = next++;
  }
  Response post(const std::string&, const char*, const std::string& body) override {
    json = body;
    return {200, ""};
  }
  Response get(const std::string&) override { return {404, ""}; }
};

int main() {
  PressGate key(1000, 35);
  assert(!key.sample(true, 0) && !key.sample(true, 100));  // held at reset
  assert(!key.sample(false, 120) && !key.sample(false, 155));
  assert(!key.sample(true, 200) && !key.sample(false, 206));
  assert(!key.sample(true, 211) && !key.sample(true, 245));  // bounce
  assert(key.sample(true, 246) && !key.sample(true, 260));
  assert(!key.sample(false, 300) && !key.sample(false, 335));
  assert(!key.sample(true, 400) && !key.sample(true, 435));  // cooldown
  assert(!key.sample(true, 2000));  // a held press never fires later
  assert(!key.sample(false, 2010) && !key.sample(false, 2045));
  assert(!key.sample(true, 2080) && key.sample(true, 2115));

  PressGate wrap(40, 5);
  wrap.sample(false, UINT32_MAX - 13);
  wrap.sample(false, UINT32_MAX - 8);
  wrap.sample(true, UINT32_MAX - 6);
  assert(wrap.sample(true, UINT32_MAX - 1));
  wrap.sample(false, 2);
  wrap.sample(false, 7);
  wrap.sample(true, 33);
  assert(wrap.sample(true, 38));  // exactly 40 ms since firing
  assert(pointerDuty(-500) == pointerDuty(-150));
  assert(pointerDuty(150) == pointerDuty(500));
  assert(pointerDuty(0) == 1229);

  Registry drivers;
  Recorder button("button"), other("button"), led("led"), missing("display");
  Recorder invalid("bad,id"), tooLong("123456789012345678901234567890123");
  missing.connected = false;
  assert(drivers.add(button) && drivers.add(led));
  assert(!drivers.add(other) && !drivers.add(invalid) && !drivers.add(tooLong));
  assert(other.starts == 0 && invalid.starts == 0 && tooLong.starts == 0);
  assert(!drivers.add(missing) && !drivers.has("display"));
  assert(std::string(drivers.capabilities()) == "button,led");
  drivers.tick(39);
  assert(led.last == 39 && !missing.last);
  Mock mock;
  Client bot(mock);
  assert(bot.setCapabilities(drivers.capabilities()));
  assert(bot.send("hello", 40));
  assert(mock.json.find("\"capabilities\":[\"button\",\"led\"]") != std::string::npos);
  drivers.observe(bot, 41);
  drivers.observe(bot, 42);
  assert(button.changes == 1 && led.seen == State::Accepted);
  assert(bot.send("again", 50));
  drivers.observe(bot, 51);
  assert(button.changes == 2);  // same status, new ID
  drivers.notify(State::Replied, "just text", 90);
  assert(led.message == "just text" && missing.changes == 0);

  assert(panel::preview("Hi\n\xC3\xA9") == "HI ?");
  assert(panel::preview(std::string(148, 'x')) == std::string(144, 'X') + "...");
  uint8_t row[128];
  panel::raster("A", 0, row);
  assert(row[0] == 0 && row[1] == 126 && row[3] == 9 && row[127] == 0);
  panel::raster("A", 21, row);
  for (auto x : row) assert(x == 0);
  assert(panel::glyph('?') == panel::glyph('~'));
  std::cout << "Plugin, event, display and press tests passed.\n";
}
