#!/usr/bin/env python3
"""Apply triple-boot (dedicated 'macos' partition preference) and v1.0.1 link fix."""
import sys
from pathlib import Path

device = Path(sys.argv[1]).resolve()

# 1. ShengUfs/RootLayout.h: prefer GPT partition "macos" over "userdata"
rl_path = device / "drivers/ShengUfs/RootLayout.h"
rl = rl_path.read_text(encoding="utf-8")
old_rl = """  static const char wanted[] = "userdata";
  bool found = false;
  for (uint32_t index = 0; index < count; index++) {
    const uint8_t *entry = gScratch + index * 128;
    if (!rootEntryUsed (entry)) continue;
    uint64_t entryFirst = le64 (entry + 32), entryLast = le64 (entry + 40);
    if (entryFirst < first || entryLast < entryFirst || entryLast > last) {
      *why = "GPT partition bounds";
      return false;
    }
    for (uint32_t prior = 0; prior < index; ++prior) {
      const uint8_t *other = gScratch + prior * 128;
      if (rootEntryUsed (other) && entryFirst <= le64 (other + 40) && le64 (other + 32) <= entryLast) {
        *why = "GPT partition overlap";
        return false;
      }
    }
    bool match = true;
    for (unsigned c = 0; c < sizeof (wanted); c++) {
      if (entry[56 + 2 * c] != static_cast<uint8_t> (wanted[c]) || entry[57 + 2 * c] != 0) {
        match = false;
        break;
      }
    }
    if (match) {
      if (found) {
        *why = "duplicate userdata partition";
        return false;
      }
      layout->userdataFirst = le64 (entry + 32);
      layout->userdataLast = le64 (entry + 40);
      found = true;
    }
  }
  if (!found || layout->userdataLast < layout->userdataFirst) {"""

new_rl = """  static const char wanted[] = "userdata";
  static const char wantedMacos[] = "macos";
  bool found = false, foundMacos = false;
  uint64_t macosFirst = 0, macosLast = 0;
  for (uint32_t index = 0; index < count; index++) {
    const uint8_t *entry = gScratch + index * 128;
    if (!rootEntryUsed (entry)) continue;
    uint64_t entryFirst = le64 (entry + 32), entryLast = le64 (entry + 40);
    if (entryFirst < first || entryLast < entryFirst || entryLast > last) {
      *why = "GPT partition bounds";
      return false;
    }
    for (uint32_t prior = 0; prior < index; ++prior) {
      const uint8_t *other = gScratch + prior * 128;
      if (rootEntryUsed (other) && entryFirst <= le64 (other + 40) && le64 (other + 32) <= entryLast) {
        *why = "GPT partition overlap";
        return false;
      }
    }
    bool match = true;
    for (unsigned c = 0; c < sizeof (wanted); c++) {
      if (entry[56 + 2 * c] != static_cast<uint8_t> (wanted[c]) || entry[57 + 2 * c] != 0) {
        match = false;
        break;
      }
    }
    if (match) {
      if (found) {
        *why = "duplicate userdata partition";
        return false;
      }
      layout->userdataFirst = le64 (entry + 32);
      layout->userdataLast = le64 (entry + 40);
      found = true;
    }
    bool matchMacos = true;
    for (unsigned c = 0; c < sizeof (wantedMacos); c++) {
      if (entry[56 + 2 * c] != static_cast<uint8_t> (wantedMacos[c]) || entry[57 + 2 * c] != 0) {
        matchMacos = false;
        break;
      }
    }
    if (matchMacos) {
      if (foundMacos) {
        *why = "duplicate macos partition";
        return false;
      }
      macosFirst = le64 (entry + 32);
      macosLast = le64 (entry + 40);
      foundMacos = true;
    }
  }
  if (foundMacos) {
    layout->userdataFirst = macosFirst;
    layout->userdataLast = macosLast;
    found = true;
  }
  if (!found || layout->userdataLast < layout->userdataFirst) {"""

if "wantedMacos" not in rl:
    assert old_rl in rl, "RootLayout.h anchor not found"
    rl_path.write_text(rl.replace(old_rl, new_rl, 1), encoding="utf-8")
    print("[PATCH] ShengUfs/RootLayout.h patched for dedicated macos partition", flush=True)

# 2. ShengDisplayStandby.cpp: export sheng_display_standby_mmio_ready for GopFramebuffer arm64e static link
sd_path = device / "package/ShengDisplayStandby.cpp"
sd = sd_path.read_text(encoding="utf-8")
old_sd = """extern "C" bool sheng_display_standby_wait_awake(void) {
    if (__builtin_expect(__atomic_load_n(&gStandbyWaitNeeded, __ATOMIC_ACQUIRE) == 0u, 1)) return true;
    return standbyWaitAwakeSlow();
}"""
new_sd = old_sd + """

extern "C" bool sheng_display_standby_mmio_ready(void) {
    if (__builtin_expect(__atomic_load_n(&gStandbyWaitNeeded, __ATOMIC_ACQUIRE) == 0u, 1)) return true;
    StandbyState *st = __atomic_load_n(&gState, __ATOMIC_ACQUIRE);
    if (!st) return true;
    return __atomic_load_n(&st->state, __ATOMIC_ACQUIRE) == SHENG_DISP_STATE_AWAKE &&
           !__atomic_load_n(&st->clocksGated, __ATOMIC_ACQUIRE);
}"""
if "sheng_display_standby_mmio_ready" not in sd:
    assert old_sd in sd, "ShengDisplayStandby.cpp anchor not found"
    sd_path.write_text(sd.replace(old_sd, new_sd, 1), encoding="utf-8")
    print("[PATCH] package/ShengDisplayStandby.cpp patched with sheng_display_standby_mmio_ready", flush=True)
