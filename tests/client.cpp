// SPDX-License-Identifier: MIT
#include "BotLink.h"
#include <cassert>
#include <iostream>
#include <vector>

using namespace botlink;

struct Fake : Connection {
  int posts = 0, polls = 0, acknowledgement = 202;
  std::string path, type, payload;
  Response result = {202, ""};
  void randomBytes(uint8_t out[16]) override {
    for (int i = 0; i < 16; ++i) out[i] = static_cast<uint8_t>(i * 17);
  }
  Response post(const std::string& p, const char* contentType, const std::string& data) override {
    ++posts;
    path = p;
    type = contentType;
    payload = data;
    return {acknowledgement, "never a reply"};
  }
  Response get(const std::string& p) override {
    assert(p == path);
    ++polls;
    return result;
  }
};

void direct() {
  Fake http;
  http.acknowledgement = 200;
  Client bot(http);
  assert(bot.state() == State::Idle);
  assert(bot.send("Olá \"robot\"\\\n\t!", 100));
  assert(http.path.empty() && http.type == "application/json");
  assert(http.payload == R"({"request_id":"00112233445566778899aabbccddeeff","text":"Olá \"robot\"\\\u000a\u0009!"})");
  assert(bot.state() == State::Accepted && bot.reply().empty());
  bot.tick(200000);
  assert(http.polls == 0);
  for (int status : {0, -1, 202, 302, 401, 429, 503}) {
    http.acknowledgement = status;
    assert(!bot.send("hello", 10));
    assert(bot.state() == State::Failed && bot.status() == status);
    bot.tick(20000);
  }
  assert(http.posts == 8 && http.polls == 0);
}

void relay() {
  Fake http;
  Client bot(http, Mode::Relay);
  std::vector<State> states;
  bot.onChange([&](const Client& c) { states.push_back(c.state()); });
  assert(bot.send("How are you?", 0));
  assert(http.path == "/v1/jobs/00112233445566778899aabbccddeeff");
  assert(http.payload == "How are you?" && http.type == "text/plain; charset=utf-8");
  assert(!bot.send("busy", 500));
  bot.tick(1499);
  assert(!http.polls);
  bot.tick(1500);
  assert(http.polls == 1 && http.posts == 1 && bot.busy());
  http.result = {200, "Hi!"};
  bot.tick(3999);
  assert(http.polls == 1);
  bot.tick(4000);
  assert(bot.reply() == "Hi!" && !bot.busy());
  assert((states == std::vector<State>{State::Sending, State::Waiting, State::Replied}));
  assert(bot.send(bot.reply(), 5000));
  assert(http.payload == "Hi!" && bot.reply().empty());
  bot.cancel();
  bot.tick(99999);
  assert(bot.state() == State::Cancelled && http.polls == 2);
}

void polling() {
  Fake http;
  Client bot(http, Mode::Relay, 10000);
  uint32_t start = UINT32_MAX - 1000;
  assert(bot.send("hello", start));
  http.result = {429, ""};
  bot.tick(start + 1500);
  bot.tick(start + 4499);
  assert(http.polls == 1 && bot.busy());
  http.result = {-1, ""};
  bot.tick(start + 4500);
  assert(http.polls == 2);
  bot.tick(start + 10000);
  assert(bot.state() == State::TimedOut && http.posts == 1 && http.polls == 2);
  for (int status : {401, 404, 502, 302}) {
    assert(bot.send("hi", 0));
    http.result = {status, "secret upstream error"};
    bot.tick(1500);
    assert(bot.state() == State::Failed && bot.reply().empty());
  }
}

void boundary() {
  Fake http;
  Client bot(http, Mode::Relay);
  const std::vector<std::string> bad = {
    "", std::string("a\0b", 3), "\x80", "\xc0\x80", "\xed\xa0\x80",
    "\xe0\x9f\x80", "\xf4\x90\x80\x80", "\xf0\x9f", "\xff"
  };
  for (auto& data : bad) {
    assert(!bot.send(data, 0));
    assert(bot.state() == State::InvalidInput);
  }
  assert(!bot.send(std::string(1025, 'a'), 0) && !http.posts);
  assert(bot.send(std::string(1024, 'a'), 0));
  http.result = {200, std::string(2048, 'b')};
  bot.tick(2000);
  assert(bot.reply().size() == 2048);
  for (auto& data : bad) {
    assert(bot.send("Unicode \xf0\x9f\x8c\x8d", 0));
    http.result = {200, data};
    bot.tick(1500);
    assert(bot.state() == State::Failed && bot.reply().empty());
  }
  assert(bot.send("hi", 0));
  http.result = {200, std::string(2049, 'x')};
  bot.tick(1500);
  assert(bot.state() == State::Failed);
}

void delayed() {
  Fake http;
  Client bot(http, Mode::Relay);
  assert(bot.send("fact", 0));
  std::string id = bot.id();
  assert(!bot.resume(id, 1));
  bot.tick(120000);
  assert(bot.state() == State::TimedOut);
  assert(!bot.resume("bad", 125000));
  http.result = {200, "Answer after approval"};
  assert(bot.resume(id, 125000));
  assert(bot.state() == State::Replied && bot.reply() == "Answer after approval");
  assert(http.posts == 1 && http.polls == 1);
  http.result = {502, ""};
  assert(bot.resume(id, 126000));
  assert(bot.state() == State::Failed && bot.reply().empty());
  http.result = {202, ""};
  assert(bot.resume(id, 127000));
  bot.cancel();
  http.result = {200, "ready"};
  Client afterReset(http, Mode::Relay);
  assert(afterReset.resume(id, 128000));
  assert(afterReset.reply() == "ready" && http.posts == 1);
  Client direct(http);
  assert(!direct.resume(id, 130000));
}

void capsAndRateLimit() {
  Fake http;
  http.acknowledgement = 200;
  Client bot(http);
  assert(bot.setCapabilities("button,led"));
  assert(!bot.setCapabilities(",button") && !bot.setCapabilities("led,,button"));
  assert(!bot.setCapabilities("led\ninvalid"));
  assert(!bot.setCapabilities(std::string(129, 'a')));
  assert(bot.send("hello", 0));
  assert(http.payload.find(R"("capabilities":["button","led"])") != std::string::npos);
  for (int i = 1; i < 200; i++) assert(bot.send("q", i));
  assert(!bot.send("q", 3599999) && bot.status() == 429 && http.posts == 200);
  assert(bot.send("q", 3600000) && http.posts == 201);
}

int main() {
  delayed();
  capsAndRateLimit();
  direct();
  relay();
  polling();
  boundary();
  std::cout << "C++ passed: direct, relay, polling, late replies, capabilities, rate limits and input bounds\n";
}
