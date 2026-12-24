#include "recovery_fixture_safety_core.h"

#include <string.h>

static bool any_button_pressed(const rf_controller *controller) {
    return controller->power_pressed || controller->volume_up_pressed;
}

static bool set_button(rf_controller *controller, rf_button button, bool pressed) {
    if (controller->hal.set_button == NULL ||
        !controller->hal.set_button(controller->hal.context, button, pressed)) {
        return false;
    }
    if (button == RF_BUTTON_POWER) {
        controller->power_pressed = pressed;
    } else if (button == RF_BUTTON_VOLUME_UP) {
        controller->volume_up_pressed = pressed;
    }
    return true;
}

static bool release_all(rf_controller *controller) {
    bool power_ok = set_button(controller, RF_BUTTON_POWER, false);
    bool volume_ok = set_button(controller, RF_BUTTON_VOLUME_UP, false);
    controller->pulse_active = false;
    return power_ok && volume_ok;
}

static bool isolate_usb(rf_controller *controller) {
    if (controller->hal.set_usb_isolated == NULL ||
        !controller->hal.set_usb_isolated(controller->hal.context, true)) {
        return false;
    }
    controller->usb_isolated = true;
    return true;
}

static void fail_safe(rf_controller *controller) {
    (void)release_all(controller);
    (void)isolate_usb(controller);
    controller->fault_latched = true;
}

rf_result rf_init(rf_controller *controller, const rf_hal *hal) {
    if (controller == NULL || hal == NULL ||
        hal->set_button == NULL || hal->set_usb_isolated == NULL) {
        return RF_ERR_ARGUMENT;
    }
    memset(controller, 0, sizeof(*controller));
    controller->hal = *hal;
    if (!release_all(controller) || !isolate_usb(controller)) {
        fail_safe(controller);
        return RF_ERR_HARDWARE;
    }
    controller->initialized = true;
    return RF_OK;
}

rf_result rf_handle_command(rf_controller *controller,
                            rf_command command,
                            rf_button button,
                            uint32_t duration_ms,
                            uint32_t now_ms) {
    if (controller == NULL || !controller->initialized) {
        return RF_ERR_ARGUMENT;
    }
    if (controller->fault_latched) {
        return RF_ERR_FAULT;
    }

    switch (command) {
    case RF_CMD_IDENTIFY:
    case RF_CMD_STATUS:
        break;

    case RF_CMD_ALL_RELEASE:
        if (!release_all(controller)) {
            fail_safe(controller);
            return RF_ERR_HARDWARE;
        }
        break;

    case RF_CMD_USB_ISOLATE:
        if (!release_all(controller) || !isolate_usb(controller)) {
            fail_safe(controller);
            return RF_ERR_HARDWARE;
        }
        break;

    case RF_CMD_BUTTON_PULSE:
        if (!controller->usb_isolated || any_button_pressed(controller) ||
            controller->pulse_active) {
            return RF_ERR_INTERLOCK;
        }
        if ((button != RF_BUTTON_POWER && button != RF_BUTTON_VOLUME_UP) ||
            duration_ms == 0u || duration_ms > RF_MAX_BUTTON_PULSE_MS) {
            return RF_ERR_ARGUMENT;
        }
        if (!set_button(controller, button, true)) {
            fail_safe(controller);
            return RF_ERR_HARDWARE;
        }
        controller->pulse_active = true;
        controller->pulse_button = button;
        controller->pulse_started_ms = now_ms;
        controller->pulse_duration_ms = duration_ms;
        break;

    case RF_CMD_USB_CONNECT:
        if (!controller->usb_isolated || any_button_pressed(controller) ||
            controller->pulse_active) {
            return RF_ERR_INTERLOCK;
        }
        if (controller->hal.set_usb_isolated == NULL ||
            !controller->hal.set_usb_isolated(controller->hal.context, false)) {
            fail_safe(controller);
            return RF_ERR_HARDWARE;
        }
        controller->usb_isolated = false;
        break;

    default:
        return RF_ERR_COMMAND;
    }

    controller->host_seen = true;
    controller->last_host_activity_ms = now_ms;
    return RF_OK;
}

void rf_tick(rf_controller *controller, uint32_t now_ms) {
    if (controller == NULL || !controller->initialized || controller->fault_latched) {
        return;
    }

    if (controller->pulse_active &&
        (uint32_t)(now_ms - controller->pulse_started_ms) >= controller->pulse_duration_ms) {
        if (!set_button(controller, controller->pulse_button, false)) {
            fail_safe(controller);
            return;
        }
        controller->pulse_active = false;
    }

    if (controller->host_seen &&
        (uint32_t)(now_ms - controller->last_host_activity_ms) > RF_HOST_TIMEOUT_MS) {
        fail_safe(controller);
    }
}
