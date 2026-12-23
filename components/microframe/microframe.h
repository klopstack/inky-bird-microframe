/* microframe.h — the frame as an ESPHome component (D-031).
 * AGPL-3.0-or-later; original work. */
#pragma once

#include <atomic>
#include <string>
#include "esphome/components/binary_sensor/binary_sensor.h"
#include "esphome/components/deep_sleep/deep_sleep_component.h"
#include "esphome/components/number/number.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "esphome/core/component.h"

#include "net.h"

namespace esphome::microframe {

enum class Action : uint8_t { NONE, POLL, NEWER, OLDER, NEWEST, STRIPES };

/* One cycle. ESPHome's loop drives it; blocking work runs on a worker task. */
enum class Phase : uint8_t {
    IDLE,       /* awake with nothing to do: read buttons, wait, or sleep */
    CONNECT,    /* wait for Wi-Fi */
    FETCH,      /* worker: manifest and download */
    REPORT,     /* let Home Assistant read states and send stay-awake */
    GOODBYE,    /* close the API cleanly before the radio goes off */
    SETTLE,     /* radio just went off; let the 3V3 rail recover */
    DRAW,       /* worker: panel refresh */
};

class Microframe : public Component {
 public:
    void set_controller(const std::string &host, uint16_t port) { base_ = "http://" + host + ":" + std::to_string(port); }
    void set_poll_interval(uint32_t minutes) { default_interval_min_ = minutes; }
    void set_interval_number(number::Number *n) { interval_ = n; }
    void set_stay_awake(binary_sensor::BinarySensor *s) { stay_awake_ = s; }
    void set_deep_sleep(deep_sleep::DeepSleepComponent *d) { deep_sleep_ = d; }
    void set_plate_sensor(text_sensor::TextSensor *s) { plate_ = s; }
    void set_status_sensor(text_sensor::TextSensor *s) { status_ = s; }

    /* For buttons and automations. Ignored while a cycle is running. */
    void poll_now() { request_(Action::POLL); }
    void show_newer() { request_(Action::NEWER); }
    void show_older() { request_(Action::OLDER); }
    void show_newest() { request_(Action::NEWEST); }
    void show_test_pattern() { request_(Action::STRIPES); }

    /* Before Wi-Fi: setup() decides whether this wake needs the radio at all. */
    float get_setup_priority() const override { return setup_priority::HARDWARE; }
    void setup() override;
    void loop() override;
    void dump_config() override;
    void on_safe_shutdown() override;
    void on_powerdown() override;

 protected:
    void request_(Action action);
    void start_(Action action);
    void enter_(Phase phase);
    void begin_draw_();
    void end_cycle_(const char *status);
    void end_poll_(bool ok, const char *status);
    void idle_();
    void scan_buttons_();
    void update_guard_();
    void sleep_();
    void radio_on_();
    bool on_usb_() const;
    void drop_radio_off_usb_();
    bool wants_awake_();
    uint32_t interval_min_() const;
    void publish_plate_();
    bool run_worker_(void (*job)(Microframe *));
    static void fetch_job_(Microframe *self);
    static void draw_job_(Microframe *self);

    std::string base_;
    uint32_t default_interval_min_{60};
    number::Number *interval_{nullptr};
    binary_sensor::BinarySensor *stay_awake_{nullptr};
    deep_sleep::DeepSleepComponent *deep_sleep_{nullptr};
    text_sensor::TextSensor *plate_{nullptr};
    text_sensor::TextSensor *status_{nullptr};

    Phase phase_{Phase::IDLE};
    uint32_t phase_at_{0};
    Action pending_{Action::NONE};
    Action action_{Action::NONE};

    /* Shared with the worker, which owns them until busy_ clears. */
    std::atomic<bool> busy_{false};
    bool job_ok_{false};
    int slot_{-1};
    Manifest manifest_{};

    uint32_t window_ms_{0};         /* stay up this long after boot */
    bool guard_set_{false};
    bool radio_wanted_{true};
    uint32_t radio_on_at_{0};
    bool connected_once_{false};
    bool missed_network_{false};    /* a poll this boot failed for lack of Wi-Fi */
    uint32_t api_seen_at_{0};
    bool usb_seen_{false};
    uint32_t usb_seen_at_{0};
    bool ready_{false};
    uint32_t ready_at_{0};
    bool sleep_after_{false};       /* the API is shut down: only sleep is left */
    bool crashed_{false};
    uint8_t buttons_down_{0};
    uint32_t button_change_at_{0};
    bool releasing_{false};
    uint32_t release_wait_at_{0};
    bool sleeping_{false};
    uint64_t wake_mask_{0};
};

}  // namespace esphome::microframe
