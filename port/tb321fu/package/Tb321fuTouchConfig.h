/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * Novatek NT36523N SPI4 touch configuration and orientation mapping for TB321FU.
 *
 * Physical digitizer is portrait (1600 x 2560), while landscape desktop
 * usage rotates display 90 degrees (2560 x 1600).
 */
#ifndef TB321FU_TOUCH_CONFIG_H
#define TB321FU_TOUCH_CONFIG_H

#include <stdint.h>

enum tb321fu_panel_vendor {
    TB321FU_PANEL_UNKNOWN = 0,
    TB321FU_PANEL_BOE     = 1,
    TB321FU_PANEL_CSOT    = 2,
};

enum {
    TB321FU_TOUCH_RAW_WIDTH  = 1600u,
    TB321FU_TOUCH_RAW_HEIGHT = 2560u,
};

static inline const char *tb321fu_touch_firmware_name(enum tb321fu_panel_vendor vendor)
{
    switch (vendor) {
    case TB321FU_PANEL_BOE:
        return "qcom/sm8650/lenovo/tb321fu/novatek_ts_boe_fw.bin";
    case TB321FU_PANEL_CSOT:
        return "qcom/sm8650/lenovo/tb321fu/novatek_ts_csot_fw.bin";
    default:
        return (const char *)0;
    }
}

/*
 * Map raw portrait coordinates (0..1599, 0..2559) to logical display
 * coordinates for 0/90/180/270 degree clockwise screen rotation.
 */
static inline int tb321fu_touch_map_coords(uint32_t raw_x, uint32_t raw_y,
                                           uint32_t rotation_deg,
                                           uint32_t *out_x, uint32_t *out_y)
{
    if (!out_x || !out_y) {
        return 0;
    }
    if (raw_x >= TB321FU_TOUCH_RAW_WIDTH || raw_y >= TB321FU_TOUCH_RAW_HEIGHT) {
        return 0;
    }
    switch (rotation_deg) {
    case 0u:
        *out_x = raw_x;
        *out_y = raw_y;
        return 1;
    case 90u:
        *out_x = raw_y;
        *out_y = (TB321FU_TOUCH_RAW_WIDTH - 1u) - raw_x;
        return 1;
    case 180u:
        *out_x = (TB321FU_TOUCH_RAW_WIDTH - 1u) - raw_x;
        *out_y = (TB321FU_TOUCH_RAW_HEIGHT - 1u) - raw_y;
        return 1;
    case 270u:
        *out_x = (TB321FU_TOUCH_RAW_HEIGHT - 1u) - raw_y;
        *out_y = raw_x;
        return 1;
    default:
        return 0;
    }
}

#endif /* TB321FU_TOUCH_CONFIG_H */
