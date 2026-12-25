// SPDX-License-Identifier: MIT
#pragma once
#include <cstdint>
#include <string>

namespace botlink {
namespace plugins {
namespace panel {
// The first of eight pages carries the state. Seven pages remain for the preview.
constexpr unsigned Width = 21, Cells = 7 * Width;

inline std::string preview(const std::string& text) {
  std::string out;
  out.reserve(Cells);
  for (unsigned char c : text) {
    if ((c & 0xc0) == 0x80) continue;  // continuation of one UTF-8 character
    if (out.size() == Cells) {
      out.replace(Cells - 3, 3, "...");
      break;
    }
    if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
    if (c < ' ') c = ' ';
    if (c > '~') c = '?';
    out += static_cast<char>(c);
  }
  return out;
}

// Project-drawn five-bit rows, top to bottom. Unsupported symbols use '?'.
inline const uint8_t* glyph(char c) {
  static const char keys[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,!?-+:/%'=()";
  static const uint8_t rows[][7] = {
    {14,17,17,31,17,17,17}, {30,17,17,30,17,17,30}, {15,16,16,16,16,16,15},
    {30,17,17,17,17,17,30}, {31,16,16,30,16,16,31}, {31,16,16,30,16,16,16},
    {15,16,16,23,17,17,15}, {17,17,17,31,17,17,17}, {14,4,4,4,4,4,14},
    {7,2,2,2,2,18,12}, {17,18,20,24,20,18,17}, {16,16,16,16,16,16,31},
    {17,27,21,21,17,17,17}, {17,25,25,21,19,19,17}, {14,17,17,17,17,17,14},
    {30,17,17,30,16,16,16}, {14,17,17,17,21,18,13}, {30,17,17,30,20,18,17},
    {15,16,16,14,1,1,30}, {31,4,4,4,4,4,4}, {17,17,17,17,17,17,14},
    {17,17,17,17,10,10,4}, {17,17,17,21,21,27,17}, {17,17,10,4,10,17,17},
    {17,17,10,4,4,4,4}, {31,1,2,4,8,16,31},
    {14,17,19,21,25,17,14}, {4,12,4,4,4,4,14}, {14,17,1,2,4,8,31},
    {30,1,1,14,1,1,30}, {2,6,10,18,31,2,2}, {31,16,16,30,1,1,30},
    {14,16,16,30,17,17,14}, {31,1,2,4,8,8,8}, {14,17,17,14,17,17,14},
    {14,17,17,15,1,1,14}, {0}, {0,0,0,0,0,6,6}, {0,0,0,0,6,4,8},
    {4,4,4,4,4,0,4}, {14,17,1,2,4,0,4}, {0,0,0,14,0,0,0}, {0,0,4,14,4,0,0},
    {0,4,4,0,4,4,0}, {1,1,2,4,8,16,16}, {25,25,2,4,8,19,19}, {4,4,8,0,0,0,0},
    {0,0,14,0,14,0,0}, {2,4,8,8,8,4,2}, {8,4,2,2,2,4,8}
  };
  static_assert(sizeof(keys) - 1 == sizeof(rows) / sizeof(rows[0]), "Font key mismatch");
  for (unsigned i = 0; i < sizeof(keys) - 1; ++i) if (keys[i] == c) return rows[i];
  return rows[40];  // '?'
}

inline void raster(const std::string& text, unsigned first, uint8_t (&pixels)[128]) {
  for (auto& column : pixels) column = 0;
  for (unsigned n = 0; n < Width && first + n < text.size(); ++n) {
    const auto* row = glyph(text[first + n]);
    for (unsigned y = 0; y < 7; ++y)
      for (unsigned x = 0; x < 5; ++x)
        if (row[y] & (16u >> x)) pixels[1 + n * 6 + x] |= 1u << y;
  }
}
}  // namespace panel
}  // namespace plugins
}  // namespace botlink
