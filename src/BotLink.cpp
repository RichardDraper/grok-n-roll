// SPDX-License-Identifier: MIT
#include "BotLink.h"

namespace botlink {
namespace {
const char hex[] = "0123456789abcdef";
const char jobs[] = "/v1/jobs/";

// Reject NUL, malformed UTF-8, overlong encodings, surrogates and > U+10FFFF.
bool validText(const std::string& text, std::size_t limit) {
  if (text.empty() || text.size() > limit) return false;
  unsigned left = 0, low = 0x80, high = 0xbf;
  for (unsigned char c : text) {
    if (left) {
      if (c < low || c > high) return false;
      --left;
      low = 0x80;
      high = 0xbf;
    } else if (c >= 0xc2 && c <= 0xf4) {
      left = (c < 0xe0) ? 1 : (c < 0xf0 ? 2 : 3);
      if (c == 0xe0) low = 0xa0;
      if (c == 0xed) high = 0x9f;
      if (c == 0xf0) low = 0x90;
      if (c == 0xf4) high = 0x8f;
    } else if (!c || c >= 0x80) {
      return false;
    }
  }
  return left == 0;
}

std::string quoted(const std::string& text) {
  std::string out = "\"";
  for (unsigned char c : text) {
    if (c < 32) {
      out += "\\u00";
      out += hex[c >> 4];
      out += hex[c & 15];
    } else {
      if (c == '\\' || c == '"') out += '\\';
      out += static_cast<char>(c);
    }
  }
  return out + '"';
}
}  // namespace

const char* label(State state) {
  switch (state) {
    case State::Idle: return "idle";
    case State::Sending: return "sending";
    case State::Accepted: return "accepted";
    case State::Waiting: return "waiting";
    case State::Replied: return "replied";
    case State::InvalidInput: return "invalid input";
    case State::Failed: return "failed";
    case State::TimedOut: return "timed out";
    case State::Cancelled: return "cancelled";
  }
  return "unknown";
}

Client::Client(Connection& connection, Mode mode, uint32_t timeoutMs)
    : connection_(connection), mode_(mode), timeout_(timeoutMs) {}

void Client::change(State next) {
  state_ = next;
  if (listener_) listener_(*this);
}

bool Client::send(const std::string& question, uint32_t nowMs) {
  if (busy()) return false;
  status_ = 0;
  // Copy the question before changing the previous job's fields.
  if (!validText(question, MaxQuestion)) {
    reply_.clear();
    id_.clear();
    change(State::InvalidInput);
    return false;
  }
  const bool direct = mode_ == Mode::Direct;
  if (direct) {
    while (directSize_ && nowMs - directStarts_[directHead_] >= 3600000UL) {
      --directSize_;
      directHead_ = (directHead_ + 1) % 200;
    }
    if (directSize_ == 200) {
      id_.clear();
      reply_.clear();
      status_ = 429;
      change(State::Failed);
      return false;
    }
    directStarts_[(directHead_ + directSize_) % 200] = nowMs;
    ++directSize_;
  }
  std::string body = direct ? quoted(question) : question;
  id_.clear();
  uint8_t bytes[16];
  connection_.randomBytes(bytes);
  for (auto b : bytes) {
    id_ += hex[b >> 4];
    id_ += hex[b & 15];
  }
  if (direct) body = "{\"request_id\":\"" + id_ + "\",\"text\":" + body + "}";
  if (direct && !capabilities_.empty()) {
    body.pop_back();
    body += ",\"capabilities\":[";
    std::size_t start = 0;
    while (true) {
      auto end = capabilities_.find(',', start);
      if (start) body += ',';
      body += quoted(capabilities_.substr(start, end - start));
      if (end == std::string::npos) break;
      start = end + 1;
    }
    body += "]}";
  }
  reply_.clear();
  started_ = lastPoll_ = nowMs;
  delay_ = 1500;
  change(State::Sending);
  status_ = connection_.post(direct ? "" : jobs + id_,
      direct ? "application/json" : "text/plain; charset=utf-8", body).status;
  if (status_ != (direct ? 200 : 202)) {
    change(State::Failed);
    return false;
  }
  change(direct ? State::Accepted : State::Waiting);
  return true;
}

bool Client::setCapabilities(const std::string& csv) {
  if (busy() || csv.size() > 128) return false;
  size_t length = 0;
  for (char c : csv) {
    if (c == ',') {
      if (!length) return false;
      length = 0;
    } else {
      if (!(('a' <= c && c <= 'z') || ('0' <= c && c <= '9') ||
            c == '_' || c == '-') || ++length > 32) return false;
    }
  }
  if (!length && !csv.empty()) return false;
  capabilities_ = csv;
  connection_.capabilities(csv);
  return true;
}

bool Client::resume(const std::string& requestId, uint32_t nowMs) {
  if (mode_ != Mode::Relay || busy() || requestId.size() != 32 ||
      requestId.find_first_not_of(hex) != std::string::npos) return false;
  id_ = requestId;
  reply_.clear();
  status_ = 0;
  started_ = lastPoll_ = nowMs;
  delay_ = 0;
  change(State::Waiting);
  tick(nowMs);
  return true;
}

void Client::tick(uint32_t nowMs) {
  if (state_ != State::Waiting) return;
  // Unsigned elapsed time also works when the board's millis() wraps.
  if (nowMs - started_ >= timeout_) {
    change(State::TimedOut);
    return;
  }
  if (nowMs - lastPoll_ < delay_) return;
  lastPoll_ = nowMs;
  auto result = connection_.get(jobs + id_);
  status_ = result.status;
  if (status_ == 202) {
    delay_ = 2500;
  } else if (status_ <= 0 || status_ == 408 || status_ == 429 ||
             status_ == 503 || status_ == 504) {
    delay_ = delay_ == 0 ? 1500 : (delay_ < 7500 ? delay_ * 2 : 15000);
  } else if (status_ == 200 && validText(result.body, MaxReply)) {
    reply_.swap(result.body);
    change(State::Replied);
  } else {
    change(State::Failed);
  }
}

void Client::cancel() {
  if (state_ == State::Waiting) change(State::Cancelled);
}
}  // namespace botlink
