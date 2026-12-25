// SPDX-License-Identifier: MIT
#pragma once
#include <cstdint>
#include <functional>
#include <string>

namespace botlink {
constexpr std::size_t MaxQuestion = 1024, MaxReply = 2048;
enum class Mode { Direct, Relay };
enum class State {
  Idle, Sending, Accepted, Waiting, Replied, InvalidInput, Failed, TimedOut, Cancelled
};
const char* label(State state);

struct Response {
  int status;  // HTTP status, zero or negative for local/connection errors.
  std::string body;
};

// Implement this interface to port the framework or to run it offline.
// The connection owns its base URL and credentials. Only GET needs a body back.
class Connection {
 public:
  virtual ~Connection() = default;
  // Capability labels are informational, never permissions.
  virtual void capabilities(const std::string&) {}
  virtual void randomBytes(uint8_t out[16]) = 0;
  virtual Response post(const std::string& path, const char* type,
                        const std::string& body) = 0;
  virtual Response get(const std::string& path) = 0;
};

class Client {
 public:
  using Listener = std::function<void(const Client&)>;
  explicit Client(Connection& connection, Mode mode = Mode::Direct,
                  uint32_t timeoutMs = 120000);
  void onChange(Listener listener) { listener_ = listener; }
  // One job at a time. A busy client refuses new input without changing state.
  // Returns true when the POST was acknowledged. Do not auto-resend on failure.
  bool send(const std::string& question, uint32_t nowMs);
  // A resume does a GET only. Only the configured relay/device can retrieve it.
  bool resume(const std::string& requestId, uint32_t nowMs);
  bool setCapabilities(const std::string& csv);
  const std::string& capabilities() const { return capabilities_; }
  Mode mode() const { return mode_; }
  void tick(uint32_t nowMs); // At most one synchronous poll per call.
  void cancel();             // Stops local polling only.
  bool busy() const { return state_ == State::Sending || state_ == State::Waiting; }
  State state() const { return state_; }
  int status() const { return status_; }
  const std::string& id() const { return id_; }
  const std::string& reply() const { return reply_; }

 private:
  void change(State state);
  Connection& connection_;
  Mode mode_;
  uint32_t timeout_, started_ = 0, lastPoll_ = 0, delay_ = 0;
  // Per-boot guard for one direct routine. The provider enforces account totals.
  uint32_t directStarts_[200] = {};
  unsigned directHead_ = 0, directSize_ = 0;
  Listener listener_;
  State state_ = State::Idle;
  int status_ = 0;
  std::string id_, reply_, capabilities_;
};
}  // namespace botlink
