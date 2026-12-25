// SPDX-License-Identifier: MIT
#pragma once
#include "BotLink.h"

namespace botlink {
// Pass the full routine URL (Direct) or bare HTTPS origin (Relay).
// The PEM and credentials must remain valid for the connection's lifetime.
class Esp32Https final : public Connection {
 public:
  Esp32Https(const char* endpoint, const char* token, const char* caPem)
      : endpoint_(endpoint), token_(token), ca_(caPem) {}
  void capabilities(const std::string& csv) override { capabilities_ = csv; }
  void randomBytes(uint8_t out[16]) override;
  Response post(const std::string& path, const char* type,
                const std::string& body) override;
  Response get(const std::string& path) override;

 private:
  Response request(const std::string& path, const char* type, const std::string& body);
  std::string capabilities_;
  const char *endpoint_, *token_, *ca_;
};
}  // namespace botlink
