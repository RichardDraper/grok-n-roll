// SPDX-License-Identifier: MIT
// Single-process fake of the small subset of Preferences used by SecureStore.
#pragma once
#include <cassert>
#include <cstring>
#include <map>
#include <string>
#include <vector>

namespace fake {
std::map<std::string, std::vector<unsigned char>> slots;
unsigned attempts = 0;
bool failOpen = false, failWrite = false, failErase = false;
}

class Preferences {
 public:
  bool begin(const char* group, bool readOnly) {
    ++fake::attempts;
    assert(std::strlen(group) <= 15);
    readOnly_ = readOnly;
    return !fake::failOpen;
  }
  size_t getBytesLength(const char* key) const {
    const auto it = fake::slots.find(key);
    return it == fake::slots.end() ? 0 : it->second.size();
  }
  size_t getBytes(const char* key, void* dst, size_t len) const {
    if (getBytesLength(key) != len) return 0;
    std::memcpy(dst, fake::slots.at(key).data(), len);
    return len;
  }
  size_t putBytes(const char* key, const void* data, size_t len) {
    assert(!readOnly_ && std::strlen(key) <= 15);
    if (fake::failWrite) return 0;
    const auto* ptr = static_cast<const unsigned char*>(data);
    fake::slots[key].assign(ptr, ptr + len);
    return len;
  }
  bool clear() {
    assert(!readOnly_);
    if (fake::failErase) return false;
    fake::slots.clear();
    return true;
  }
  void end() {}
 private:
  bool readOnly_ = true;
};
