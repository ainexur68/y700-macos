/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * Kinetic KTZ8866 backlight encoding and linear-mode normalization for TB321FU.
 *
 * Register layout and TB321FU ABL quirk verified from:
 *   - upstream/armada-tb321fu/packages/kernel/dts/sm8650-lenovo-tb321fu.dts (&i2c10, 0x11)
 *   - upstream/armada-tb321fu/packages/kernel/patches/0830-backlight-ktz8866-*.patch
 *   - upstream/onepluspad-2pro-macos/drivers/board/erhai/backlight/BacklightLogic.h
 */
#ifndef TB321FU_KTZ8866_H
#define TB321FU_KTZ8866_H

#include <stdint.h>

enum {
    TB321FU_KTZ8866_ADDR        = 0x11u,
    TB321FU_KTZ8866_REG_CFG1    = 0x02u,
    TB321FU_KTZ8866_REG_BRT_LSB = 0x04u,
    TB321FU_KTZ8866_REG_BRT_MSB = 0x05u,
    TB321FU_KTZ8866_REG_BL_EN   = 0x08u,

    TB321FU_KTZ8866_BLED_LINEAR = (1u << 3),
    TB321FU_KTZ8866_PWM_EN      = (1u << 0),
    TB321FU_KTZ8866_BL_EN_BIT   = (1u << 6),

    TB321FU_KTZ8866_MAX_LEVEL   = 2047u,
    TB321FU_KTZ8866_SINKS_MASK  = 0x0Fu, /* 4 current sinks */
    TB321FU_KTZ8866_FLOOR_LEVEL = 20u,
    TB321FU_KTZ8866_FLOOR_CODE  = 3u,
};

/*
 * Normalize ABL's BL_CFG1 (commonly left at 0xd3: exponential + PWM_EN)
 * to linear I2C brightness mapping with PWM input disabled.
 */
static inline uint8_t tb321fu_ktz8866_linear_cfg1(uint8_t current_cfg1)
{
    return (uint8_t)((current_cfg1 & ~TB321FU_KTZ8866_PWM_EN) | TB321FU_KTZ8866_BLED_LINEAR);
}

/*
 * Map a 0..2047 brightness level to an 11-bit KTZ8866 hardware code using
 * TB321FU's calibrated floor (level 20 -> code 3, linear above).
 */
static inline uint16_t tb321fu_ktz8866_level_to_code(uint32_t level)
{
    if (level == 0u) {
        return 0u;
    }
    if (level > TB321FU_KTZ8866_MAX_LEVEL) {
        level = TB321FU_KTZ8866_MAX_LEVEL;
    }
    if (level <= TB321FU_KTZ8866_FLOOR_LEVEL) {
        uint32_t num = level * TB321FU_KTZ8866_FLOOR_CODE + (TB321FU_KTZ8866_FLOOR_LEVEL / 2u);
        uint32_t code = num / TB321FU_KTZ8866_FLOOR_LEVEL;
        return (uint16_t)(code < 1u ? 1u : code);
    }
    const uint32_t in_span = TB321FU_KTZ8866_MAX_LEVEL - TB321FU_KTZ8866_FLOOR_LEVEL;
    const uint32_t out_span = TB321FU_KTZ8866_MAX_LEVEL - TB321FU_KTZ8866_FLOOR_CODE;
    const uint32_t num = (level - TB321FU_KTZ8866_FLOOR_LEVEL) * out_span + (in_span / 2u);
    return (uint16_t)(TB321FU_KTZ8866_FLOOR_CODE + (num / in_span));
}

static inline void tb321fu_ktz8866_encode_brt(uint16_t code, uint8_t *out_lsb, uint8_t *out_msb)
{
    if (code > TB321FU_KTZ8866_MAX_LEVEL) {
        code = TB321FU_KTZ8866_MAX_LEVEL;
    }
    if (out_lsb) {
        *out_lsb = (uint8_t)(code & 0x07u);
    }
    if (out_msb) {
        *out_msb = (uint8_t)((code >> 3) & 0xFFu);
    }
}

#endif /* TB321FU_KTZ8866_H */
