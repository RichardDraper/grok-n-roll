// SPDX-License-Identifier: MIT
#pragma once
#include <BotLink.h>

namespace botlink {
namespace plugins {

// Inputs are polled. Outputs see local state changes. Nothing interprets reply
// text as instructions or pin numbers. Plugin instances must outlive Registry.
struct Plugin {
  virtual ~Plugin() = default;
  virtual const char* id() const = 0;
  virtual bool begin() = 0;
  virtual void tick(uint32_t) {}
  virtual void changed(State, const std::string&, uint32_t) {}
};

class Registry {
 public:
  bool add(Plugin& plugin) {
    if (used_ == Capacity || !plugin.id()) return false;
    std::string name = plugin.id();
    if (name.empty() || name.size() > 32 ||
        name.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_-")
                         != std::string::npos || has(name)) return false;
    const std::string next = csv_.empty() ? name : csv_ + "," + name;
    if (next.size() > 128 || !plugin.begin()) return false;
    csv_ = next;
    items_[used_++] = &plugin;
    return true;
  }

  bool has(const std::string& name) const {
    for (unsigned i = 0; i < used_; ++i) if (name == items_[i]->id()) return true;
    return false;
  }
  // Register all drivers before passing this pointer to a session.
  const char* capabilities() const { return csv_.c_str(); }

  void tick(uint32_t now) {
    for (unsigned i = 0; i < used_; ++i) items_[i]->tick(now);
  }

  void notify(State state, const std::string& text, uint32_t now) {
    for (unsigned i = 0; i < used_; ++i) items_[i]->changed(state, text, now);
  }

  // This leaves the USB console's onChange listener intact. A synchronous send
  // can move between two ticks, so track the request ID as well as its state.
  void observe(const Client& client, uint32_t now) {
    if (state_ == client.state() && job_ == client.id()) return;
    state_ = client.state();
    job_ = client.id();
    notify(state_, client.reply(), now);
  }

 private:
  static constexpr unsigned Capacity = 8;
  Plugin* items_[Capacity] = {};
  unsigned used_ = 0;
  State state_ = State::Idle;
  std::string csv_, job_;
};

// The input must first be released for a full debounce interval, even on boot.
// Presses while busy or cooling down are consumed, never queued for later.
class PressGate {
 public:
  explicit PressGate(uint32_t cooldownMs = 5000, uint32_t settleMs = 35)
      : cooldown_(cooldownMs), settle_(settleMs) {}

  bool sample(bool down, uint32_t now) {
    if (cooling_ && now - fired_ >= cooldown_) cooling_ = false;
    if (!started_ || down != last_) {
      started_ = true;
      last_ = down;
      edge_ = now;
      return false;
    }
    if (now - edge_ < settle_) return false;
    if (!down) {
      armed_ = true;
      return false;
    }
    if (!armed_) return false;
    armed_ = false;
    if (cooling_) return false;
    fired_ = now;
    cooling_ = true;
    return true;
  }

 private:
  uint32_t cooldown_, settle_, edge_ = 0, fired_ = 0;
  bool started_ = false, last_ = false, armed_ = false, cooling_ = false;
};

// Scale a small local pointer deflection to a 14-bit duty at 50 Hz.
inline uint32_t pointerDuty(int offsetUs) {
  const int limited = offsetUs < -150 ? -150 : (offsetUs > 150 ? 150 : offsetUs);
  return (static_cast<uint32_t>(1500 + limited) * 16384u + 10000u) / 20000u;
}

}  // namespace plugins
}  // namespace botlink
