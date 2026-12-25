// SPDX-License-Identifier: MIT
#include "BotLinkESP32.h"
#include <Arduino.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <WiFi.h>
#include <esp_random.h>
#include <cstring>

namespace botlink {
void Esp32Https::randomBytes(uint8_t out[16]) { esp_fill_random(out, 16); }

Response Esp32Https::post(const std::string& path, const char* type,
                          const std::string& body) {
  return request(path, type, body);
}

Response Esp32Https::get(const std::string& path) {
  return request(path, nullptr, "");
}

Response Esp32Https::request(const std::string& path, const char* type,
                             const std::string& body) {
  if (!endpoint_ || std::strncmp(endpoint_, "https://", 8) != 0 ||
      !endpoint_[8] || std::strpbrk(endpoint_, "\r\n \t#@") ||
      !token_ || !*token_ || std::strpbrk(token_, "\r\n \t") ||
      !ca_ || !*ca_ || WiFi.status() != WL_CONNECTED) return {0, ""};

  WiFiClientSecure tls;
  tls.setCACert(ca_);
  tls.setHandshakeTimeout(8);  // seconds
  HTTPClient http;
  http.setConnectTimeout(8000);
  http.setTimeout(8000);
  http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
  http.setReuse(false);
  if (!http.begin(tls, String(endpoint_) + path.c_str())) return {0, ""};
  const char* watch[] = {"Content-Type"};
  http.collectHeaders(watch, 1);
  http.addHeader("Authorization", String("Bearer ") + token_);
  if (type && !path.empty() && !capabilities_.empty() &&
      capabilities_.size() <= 128 && capabilities_.find_first_not_of(
          "abcdefghijklmnopqrstuvwxyz0123456789_-,") == std::string::npos)
    http.addHeader("X-BotLink-Capabilities", capabilities_.c_str());
  if (type) http.addHeader("Content-Type", type);
  // Direct webhook response bodies are never an assistant reply.
  int code = type ? http.POST(String(body.c_str())) : http.GET();
  std::string reply;
  if (!type && code == 200) {
    String mime = http.header("Content-Type");
    int sep = mime.indexOf(';');
    if (sep >= 0) mime.remove(sep);
    mime.trim();
    int bytes = mime.equalsIgnoreCase("text/plain") ? http.getSize() : 0;
    // Require a bounded Content-Length. Leave malformed 200 responses empty
    // so the core reports a protocol error instead of accepting partial text.
    auto* stream = http.getStreamPtr();
    if (stream && bytes > 0 && bytes <= static_cast<int>(MaxReply)) {
      reply.resize(bytes);
      // TLS may deliver HTTP headers and the body in separate records.
      // A secure read with no currently available bytes can return -1.
      size_t offset = 0;
      const uint32_t start = millis();
      while (offset < reply.size() && millis() - start < 8000) {
        const int available = stream->available();
        if (available > 0) {
          const size_t remaining = reply.size() - offset;
          const int n = stream->read(reinterpret_cast<uint8_t*>(&reply[offset]),
                                     remaining < size_t(available) ? remaining : size_t(available));
          if (n <= 0) break;
          offset += static_cast<size_t>(n);
        } else if (!stream->connected()) break;
        else delay(2);
      }
      if (offset != reply.size()) reply.clear();
    }
  }
  http.end();
  return {code, reply};
}
}  // namespace botlink
