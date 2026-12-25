// SPDX-License-Identifier: MIT
#pragma once
#include <cstring>
inline void mbedtls_platform_zeroize(void* dest, std::size_t n) {
  std::memset(dest, 0, n);  // Only used to observe clearing in the host test.
}
