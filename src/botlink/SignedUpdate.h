// SPDX-License-Identifier: MIT
// Optional USB update channel for trusted builds. No keys or listeners by default.
// Uses ESP-IDF's inactive OTA slot, Mbed TLS signature checks and a compile-time
// build floor. This complements, and cannot replace, chip-enforced secure boot.
#pragma once
#include <esp_ota_ops.h>
#include <mbedtls/pk.h>
#include <mbedtls/sha256.h>

namespace botlink {
namespace update {
inline uint32_t number(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
inline bool labelIs(const uint8_t* value, size_t width, const char* expected) {
  const size_t size = strlen(expected);
  if (size >= width || memcmp(value, expected, size)) return false;
  for (size_t i = size; i < width; ++i) if (value[i]) return false;
  return true;
}
inline bool trusted(const uint8_t* header, const uint8_t* signature, size_t length) {
  uint8_t digest[32];
  mbedtls_pk_context key;
  mbedtls_pk_init(&key);
  const bool valid = mbedtls_sha256(header, 84, digest, 0) == 0 &&
      mbedtls_pk_parse_public_key(&key, reinterpret_cast<const unsigned char*>(GNR_PUBLIC_KEY),
                                  strlen(GNR_PUBLIC_KEY) + 1) == 0 &&
      mbedtls_pk_can_do(&key, MBEDTLS_PK_ECDSA) &&
      mbedtls_pk_get_bitlen(&key) == 256 &&
      mbedtls_pk_verify(&key, MBEDTLS_MD_SHA256, digest, sizeof(digest),
                         signature, length) == 0;
  mbedtls_pk_free(&key);
  return valid;
}
} // namespace update

inline bool receiveUpdate() {
  using namespace update;
  uint8_t header[84], signature[80], n;
  if (Serial.readBytes(header, sizeof(header)) != sizeof(header) ||
      memcmp(header, "GNR1", 4) ||
      !labelIs(header + 4, 16, CONFIG_IDF_TARGET) ||
      !labelIs(header + 20, 24, GNR_APP_ID) ||
      number(header + 44) <= GNR_BUILD ||
      Serial.readBytes(&n, 1) != 1 || n < 8 || n > sizeof(signature) ||
      Serial.readBytes(signature, n) != n || !trusted(header, signature, n)) return false;
  const esp_partition_t* target = esp_ota_get_next_update_partition(nullptr);
  uint32_t left = number(header + 48);
  if (!target || !left || left > target->size) return false;
  esp_ota_handle_t handle;
  if (esp_ota_begin(target, left, &handle) != ESP_OK) return false;
  mbedtls_sha256_context ctx;
  mbedtls_sha256_init(&ctx);
  uint8_t buffer[1024], digest[32];
  bool ok = mbedtls_sha256_starts(&ctx, 0) == 0;
  while (ok && left) {
    const size_t bytes = left > sizeof(buffer) ? sizeof(buffer) : left;
    Serial.println("GNR block");
    ok = Serial.readBytes(buffer, bytes) == bytes &&
         mbedtls_sha256_update(&ctx, buffer, bytes) == 0 &&
         esp_ota_write(handle, buffer, bytes) == ESP_OK;
    left -= bytes;
  }
  ok = ok && mbedtls_sha256_finish(&ctx, digest) == 0 && !memcmp(header + 52, digest, 32);
  mbedtls_sha256_free(&ctx);
  if (!ok) { esp_ota_abort(handle); return false; }
  return esp_ota_end(handle) == ESP_OK && esp_ota_set_boot_partition(target) == ESP_OK;
}
} // namespace botlink
