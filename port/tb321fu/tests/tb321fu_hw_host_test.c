// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../package/Tb321fuHardwareMap.h"
#include "../package/Tb321fuKtz8866.h"
#include "../package/Tb321fuTouchConfig.h"

static void test_hardware_map(void)
{
    assert(TB321FU_CPU_CORE_COUNT == 8u);
    assert(TB321FU_PANEL_WIDTH == 1600u && TB321FU_PANEL_HEIGHT == 2560u);
    assert(TB321FU_CONT_SPLASH_BASE + TB321FU_CONT_SPLASH_SIZE == 0xD7C00000ULL);
    assert(TB321FU_HWFENCE_SHBUF_BASE + TB321FU_HWFENCE_SHBUF_SIZE == TB321FU_CONT_SPLASH_BASE);
    assert(TB321FU_KTZ8866_I2C_ADDR == 0x11u);
    assert(TB321FU_AW882XX_LEFT_ADDR == 0x34u && TB321FU_AW882XX_RIGHT_ADDR == 0x37u);
}

static void test_ktz8866(void)
{
    uint8_t lsb = 0, msb = 0;

    // ABL leaves BL_CFG1 at 0xd3 (exponential + PWM_EN). Normalized must set bit 3 and clear bit 0.
    assert(tb321fu_ktz8866_linear_cfg1(0xD3u) == 0xDAu);
    assert(tb321fu_ktz8866_linear_cfg1(0x00u) == 0x08u);

    assert(tb321fu_ktz8866_level_to_code(0u) == 0u);
    assert(tb321fu_ktz8866_level_to_code(1u) == 1u);
    assert(tb321fu_ktz8866_level_to_code(20u) == 3u);
    assert(tb321fu_ktz8866_level_to_code(2047u) == 2047u);
    assert(tb321fu_ktz8866_level_to_code(5000u) == 2047u);

    uint16_t mid = tb321fu_ktz8866_level_to_code(1027u);
    assert(mid > 1000u && mid < 1030u);

    tb321fu_ktz8866_encode_brt(0x7FFu, &lsb, &msb);
    assert(lsb == 0x07u && msb == 0xFFu);
    tb321fu_ktz8866_encode_brt(3u, &lsb, &msb);
    assert(lsb == 0x03u && msb == 0x00u);
}

static void test_touch_config(void)
{
    uint32_t x = 0, y = 0;

    assert(strcmp(tb321fu_touch_firmware_name(TB321FU_PANEL_BOE),
                  "qcom/sm8650/lenovo/tb321fu/novatek_ts_boe_fw.bin") == 0);
    assert(strcmp(tb321fu_touch_firmware_name(TB321FU_PANEL_CSOT),
                  "qcom/sm8650/lenovo/tb321fu/novatek_ts_csot_fw.bin") == 0);
    assert(tb321fu_touch_firmware_name(TB321FU_PANEL_UNKNOWN) == NULL);

    assert(tb321fu_touch_map_coords(100u, 200u, 0u, &x, &y) && x == 100u && y == 200u);
    assert(tb321fu_touch_map_coords(0u, 0u, 90u, &x, &y) && x == 0u && y == 1599u);
    assert(tb321fu_touch_map_coords(1599u, 2559u, 90u, &x, &y) && x == 2559u && y == 0u);
    assert(tb321fu_touch_map_coords(10u, 20u, 180u, &x, &y) && x == 1589u && y == 2539u);
    assert(tb321fu_touch_map_coords(10u, 20u, 270u, &x, &y) && x == 2539u && y == 10u);
    assert(!tb321fu_touch_map_coords(1600u, 0u, 90u, &x, &y));
    assert(!tb321fu_touch_map_coords(0u, 0u, 45u, &x, &y));
}

int main(void)
{
    test_hardware_map();
    test_ktz8866();
    test_touch_config();
    puts("PASS: TB321FU hardware map, KTZ8866 backlight curve, NT36523N rotation");
    return 0;
}
