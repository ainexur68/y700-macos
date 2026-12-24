#ifndef RECOVERY_FIXTURE_SAFETY_CORE_H
#define RECOVERY_FIXTURE_SAFETY_CORE_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define RF_MAX_BUTTON_PULSE_MS 1500u
#define RF_HOST_TIMEOUT_MS 5000u

typedef enum {
    RF_BUTTON_POWER = 1,
    RF_BUTTON_VOLUME_UP = 2
} rf_button;

typedef enum {
    RF_CMD_IDENTIFY = 1,
    RF_CMD_STATUS = 2,
    RF_CMD_ALL_RELEASE = 3,
    RF_CMD_USB_ISOLATE = 4,
    RF_CMD_BUTTON_PULSE = 5,
    RF_CMD_USB_CONNECT = 6
} rf_command;

typedef enum {
    RF_OK = 0,
    RF_ERR_ARGUMENT = -1,
    RF_ERR_COMMAND = -2,
    RF_ERR_INTERLOCK = -3,
    RF_ERR_FAULT = -4,
    RF_ERR_HARDWARE = -5
} rf_result;

typedef struct {
    bool (*set_button)(void *context, rf_button button, bool pressed);
    bool (*set_usb_isolated)(void *context, bool isolated);
    void *context;
} rf_hal;

typedef struct {
    rf_hal hal;
    bool initialized;
    bool fault_latched;
    bool usb_isolated;
    bool power_pressed;
    bool volume_up_pressed;
    bool pulse_active;
    rf_button pulse_button;
    uint32_t pulse_started_ms;
    uint32_t pulse_duration_ms;
    bool host_seen;
    uint32_t last_host_activity_ms;
} rf_controller;

/* Initialization always attempts released buttons and isolated USB. */
rf_result rf_init(rf_controller *controller, const rf_hal *hal);

/* No command can write storage. Unknown commands are rejected. */
rf_result rf_handle_command(rf_controller *controller,
                            rf_command command,
                            rf_button button,
                            uint32_t duration_ms,
                            uint32_t now_ms);

/* Must be called by the platform main loop with a monotonic millisecond tick. */
void rf_tick(rf_controller *controller, uint32_t now_ms);

#ifdef __cplusplus
}
#endif
#endif
