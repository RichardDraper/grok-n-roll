// SPDX-License-Identifier: MIT
#pragma once
enum Mode { ESP_FLASH_ENC_MODE_DEVELOPMENT, ESP_FLASH_ENC_MODE_RELEASE };
namespace fake {
bool encrypted = true;
Mode flashMode = ESP_FLASH_ENC_MODE_RELEASE;
}
inline bool esp_flash_encryption_enabled() { return fake::encrypted; }
inline Mode esp_get_flash_encryption_mode() { return fake::flashMode; }
