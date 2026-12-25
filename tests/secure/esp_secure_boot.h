// SPDX-License-Identifier: MIT
#pragma once
namespace fake { bool secureBoot = true; }
inline bool esp_secure_boot_enabled() { return fake::secureBoot; }
