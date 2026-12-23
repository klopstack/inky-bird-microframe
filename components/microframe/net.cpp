/* net.cpp — see net.h. AGPL-3.0-or-later; original work. */
#include "net.h"

#include <cstdio>
#include <cstring>
#include "esp_http_client.h"
#include "esphome/components/json/json_util.h"
#include "esphome/core/hal.h"
#include "esphome/core/helpers.h"
#include "esphome/core/log.h"

#include "ring.h"

using namespace esphome;

static const char *const TAG = "microframe.net";
static const uint32_t DOWNLOAD_TIMEOUT_MS = 90000;

/* One GET with an explicit body length. */
class Request {
 public:
    ~Request()
    {
        if (client_) esp_http_client_cleanup(client_);
    }
    /* Returns the body length, or -1. Retries only the connection: the first
     * .local lookup after joining Wi-Fi can go unanswered. */
    int64_t open(const std::string &url, int timeout_ms)
    {
        esp_http_client_config_t config = {};
        config.url = url.c_str();
        config.timeout_ms = timeout_ms;
        config.disable_auto_redirect = true;
        client_ = esp_http_client_init(&config);
        if (!client_) return -1;
        esp_err_t err = ESP_FAIL;
        for (int i = 0; i < 3 && err != ESP_OK; i++) {
            if (i) delay(1000);
            err = esp_http_client_open(client_, 0);
        }
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "Cannot reach the controller: %s", esp_err_to_name(err));
            return -1;
        }
        int64_t length = esp_http_client_fetch_headers(client_);
        int status = esp_http_client_get_status_code(client_);
        if (status != 200 || length <= 0) {
            ESP_LOGE(TAG, "Controller returned status %d, %d bytes", status, (int) length);
            return -1;
        }
        return length;
    }
    int read(uint8_t *buf, size_t len) { return esp_http_client_read(client_, (char *) buf, len); }

 private:
    esp_http_client_handle_t client_{nullptr};
};

static bool parse_sha(const char *hex, uint8_t out[32])
{
    if (!hex || strlen(hex) != 64) return false;
    for (int i = 0; i < 64; i++) {
        char c = hex[i];
        int v = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
        if (v < 0) return false;
        out[i / 2] = (uint8_t)((i & 1) ? (out[i / 2] | v) : (v << 4));
    }
    return true;
}

static bool parse_manifest(const uint8_t *body, size_t len, Manifest *out)
{
    memset(out, 0, sizeof *out);
    JsonDocument doc = json::parse_json(body, len);
    if (doc["schema"].as<int>() != 1) return false;
    if (doc["unchanged"].as<bool>()) {
        out->unchanged = true;
        return true;
    }
    JsonVariant cur = doc["current"];
    out->seq = cur["seq"].as<uint32_t>();
    const char *title = cur["title"].as<const char *>();
    if (title) strncpy(out->title, title, sizeof out->title - 1);
    return out->seq > 0 && cur["bytes"].as<uint32_t>() == FRAME_BYTES &&
           parse_sha(cur["sha256"].as<const char *>(), out->sha);
}

bool net_manifest(const std::string &base, const uint8_t *last, uint32_t drawn_seq, Manifest *out)
{
    char hex[65] = "";
    if (last)
        for (int i = 0; i < 32; i++) snprintf(hex + 2 * i, 3, "%02x", last[i]);
    char mac[MAC_ADDRESS_BUFFER_SIZE];
    get_mac_address_into_buffer(mac);
    std::string url = base + "/v1/micro/manifest?node=mf-" + mac + "&last=" + hex +
                      "&drawn=" + std::to_string(drawn_seq);
    Request http;
    /* The controller packs the plate during this request, hence 30 s. */
    int64_t length = http.open(url, 30000);
    uint8_t body[2048];
    if (length < 0) return false;
    size_t done = 0;
    if (length <= (int64_t) sizeof body) {
        while (done < (size_t) length) {
            int got = http.read(body + done, (size_t) length - done);
            if (got <= 0) break;
            done += got;
        }
    }
    if (done != (size_t) length || !parse_manifest(body, done, out)) {
        ESP_LOGE(TAG, "Manifest is invalid");
        return false;
    }
    return true;
}

bool net_fetch_plate(const std::string &base, const Manifest &manifest, int slot)
{
    /* Erase before connecting: it takes seconds and would stall the transfer. */
    if (!ring_write_begin(slot)) {
        ESP_LOGE(TAG, "Cannot erase flash slot %d", slot);
        return false;
    }
    Request http;
    int64_t length = http.open(base + "/v1/micro/frame/" + std::to_string(manifest.seq), 10000);
    if (length != FRAME_BYTES) {
        if (length >= 0) ESP_LOGE(TAG, "Plate has the wrong size");
        return false;
    }
    static uint8_t buf[4096];
    size_t done = 0;
    const uint32_t t0 = millis();
    while (done < FRAME_BYTES && millis() - t0 < DOWNLOAD_TIMEOUT_MS) {
        int got = http.read(buf, std::min(sizeof buf, (size_t) FRAME_BYTES - done));
        if (got <= 0 || !ring_write(slot, done, buf, got)) break;
        done += got;
    }
    if (done != FRAME_BYTES) {
        ESP_LOGE(TAG, "Plate stopped at %u of %u bytes", (unsigned) done, (unsigned) FRAME_BYTES);
        return false;
    }
    ESP_LOGI(TAG, "Plate downloaded in %u ms", (unsigned) (millis() - t0));
    return ring_commit(slot, manifest.sha, manifest.title);
}
