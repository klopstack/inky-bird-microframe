/*
 * microframe.cpp — see microframe.h. AGPL-3.0-or-later; original work.
 *
 * Wake causes:
 *   timer    poll the controller, draw a new plate, sleep
 *   button   A newer / D older / C newest stored plate (radio stays off),
 *            B poll now
 *   power-on or restart   poll, then stay up a few minutes for updates and setup
 *   crash    sleep one interval, so a fault or a weak battery cannot loop
 */
#include "microframe.h"

#include <sys/time.h>
#include "driver/usb_serial_jtag.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "nvs.h"
#include "esphome/components/api/api_server.h"
#include "esphome/components/network/util.h"
#include "esphome/components/ota/ota_backend.h"
#include "esphome/components/wifi/wifi_component.h"
#include "esphome/core/application.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

#include "el133.h"
#include "epd_io.h"
#include "power.h"
#include "ring.h"
#include "test_patterns.h"

namespace esphome::microframe {

static const char *const TAG = "microframe";

static const uint32_t SETUP_WINDOW_MS = 10 * 60000;     /* after power-on, until Wi-Fi works */
static const uint32_t UPDATE_WINDOW_MS = 3 * 60000;     /* after power-on, once it does */
static const uint32_t CRASH_WINDOW_MS = 15000;
static const uint32_t USB_GRACE_MS = 1500;              /* a computer needs this long to show up */
static const uint32_t USB_LOST_MS = 2000;               /* ride out a USB port reset */
static const uint32_t DRAW_LIMIT_MS = 90000;
static const uint32_t CONNECT_TIMEOUT_MS = 40000;
static const uint32_t REPORT_TIMEOUT_MS = 10000;
static const uint32_t REPORT_GRACE_MS = 500;
static const uint32_t GOODBYE_TIMEOUT_MS = 2000;
static const uint32_t SETTLE_MS = 300;
static const uint32_t STAY_AWAKE_LOST_MS = 10 * 60000;  /* Home Assistant gone this long */
static const uint32_t RELEASE_TIMEOUT_MS = 5000;
static const uint64_t CYCLE_LIMIT_US = 6 * 60000000ULL;

/* Kept through deep sleep, as is the system clock; cleared by any other reset. */
RTC_DATA_ATTR static int64_t s_next_poll_s;
RTC_DATA_ATTR static uint32_t s_failures;
RTC_DATA_ATTR static bool s_draw_failed;     /* not reported yet: the radio was off */
/* Last quiet hours heard from Home Assistant, stored + 1; 0 means the default. */
RTC_DATA_ATTR static uint16_t s_quiet_start, s_quiet_end;
RTC_DATA_ATTR static bool s_quiet_off;
static const uint32_t QUIET_START_MIN = 22 * 60, QUIET_END_MIN = 6 * 60;

static int64_t now_s()
{
    struct timeval tv;
    gettimeofday(&tv, nullptr);
    return tv.tv_sec;
}

/* System clock minus uptime: changes only when the clock is set. */
static int64_t clock_base_ms()
{
    struct timeval tv;
    gettimeofday(&tv, nullptr);
    return (int64_t) tv.tv_sec * 1000 + tv.tv_usec / 1000 - esp_timer_get_time() / 1000;
}

/* A full supply collapse resets the chip exactly like a normal power-on, so a
 * flag in NVS records that the radio was starting or a cycle was under way. */
static bool flag_read()
{
    nvs_handle_t nvs;
    uint8_t busy = 0;
    if (nvs_open("mf-run", NVS_READONLY, &nvs) != ESP_OK) return false;
    nvs_get_u8(nvs, "busy", &busy);
    nvs_close(nvs);
    return busy != 0;
}

static void flag_write(bool on)
{
    nvs_handle_t nvs;
    if (nvs_open("mf-run", NVS_READWRITE, &nvs) != ESP_OK) return;
    nvs_set_u8(nvs, "busy", on);
    nvs_commit(nvs);
    nvs_close(nvs);
}

/* Restart a hung cycle. The flag stays set, so the next boot counts as a crash. */
static void watchdog(bool on)
{
    static esp_timer_handle_t timer;
    if (!timer) {
        esp_timer_create_args_t args = {};
        args.callback = [](void *) { esp_restart(); };
        args.name = "cycle";
        ESP_ERROR_CHECK(esp_timer_create(&args, &timer));
    }
    esp_timer_stop(timer);
    if (on) ESP_ERROR_CHECK(esp_timer_start_once(timer, CYCLE_LIMIT_US));
}

void Microframe::setup()
{
    const esp_sleep_wakeup_cause_t cause = deep_sleep::primary_wakeup_cause();
    const esp_reset_reason_t reason = esp_reset_reason();
    clock_base_ms_ = clock_base_ms();
    power_begin();
    if (!ring_begin()) this->status_set_error();

    /* A USB flash or monitor reset can interrupt anything; it is not a fault. */
    bool crashed = flag_read() && reason != ESP_RST_USB;
    switch (reason) {
    case ESP_RST_PANIC: case ESP_RST_INT_WDT: case ESP_RST_TASK_WDT: case ESP_RST_WDT:
    case ESP_RST_BROWNOUT: case ESP_RST_PWR_GLITCH: case ESP_RST_CPU_LOCKUP:
        crashed = true;
        break;
    default:
        break;
    }

    if (crashed) {
        ESP_LOGE(TAG, "Previous run failed or lost power (reset reason %d); waiting one interval", (int) reason);
        radio_wanted_ = false;
        window_ms_ = CRASH_WINDOW_MS;
        crashed_ = true;
    } else if (cause == ESP_SLEEP_WAKEUP_EXT1) {
        const uint64_t pins = esp_sleep_get_ext1_wakeup_status();
        if (pins & (1ULL << BTN_PIN_MENU)) pending_ = Action::POLL;
        else if (pins & (1ULL << BTN_PIN_NEXT)) pending_ = Action::NEWER;
        else if (pins & (1ULL << BTN_PIN_PREV)) pending_ = Action::OLDER;
        else pending_ = Action::NEWEST;
        radio_wanted_ = pending_ == Action::POLL;
    } else {
        pending_ = Action::POLL;
        if (cause != ESP_SLEEP_WAKEUP_TIMER) window_ms_ = SETUP_WINDOW_MS;
    }
    /* A button already down is the one that woke the frame, or a stuck one:
     * neither is a new press. */
    const uint64_t up = power_buttons_up();
    for (int i = 0; i < 4; i++)
        if (!(up & (1ULL << BUTTON_PINS[i]))) buttons_down_ |= 1 << i;
    wifi::global_wifi_component->set_enable_on_boot(radio_wanted_);
    guard_set_ = !radio_wanted_;    /* force a write below */
    this->update_guard_();
    this->publish_plate_();
}

void Microframe::dump_config()
{
    if (busy_) return;      /* the worker owns the ring */
    int stored = 0;
    for (const RingSlot &s : g_ring.slots) stored += s.order != 0;
    ESP_LOGCONFIG(TAG, "Microframe:\n  Controller: %s\n  Poll interval: %u min\n  Plates stored: %d, on panel: %s",
                  base_.c_str(), (unsigned) this->interval_min_(), stored,
                  g_ring.shown >= 0 ? g_ring.slots[g_ring.shown].title : "unknown");
    const uint64_t up = power_buttons_up();
    for (int i = 0; i < 4; i++)
        if (!(up & (1ULL << BUTTON_PINS[i]))) ESP_LOGW(TAG, "Button %c is low: held, shorted or miswired", 'A' + i);
}

uint32_t Microframe::interval_min_() const
{
    if (interval_ == nullptr || !(interval_->state >= 10 && interval_->state <= 1440)) return default_interval_min_;
    return (uint32_t) interval_->state;
}

void Microframe::publish_plate_()
{
    if (plate_ != nullptr && g_ring.shown >= 0) plate_->publish_state(g_ring.slots[g_ring.shown].title);
}

/* Set the crash flag while a cycle runs or the radio is starting. */
void Microframe::update_guard_()
{
    const bool starting = radio_wanted_ && !network::is_connected() && millis() - radio_on_at_ < CONNECT_TIMEOUT_MS;
    const bool risky = phase_ != Phase::IDLE || starting;
    if (risky == guard_set_) return;
    guard_set_ = risky;
    flag_write(risky);
}

/* A computer, not a plain charger. */
bool Microframe::on_usb_() const { return usb_seen_ && millis() - usb_seen_at_ < USB_LOST_MS; }

/* The cable was pulled during a redraw: back to the battery rule. */
void Microframe::drop_radio_off_usb_()
{
    if (!radio_wanted_ || usb_serial_jtag_is_connected()) return;
    radio_wanted_ = false;
    wifi::global_wifi_component->disable();
}

bool Microframe::wants_awake_()
{
    if (window_ms_ > UPDATE_WINDOW_MS && connected_once_) window_ms_ = UPDATE_WINDOW_MS;
    if (millis() < window_ms_) return true;
    if (this->on_usb_()) return true;
    return stay_awake_ != nullptr && stay_awake_->has_state() && stay_awake_->state &&
           millis() - api_seen_at_ < STAY_AWAKE_LOST_MS;
}

/* ---- worker task -------------------------------------------------------- */

bool Microframe::run_worker_(void (*job)(Microframe *))
{
    struct Args { Microframe *self; void (*job)(Microframe *); };
    static Args args;
    args = {this, job};
    job_ok_ = false;
    busy_ = true;
    auto entry = [](void *p) {
        auto *a = static_cast<Args *>(p);
        a->job(a->self);
        a->self->busy_ = false;
        vTaskDelete(nullptr);
    };
    if (xTaskCreate(entry, "microframe", 10240, &args, 1, nullptr) == pdPASS) return true;
    ESP_LOGE(TAG, "Cannot start worker task");
    busy_ = false;
    return false;
}

void Microframe::fetch_job_(Microframe *self)
{
    Manifest &m = self->manifest_;
    self->slot_ = -1;
    if (!net_manifest(self->base_, g_ring.shown >= 0 ? g_ring.slots[g_ring.shown].sha : nullptr,
                      g_ring.drawn_seq, &m))
        return;
    if (m.unchanged) {
        self->job_ok_ = true;
        return;
    }
    int slot = ring_find(g_ring, m.sha);
    if (slot >= 0) {
        ring_put(g_ring, slot, m.sha, m.title);     /* stored already: make it newest */
        self->job_ok_ = ring_save();
    } else {
        slot = ring_victim(g_ring);
        self->job_ok_ = net_fetch_plate(self->base_, m, slot);
    }
    self->slot_ = slot;
}

void Microframe::draw_job_(Microframe *self)
{
    if (self->action_ == Action::STRIPES) {
        g_ring.shown = -1;
        ring_save();
        self->job_ok_ = el133_show_pattern(stripes_row, nullptr) != 0;
        return;
    }
    self->job_ok_ = ring_render(self->slot_);
    if (self->job_ok_ && self->action_ == Action::POLL) {
        g_ring.drawn_seq = self->manifest_.seq;
        ring_save();
    }
}

/* ---- cycle -------------------------------------------------------------- */

void Microframe::request_(Action action)
{
    if (phase_ == Phase::IDLE && pending_ == Action::NONE && !sleeping_) pending_ = action;
}

void Microframe::enter_(Phase phase)
{
    phase_ = phase;
    phase_at_ = millis();
    this->update_guard_();
}

void Microframe::start_(Action action)
{
    action_ = action;
    if (action == Action::POLL) {
        watchdog(true);
        if (!radio_wanted_ || wifi::global_wifi_component->is_disabled()) {
            this->enter_(Phase::CONNECT);
            this->radio_on_();
        } else {
            this->enter_(Phase::CONNECT);
        }
        return;
    }
    if (action != Action::STRIPES) {
        slot_ = action == Action::NEWER   ? ring_step(g_ring, 1)
                : action == Action::OLDER ? ring_step(g_ring, -1)
                                          : ring_newest(g_ring);
        if (slot_ < 0 || slot_ == g_ring.shown) {
            ESP_LOGI(TAG, "No other plate in that direction");
            return;
        }
    }
    watchdog(true);
    this->begin_draw_();
}

/* On battery the radio and a refresh must not load the 3V3 rail together
 * (D-020). On a computer's USB port the radio stays on (D-031). */
void Microframe::begin_draw_()
{
    if (!this->wants_awake_() && radio_wanted_ && network::is_connected()) {
        sleep_after_ = true;
        api::global_api_server->on_shutdown();      /* one-way: this boot ends in sleep */
        this->enter_(Phase::GOODBYE);
        return;
    }
    this->drop_radio_off_usb_();
    this->enter_(Phase::SETTLE);
}

void Microframe::end_cycle_(const char *status)
{
    watchdog(false);
    ESP_LOGI(TAG, "%s", status);
    if (status_ != nullptr) status_->publish_state(status);
    this->publish_plate_();
    this->enter_(Phase::IDLE);
    if (!sleep_after_ && !radio_wanted_ && this->wants_awake_()) this->radio_on_();
}

void Microframe::radio_on_()
{
    radio_wanted_ = true;
    radio_on_at_ = millis();
    this->update_guard_();      /* flag first, then the radio */
    wifi::global_wifi_component->enable();
}

/* Home Assistant set the clock: keep the planned poll the same time away. */
void Microframe::follow_clock_()
{
    const int64_t base = clock_base_ms();
    const int64_t jump_s = (base - clock_base_ms_) / 1000;
    if (jump_s == 0) return;
    s_next_poll_s += jump_s;
    clock_base_ms_ = base;
}

/* Seconds from `at` to the end of the quiet hours, 0 outside them or while the
 * time of day is unknown (no contact with Home Assistant since a reset). */
uint32_t Microframe::quiet_left_(int64_t at) const
{
#ifdef USE_MICROFRAME_QUIET_HOURS
    if (clock_ == nullptr || s_quiet_off || !clock_->now().is_valid()) return 0;
    const ESPTime t = ESPTime::from_epoch_local((time_t) at);
    return quiet_left_s(t.hour * 3600u + t.minute * 60u + t.second,
                        s_quiet_start ? s_quiet_start - 1u : QUIET_START_MIN,
                        s_quiet_end ? s_quiet_end - 1u : QUIET_END_MIN);
#else
    return 0;
#endif
}

/* Plan the next poll; one that would fall in the quiet hours waits for their end. */
void Microframe::schedule_(uint32_t minutes)
{
#ifdef USE_MICROFRAME_QUIET_HOURS
    if (quiet_on_ != nullptr && quiet_on_->has_state()) s_quiet_off = !quiet_on_->state;
    int minute;
    if (quiet_start_ != nullptr && (minute = parse_day_minute(quiet_start_->state.c_str())) >= 0) s_quiet_start = minute + 1;
    if (quiet_end_ != nullptr && (minute = parse_day_minute(quiet_end_->state.c_str())) >= 0) s_quiet_end = minute + 1;
#endif
    s_next_poll_s = now_s() + (int64_t) minutes * 60;
    const uint32_t quiet = this->quiet_left_(s_next_poll_s);
    if (quiet) ESP_LOGI(TAG, "Quiet hours: next check in %u min", (unsigned) (minutes + quiet / 60));
    s_next_poll_s += quiet;
}

void Microframe::end_poll_(bool ok, const char *status)
{
    s_failures = ok ? 0 : s_failures + 1;
    this->schedule_(poll_delay_min(this->interval_min_(), s_failures));
    this->end_cycle_(status);
}

void Microframe::loop()
{
    const uint32_t now = millis();
    const uint32_t elapsed = now - phase_at_;
    this->follow_clock_();
    if (api::global_api_server->is_connected()) api_seen_at_ = now;
    if (usb_serial_jtag_is_connected()) {
        usb_seen_ = true;
        usb_seen_at_ = now;
    }
    this->update_guard_();

    switch (phase_) {
    case Phase::IDLE:
        this->idle_();
        break;

    case Phase::CONNECT:
        if (network::is_connected()) {
            connected_once_ = true;
            this->enter_(Phase::FETCH);
            if (!this->run_worker_(fetch_job_)) this->end_poll_(false, "Internal error");
        } else if (elapsed > CONNECT_TIMEOUT_MS) {
            missed_network_ = true;
            this->end_poll_(false, "No Wi-Fi");
        }
        break;

    case Phase::FETCH:
        if (busy_) break;
        if (job_ok_ && !manifest_.unchanged) {
            ESP_LOGI(TAG, "New plate: %s", manifest_.title);
            if (plate_ != nullptr) plate_->publish_state(manifest_.title);
            if (status_ != nullptr) status_->publish_state(s_draw_failed ? "Retrying: panel did not respond" : "Drawing");
        } else if (status_ != nullptr) {
            status_->publish_state(job_ok_ ? "Plate unchanged" : "Controller error");
        }
        ready_ = false;
        this->enter_(Phase::REPORT);
        break;

    case Phase::REPORT: {
        const bool ready = api::global_api_server->is_connected_with_state_subscription() &&
                           (stay_awake_ == nullptr || stay_awake_->has_state());
        if (ready && !ready_) {
            ready_ = true;
            ready_at_ = now;
        }
        if (!(ready_ && now - ready_at_ > REPORT_GRACE_MS) && elapsed < REPORT_TIMEOUT_MS) break;
        if (!job_ok_) this->end_poll_(false, "Controller error");
        else if (manifest_.unchanged) this->end_poll_(true, "Plate unchanged");
        else this->begin_draw_();
        break;
    }

    case Phase::GOODBYE:
        if (!api::global_api_server->teardown() && elapsed < GOODBYE_TIMEOUT_MS) break;
        radio_wanted_ = false;
        wifi::global_wifi_component->disable();
        this->enter_(Phase::SETTLE);
        break;

    case Phase::SETTLE:
        this->drop_radio_off_usb_();
        if (elapsed < SETTLE_MS) break;
        this->enter_(Phase::DRAW);
        if (this->run_worker_(draw_job_)) break;
        [[fallthrough]];

    case Phase::DRAW: {
        this->drop_radio_off_usb_();
        if (busy_) break;
        s_draw_failed = !job_ok_;
        const char *status = job_ok_ ? (action_ == Action::STRIPES ? "Test pattern drawn" : "Plate drawn") : "Panel did not respond";
        if (action_ == Action::POLL) this->end_poll_(job_ok_, status);
        else this->end_cycle_(status);
        break;
    }
    }
}

void Microframe::scan_buttons_()
{
    const uint64_t up = power_buttons_up();
    uint8_t down = 0;
    for (int i = 0; i < 4; i++)
        if (!(up & (1ULL << BUTTON_PINS[i]))) down |= 1 << i;
    if (down == buttons_down_ || millis() - button_change_at_ < 30) return;
    button_change_at_ = millis();
    const uint8_t pressed = down & ~buttons_down_;
    buttons_down_ = down;
    if (!pressed) return;
    static const Action ACTIONS[4] = {Action::NEWER, Action::POLL, Action::NEWEST, Action::OLDER};
    for (int i = 0; i < 4; i++) {
        if (!(pressed & (1 << i))) continue;
        ESP_LOGI(TAG, "Button %c pressed", 'A' + i);
        this->request_(ACTIONS[i]);
    }
}

void Microframe::idle_()
{
    if (sleep_after_) {                 /* the API is already shut down */
        this->sleep_();
        return;
    }
    if (crashed_) {                     /* here because setup() runs before the interval is restored */
        crashed_ = false;
        this->schedule_(this->interval_min_());
    }
    if (ota::UpdateLock::any_held()) return;    /* upload through the setup hotspot */
    this->scan_buttons_();
    if (network::is_connected() && !connected_once_) {
        connected_once_ = true;
        if (missed_network_) this->request_(Action::POLL);  /* Wi-Fi was just set up */
    }
    if (pending_ == Action::NONE && now_s() >= s_next_poll_s) pending_ = Action::POLL;
    if (pending_ != Action::NONE) {
        const Action action = pending_;
        pending_ = Action::NONE;
        this->start_(action);
        return;
    }
    if (!this->wants_awake_()) {
        if (millis() > USB_GRACE_MS) this->sleep_();
        return;
    }
    releasing_ = false;
    /* Woken or restarted without the radio, but staying up after all (USB). */
    if (!radio_wanted_ && millis() > CRASH_WINDOW_MS) this->radio_on_();
}

void Microframe::sleep_()
{
    /* Wake is level-triggered: wait for release, and leave out a button that
     * stays low (short or jammed) so it cannot wake the chip in a loop. */
    wake_mask_ = power_buttons_up();
    if (wake_mask_ != POWER_ALL_UP) {
        if (!releasing_) {
            releasing_ = true;
            release_wait_at_ = millis();
        }
        if (millis() - release_wait_at_ < RELEASE_TIMEOUT_MS) return;
    }
    const int64_t limit = (int64_t) poll_delay_min(this->interval_min_(), UINT32_MAX) * 60 + 86400;   /* + quiet hours */
    const int64_t wait = clamp<int64_t>(s_next_poll_s - now_s(), 10, limit);
    ESP_LOGI(TAG, "Sleeping %d s", (int) wait);
    sleeping_ = true;
    deep_sleep_->set_sleep_duration((uint32_t) (wait * 1000));
    deep_sleep_->begin_sleep(true);     /* does not return */
}

/* An orderly sleep, restart or update is not a crash, even in mid-cycle. The
 * watchdog restarts without coming through here. */
void Microframe::on_safe_shutdown()
{
    /* Let a redraw finish, so the panel is powered off properly. */
    const uint32_t t0 = millis();
    while (phase_ == Phase::DRAW && busy_ && millis() - t0 < DRAW_LIMIT_MS) {
        App.feed_wdt();
        delay(20);
    }
    if (guard_set_) flag_write(false);
    guard_set_ = false;
}

void Microframe::on_powerdown()
{
    if (sleeping_) power_prepare_sleep(wake_mask_);
}

}  // namespace esphome::microframe
