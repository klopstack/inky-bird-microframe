/* net.h — the controller's /v1/micro routes. Blocking; call from the worker
 * task with Wi-Fi connected. AGPL-3.0-or-later. */
#pragma once

#include <cstdint>
#include <string>

struct Manifest {
    bool     unchanged;
    uint32_t seq;
    uint8_t  sha[32];
    char     title[64];
};

/* `base` is http://host:port. `last` is the checksum of the plate on the panel,
 * nullptr if unknown. `drawn_seq` is the last offer drawn, 0 if none. */
bool net_manifest(const std::string &base, const uint8_t *last, uint32_t drawn_seq, Manifest *out);
/* Download into a ring slot and verify it. */
bool net_fetch_plate(const std::string &base, const Manifest &manifest, int slot);
