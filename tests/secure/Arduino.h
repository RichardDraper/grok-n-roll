// SPDX-License-Identifier: MIT
// Host test includes only. Never put this directory on a firmware include path.
#pragma once
#include <cstddef>
#include <cstring>
#if defined(TEST_SECURE_BUILD) && TEST_SECURE_BUILD
#define CONFIG_NVS_ENCRYPTION 1
#define CONFIG_SECURE_BOOT 1
#define CONFIG_SECURE_FLASH_ENC_ENABLED 1
#endif
