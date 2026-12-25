// SPDX-License-Identifier: MIT
#pragma once
#include <Arduino.h>
#include <Preferences.h>
#include <esp_flash_encrypt.h>
#include <esp_secure_boot.h>
#include <mbedtls/platform_util.h>

namespace botlink {
struct Settings {
  char name[33], password[65], endpoint[1025], token[513], ca[4097];
  bool valid() const {
    return name[0] && !name[32] && password[0] && !password[64] &&
        !endpoint[1024] && !strncmp(endpoint, "https://", 8) &&
        endpoint[8] && !strpbrk(endpoint, "\r\n \t@#\\") &&
        !token[512] && *token && !strpbrk(token, "\r\n \t") &&
        !ca[4096] && strstr(ca, "-----BEGIN CERTIFICATE-----") &&
        !strstr(ca, "PRIVATE KEY");
  }
  void clear() { mbedtls_platform_zeroize(this, sizeof(*this)); }
};

// Never persist on an ordinary Arduino build. IDF owns default NVS initialisation
// and the hardware keys. Using distinct slots prevents sending a webhook key to
// a relay or a device token to a direct routine.
class SecureStore {
 public:
  static bool available() {
#if defined(CONFIG_NVS_ENCRYPTION) && CONFIG_NVS_ENCRYPTION && \
    defined(CONFIG_SECURE_BOOT) && CONFIG_SECURE_BOOT && \
    defined(CONFIG_SECURE_FLASH_ENC_ENABLED) && CONFIG_SECURE_FLASH_ENC_ENABLED
    return esp_secure_boot_enabled() && esp_flash_encryption_enabled() &&
           esp_get_flash_encryption_mode() == ESP_FLASH_ENC_MODE_RELEASE;
#else
    return false;
#endif
  }
  static bool read(bool direct, Settings& settings) {
    if (!available()) return false;
    Preferences store;
    if (!store.begin("gnr-credentials", true)) return false;
    const char* key = direct ? "direct-v1" : "relay-v1";
    bool valid = store.getBytesLength(key) == sizeof(settings) &&
        store.getBytes(key, &settings, sizeof(settings)) == sizeof(settings) &&
        settings.valid();
    store.end();
    if (!valid) settings.clear();
    return valid;
  }
  static bool write(bool direct, const Settings& settings) {
    if (!available() || !settings.valid()) return false;
    Preferences store;
    if (!store.begin("gnr-credentials", false)) return false;
    bool ok = store.putBytes(direct ? "direct-v1" : "relay-v1", &settings,
                             sizeof(settings)) == sizeof(settings);
    store.end();
    return ok;
  }
  static bool forget() {
    if (!available()) return false;
    Preferences store;
    if (!store.begin("gnr-credentials", false)) return false;
    bool ok = store.clear();
    store.end();
    return ok;
  }
};
} // namespace botlink
