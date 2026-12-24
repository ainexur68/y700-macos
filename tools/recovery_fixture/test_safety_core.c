#include "recovery_fixture_safety_core.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    bool power_pressed;
    bool volume_up_pressed;
    bool usb_isolated;
    bool fail_next_button;
    bool fail_next_usb;
} fake_hal_state;

static bool fake_set_button(void *context, rf_button button, bool pressed) {
    fake_hal_state *state = (fake_hal_state *)context;
    if (state->fail_next_button) {
        state->fail_next_button = false;
        return false;
    }
    if (button == RF_BUTTON_POWER) {
        state->power_pressed = pressed;
    } else if (button == RF_BUTTON_VOLUME_UP) {
        state->volume_up_pressed = pressed;
    } else {
        return false;
    }
    return true;
}

static bool fake_set_usb(void *context, bool isolated) {
    fake_hal_state *state = (fake_hal_state *)context;
    if (state->fail_next_usb) {
        state->fail_next_usb = false;
        return false;
    }
    state->usb_isolated = isolated;
    return true;
}

static void setup(rf_controller *controller, fake_hal_state *state) {
    rf_hal hal;
    memset(state, 0, sizeof(*state));
    hal.set_button = fake_set_button;
    hal.set_usb_isolated = fake_set_usb;
    hal.context = state;
    assert(rf_init(controller, &hal) == RF_OK);
    assert(state->usb_isolated);
    assert(!state->power_pressed && !state->volume_up_pressed);
}

static void test_init_defaults_safe(void) {
    rf_controller c;
    fake_hal_state h;
    setup(&c, &h);
}

static void test_pulse_requires_usb_isolation(void) {
    rf_controller c;
    fake_hal_state h;
    setup(&c, &h);
    assert(rf_handle_command(&c, RF_CMD_USB_CONNECT, 0, 0, 10) == RF_OK);
    assert(rf_handle_command(&c, RF_CMD_BUTTON_PULSE, RF_BUTTON_POWER, 100, 20) == RF_ERR_INTERLOCK);
    assert(!h.power_pressed);
}

static void test_bounded_pulse_auto_releases(void) {
    rf_controller c;
    fake_hal_state h;
    setup(&c, &h);
    assert(rf_handle_command(&c, RF_CMD_BUTTON_PULSE, RF_BUTTON_POWER, 500, 100) == RF_OK);
    assert(h.power_pressed);
    rf_tick(&c, 599);
    assert(h.power_pressed);
    rf_tick(&c, 600);
    assert(!h.power_pressed);
    assert(!c.pulse_active);
}

static void test_duration_limit(void) {
    rf_controller c;
    fake_hal_state h;
    setup(&c, &h);
    assert(rf_handle_command(&c, RF_CMD_BUTTON_PULSE, RF_BUTTON_POWER,
                             RF_MAX_BUTTON_PULSE_MS + 1u, 0) == RF_ERR_ARGUMENT);
}

static void test_usb_cannot_reconnect_while_button_pressed(void) {
    rf_controller c;
    fake_hal_state h;
    setup(&c, &h);
    assert(rf_handle_command(&c, RF_CMD_BUTTON_PULSE, RF_BUTTON_VOLUME_UP, 200, 100) == RF_OK);
    assert(rf_handle_command(&c, RF_CMD_USB_CONNECT, 0, 0, 110) == RF_ERR_INTERLOCK);
    assert(h.usb_isolated);
    rf_tick(&c, 300);
    assert(rf_handle_command(&c, RF_CMD_USB_CONNECT, 0, 0, 301) == RF_OK);
}

static void test_host_timeout_releases_and_isolates(void) {
    rf_controller c;
    fake_hal_state h;
    setup(&c, &h);
    assert(rf_handle_command(&c, RF_CMD_USB_CONNECT, 0, 0, 100) == RF_OK);
    assert(!h.usb_isolated);
    rf_tick(&c, 5101);
    assert(c.fault_latched);
    assert(h.usb_isolated);
    assert(!h.power_pressed && !h.volume_up_pressed);
}

static void test_hardware_failure_latches_fault(void) {
    rf_controller c;
    fake_hal_state h;
    setup(&c, &h);
    h.fail_next_button = true;
    assert(rf_handle_command(&c, RF_CMD_BUTTON_PULSE, RF_BUTTON_POWER, 100, 10) == RF_ERR_HARDWARE);
    assert(c.fault_latched);
    assert(h.usb_isolated);
    assert(!h.power_pressed && !h.volume_up_pressed);
    assert(rf_handle_command(&c, RF_CMD_IDENTIFY, 0, 0, 20) == RF_ERR_FAULT);
}

static void test_unknown_write_like_command_is_rejected(void) {
    rf_controller c;
    fake_hal_state h;
    setup(&c, &h);
    assert(rf_handle_command(&c, (rf_command)99, 0, 0, 10) == RF_ERR_COMMAND);
    assert(h.usb_isolated);
}

static void test_all_release_is_idempotent(void) {
    rf_controller c;
    fake_hal_state h;
    setup(&c, &h);
    assert(rf_handle_command(&c, RF_CMD_ALL_RELEASE, 0, 0, 10) == RF_OK);
    assert(rf_handle_command(&c, RF_CMD_ALL_RELEASE, 0, 0, 20) == RF_OK);
    assert(!h.power_pressed && !h.volume_up_pressed);
}

int main(void) {
    test_init_defaults_safe();
    test_pulse_requires_usb_isolation();
    test_bounded_pulse_auto_releases();
    test_duration_limit();
    test_usb_cannot_reconnect_while_button_pressed();
    test_host_timeout_releases_and_isolates();
    test_hardware_failure_latches_fault();
    test_unknown_write_like_command_is_rejected();
    test_all_release_is_idempotent();
    puts("recovery fixture safety core: PASS (9 host tests)");
    return 0;
}
