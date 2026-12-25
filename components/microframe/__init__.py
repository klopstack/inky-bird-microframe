"""Bird frame: Inky Impression 13.3" on a XIAO ESP32-S3 (docs/DECISIONS.md D-031)."""

import esphome.codegen as cg
from esphome.components import binary_sensor, deep_sleep, esp32, number, text_sensor, time
import esphome.config_validation as cv
from esphome.const import CONF_ID, CONF_PORT, CONF_TIME_ID, ENTITY_CATEGORY_DIAGNOSTIC

CODEOWNERS = ["@klopstack"]
DEPENDENCIES = ["api", "deep_sleep", "esp32", "ota", "wifi"]
AUTO_LOAD = ["binary_sensor", "json", "number", "sha256", "text_sensor"]

CONF_CONTROLLER_HOST = "host"
CONF_DEEP_SLEEP_ID = "deep_sleep_id"
CONF_ENABLED = "enabled"
CONF_END = "end"
CONF_INTERVAL_NUMBER = "interval_number"
CONF_PLATE = "plate"
CONF_POLL_INTERVAL = "poll_interval"
CONF_QUIET_HOURS = "quiet_hours"
CONF_START = "start"
CONF_STATUS = "status"
CONF_STAY_AWAKE = "stay_awake"

# Four slots of 960,000 bytes, each rounded up to 4 KiB (ring.cpp).
FRAMES_SIZE = 4 * 0xEB000

microframe_ns = cg.esphome_ns.namespace("microframe")
Microframe = microframe_ns.class_("Microframe", cg.Component)

CONFIG_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(Microframe),
            cv.GenerateID(CONF_DEEP_SLEEP_ID): cv.use_id(deep_sleep.DeepSleepComponent),
            cv.Required(CONF_CONTROLLER_HOST): cv.string_strict,
            cv.Optional(CONF_PORT, default=8793): cv.port,
            cv.Optional(CONF_POLL_INTERVAL, default="60min"): cv.All(
                cv.positive_time_period_minutes,
                cv.Range(min=cv.TimePeriod(minutes=10), max=cv.TimePeriod(minutes=1440)),
            ),
            cv.Optional(CONF_INTERVAL_NUMBER): cv.use_id(number.Number),
            cv.Optional(CONF_STAY_AWAKE): cv.use_id(binary_sensor.BinarySensor),
            # 22:00 to 06:00 until Home Assistant sends other times ("22:00:00").
            cv.Optional(CONF_QUIET_HOURS): cv.Schema(
                {
                    cv.GenerateID(CONF_TIME_ID): cv.use_id(time.RealTimeClock),
                    cv.Required(CONF_ENABLED): cv.use_id(binary_sensor.BinarySensor),
                    cv.Required(CONF_START): cv.use_id(text_sensor.TextSensor),
                    cv.Required(CONF_END): cv.use_id(text_sensor.TextSensor),
                }
            ),
            cv.Optional(CONF_PLATE): text_sensor.text_sensor_schema(icon="mdi:bird"),
            cv.Optional(CONF_STATUS): text_sensor.text_sensor_schema(
                entity_category=ENTITY_CATEGORY_DIAGNOSTIC
            ),
        }
    ).extend(cv.COMPONENT_SCHEMA),
    esp32.only_on_variant(supported=[esp32.VARIANT_ESP32S3]),
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    cg.add(var.set_controller(config[CONF_CONTROLLER_HOST], config[CONF_PORT]))
    cg.add(var.set_poll_interval(config[CONF_POLL_INTERVAL].total_minutes))
    cg.add(var.set_deep_sleep(await cg.get_variable(config[CONF_DEEP_SLEEP_ID])))
    if CONF_INTERVAL_NUMBER in config:
        cg.add(var.set_interval_number(await cg.get_variable(config[CONF_INTERVAL_NUMBER])))
    if CONF_STAY_AWAKE in config:
        cg.add(var.set_stay_awake(await cg.get_variable(config[CONF_STAY_AWAKE])))
    if CONF_QUIET_HOURS in config:
        quiet = config[CONF_QUIET_HOURS]
        cg.add_define("USE_MICROFRAME_QUIET_HOURS")
        parts = [
            await cg.get_variable(quiet[key])
            for key in (CONF_TIME_ID, CONF_ENABLED, CONF_START, CONF_END)
        ]
        cg.add(var.set_quiet_hours(*parts))
    if CONF_PLATE in config:
        cg.add(var.set_plate_sensor(await text_sensor.new_text_sensor(config[CONF_PLATE])))
    if CONF_STATUS in config:
        cg.add(var.set_status_sensor(await text_sensor.new_text_sensor(config[CONF_STATUS])))

    esp32.request_http_client()
    esp32.add_partition("frames", "data", 0x40, FRAMES_SIZE)
