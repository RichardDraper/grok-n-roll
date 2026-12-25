// SPDX-License-Identifier: MIT
// Tests selection, format and storage gates with fake hardware state.
// No cryptographic implementation, ESP-IDF storage or device is exercised.
#include <botlink/SecureStore.h>
#include <cassert>
#include <iostream>
using namespace botlink;

static void expectDisabled(const Settings& input) {
  const unsigned before = fake::attempts;
  Settings output = {};
  assert(!SecureStore::available());
  assert(!SecureStore::read(true, output));
  assert(!SecureStore::write(true, input));
  assert(!SecureStore::forget());
  assert(fake::attempts == before);
}

int main() {
  // Synthetic placeholders exercise the USB settings container, not TLS.
  const Settings direct = {"Lab", "password-for-test", "https://example.invalid/hook",
                           "test-direct", "-----BEGIN CERTIFICATE-----\nFAKE"};
  assert(direct.valid());
  Settings bad = direct;
  std::strcpy(bad.endpoint, "http://example.invalid");
  assert(!bad.valid());
  bad = direct;
  std::strcpy(bad.token, "broken\r\nheader");
  assert(!bad.valid());
  bad = direct;
  std::memset(bad.name, 'X', sizeof(bad.name));
  assert(!bad.valid());
  bad = direct;
  std::strcat(bad.ca, "\nPRIVATE KEY");
  assert(!bad.valid());
  assert(!SecureStore::write(false, bad));
  assert(fake::attempts == 0);

#if defined(TEST_SECURE_BUILD) && TEST_SECURE_BUILD
  fake::secureBoot = false;
  expectDisabled(direct);
  fake::secureBoot = true;
  fake::encrypted = false;
  expectDisabled(direct);
  fake::encrypted = true;
  fake::flashMode = ESP_FLASH_ENC_MODE_DEVELOPMENT;
  expectDisabled(direct);
  fake::flashMode = ESP_FLASH_ENC_MODE_RELEASE;
  assert(SecureStore::available());

  const Settings relay = {"Lab", "password-for-test", "https://example.invalid",
                          "test-device", "-----BEGIN CERTIFICATE-----\nFAKE"};
  Settings out = {}, zero = {};
  assert(SecureStore::write(true, direct));
  assert(SecureStore::read(true, out) && !std::memcmp(&out, &direct, sizeof(out)));
  assert(!SecureStore::read(false, out) && !std::memcmp(&out, &zero, sizeof(out)));
  assert(SecureStore::write(false, relay));
  assert(SecureStore::read(false, out) && !std::memcmp(&out, &relay, sizeof(out)));
  assert(SecureStore::read(true, out) && !std::memcmp(&out, &direct, sizeof(out)));
  assert(fake::slots.size() == 2);

  // Invalid and truncated slots cannot surface as active credentials.
  fake::slots.at("direct-v1")[0] = 0;
  assert(!SecureStore::read(true, out) && !std::memcmp(&out, &zero, sizeof(out)));
  fake::slots.at("relay-v1").pop_back();
  out = direct;
  assert(!SecureStore::read(false, out) && !std::memcmp(&out, &zero, sizeof(out)));

  fake::failOpen = true;
  assert(!SecureStore::read(true, out) && !SecureStore::write(false, relay));
  assert(!SecureStore::forget());
  fake::failOpen = false;
  fake::failWrite = true;
  assert(!SecureStore::write(true, direct));
  fake::failWrite = false;
  assert(SecureStore::write(true, direct) && SecureStore::write(false, relay));
  fake::failErase = true;
  assert(!SecureStore::forget() && fake::slots.size() == 2);
  fake::failErase = false;
  assert(SecureStore::forget() && fake::slots.empty());
  assert(!SecureStore::read(true, out) && !SecureStore::read(false, out));
  std::cout << "Simulated protected settings gates and per-mode storage passed.\n";
#else
  // Even a device reporting protection must fail closed on the stock build.
  expectDisabled(direct);
  assert(fake::slots.empty());
  std::cout << "Stock settings gate passed. No storage access.\n";
#endif
}
