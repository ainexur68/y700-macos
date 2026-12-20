/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * Lenovo Legion Y700 Gen 3 (TB321FU / SM8650-AB) verified hardware map.
 *
 * Sources:
 *   - upstream/armada-tb321fu/packages/kernel/dts/sm8650-lenovo-tb321fu.dts
 *   - upstream/armada-tb321fu/packages/kernel/dts/sm8650-lenovo-tb321fu-csot.dts
 *   - upstream/armada-tb321fu/packages/kernel/patches/0811-*.patch, 0839-*.patch
 *   - Live ADB probe (2026-12-20): TB321FU_PRC, 12 GiB RAM, 256 GiB UFS, 8 cores,
 *     1600x2560 portrait panel, NVTCapacitiveTouchScreen/Pen, lsm6dso/mmc56x3x/stk3a5x.
 */
#ifndef TB321FU_HARDWARE_MAP_H
#define TB321FU_HARDWARE_MAP_H

#include <stdint.h>

/* SoC / CPU / Interrupts (SM8650-AB full 8-core) */
#define TB321FU_CPU_CORE_COUNT          8u
#define TB321FU_GICD_BASE               0x17100000ULL
#define TB321FU_GICR_BASE               0x17180000ULL
#define TB321FU_TLMM_BASE               0x0F100000ULL
#define TB321FU_SPMI_CORE_BASE          0x0C400000ULL
#define TB321FU_SPMI_CNFG_BASE          0x0C42D000ULL
#define TB321FU_SPMI_OBSRVR_BASE        0x0C440000ULL

/* Physical Keys (PMK8550 PON + PM8550 GPIO6) */
#define TB321FU_PON_PPID                0x013u
#define TB321FU_VOLUP_GPIO_PPID         0x18Du

/* Display Panel (Dual DSI C-PHY + DSC, 1600x2560 portrait native, 165 Hz class) */
#define TB321FU_PANEL_WIDTH             1600u
#define TB321FU_PANEL_HEIGHT            2560u
#define TB321FU_PANEL_HTOTAL            2314u   /* 1600 + 566 + 40 + 108 */
#define TB321FU_PANEL_CLK_165HZ_KHZ     1088159u
#define TB321FU_PANEL_RESET_GPIO        133u    /* TLMM 133 ACTIVE_LOW */
#define TB321FU_PANEL_ENP_GPIO          72u     /* TLMM 72 ACTIVE_HIGH */
#define TB321FU_PANEL_ENN_GPIO          73u     /* TLMM 73 ACTIVE_HIGH */
#define TB321FU_CONT_SPLASH_BASE        0xD5100000ULL
#define TB321FU_CONT_SPLASH_SIZE        0x02B00000ULL
#define TB321FU_HWFENCE_SHBUF_BASE      0xD4E23000ULL
#define TB321FU_HWFENCE_SHBUF_SIZE      0x002DD000ULL

/* Backlight Controller: Kinetic KTZ8866 on &i2c10 */
#define TB321FU_KTZ8866_I2C_ADDR        0x11u
#define TB321FU_KTZ8866_HWEN_GPIO       87u     /* TLMM 87 ACTIVE_HIGH */
#define TB321FU_KTZ8866_NUM_SINKS       4u
#define TB321FU_KTZ8866_MAX_BRIGHTNESS  2047u

/* Touchscreen: Novatek NT36523N on &spi4 (0x00A90000, 9.6 MHz) */
#define TB321FU_TOUCH_SPI_BASE          0x00A90000ULL
#define TB321FU_TOUCH_SPI_MAX_HZ        9600000u
#define TB321FU_TOUCH_RESET_GPIO        161u    /* TLMM 161 ACTIVE_HIGH */
#define TB321FU_TOUCH_IRQ_GPIO          162u    /* TLMM 162 ACTIVE_LOW */
#define TB321FU_TOUCH_SWRST_N8_ADDR     0x03F0FEu
#define TB321FU_TOUCH_SPI_RD_FAST_ADDR  0x03F310u

/* USB-C Dual Ports sharing single usb_1 (0x0A600000) */
#define TB321FU_USB1_DWC3_BASE          0x0A600000ULL
#define TB321FU_USB_C2_SELECT_GPIO      58u     /* TLMM 58: 0=C1 long-side, 1=C2 short-side */
#define TB321FU_USB_C1_ORIENT_GPIO      29u     /* TLMM 29: C1 plug orientation */
#define TB321FU_PTN3222_I2C_ADDR        0x4Fu   /* on &i2c6 */
#define TB321FU_PS5169_I2C_ADDR         0x30u   /* on &i2c6 */
#define TB321FU_FSA4480_C1_ADDR         0x43u   /* on &i2c6 */
#define TB321FU_FSA4480_C2_ADDR         0x42u   /* on &i2c6 */

/* Audio: 2x AW882xx on &i2c8 + WCD9395 on SWR1/SWR2 */
#define TB321FU_AW882XX_LEFT_ADDR       0x34u
#define TB321FU_AW882XX_LEFT_RST_GPIO   120u    /* TLMM 120 ACTIVE_HIGH */
#define TB321FU_AW882XX_RIGHT_ADDR      0x37u
#define TB321FU_AW882XX_RIGHT_RST_GPIO  128u    /* TLMM 128 ACTIVE_HIGH */
#define TB321FU_WCD9395_RST_GPIO        107u    /* TLMM 107 ACTIVE_LOW */

/* Dual Linear Haptics: 2x AW86937 on &i2c7 */
#define TB321FU_AW86937_LEFT_ADDR       0x5Au
#define TB321FU_AW86937_LEFT_RST_GPIO   127u    /* TLMM 127 ACTIVE_LOW */
#define TB321FU_AW86937_RIGHT_ADDR      0x5Bu
#define TB321FU_AW86937_RIGHT_RST_GPIO  119u    /* TLMM 119 ACTIVE_LOW */

/* Wireless: WCN7850 (PCIe0 + UART14) */
#define TB321FU_WLAN_EN_GPIO            16u     /* TLMM 16 ACTIVE_HIGH */
#define TB321FU_BT_EN_GPIO              17u     /* TLMM 17 ACTIVE_HIGH */

/* UFS Storage */
#define TB321FU_UFS_HC_BASE             0x01D84000ULL
#define TB321FU_UFS_PHY_BASE            0x01D80000ULL
#define TB321FU_UFS_RESET_GPIO          210u    /* TLMM 210 ACTIVE_LOW */

#endif /* TB321FU_HARDWARE_MAP_H */
