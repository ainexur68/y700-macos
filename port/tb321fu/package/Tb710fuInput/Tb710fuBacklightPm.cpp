// SPDX-License-Identifier: BSD-2-Clause-Patent
// TB321FU Kinetic KTZ8866 backlight power/brightness control over QUP2 SE2 (i2c10 @ 0x888000,
// GPIO 8 SDA / 9 SCL, HWEN GPIO 87), 7-bit I2C address 0x11.
//
// Hardware provenance:
//   - sm8650-lenovo-tb321fu.dts: &i2c10 backlight@11 ("lenovo,ktz8866", "kinetic,ktz8866"),
//     enable-gpios = <&tlmm 87 GPIO_ACTIVE_HIGH>, current-num-sinks = <4>, max-brightness = <2047>.
//   - sm8650.dtsi: qup_i2c10_data_clk = gpio8 (SDA), gpio9 (SCL) func "qup2_se2".
//   - Uses GENI FIFO when active or falls back to open-drain TLMM GPIO bit-bang I2C (~100 kHz).
#include <IOKit/IODeviceMemory.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOKitKeysPrivate.h>
#include <IOKit/IOLocks.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IOUserClient.h>
#include <kern/task.h>
#include <kern/thread_call.h>
#include <sys/errno.h>
#include <libkern/libkern.h>
#include <pexpert/pexpert.h>
#include <string.h>

extern "C" {
#include "GeniI2c.h"
#include "Tb710fuBacklightCore.h"
#include "Tb710fuInput.h"
#include "Tb710fuInputHardware.h"
#include "Tb710fuMem.h"
#include "../Tb321fuKtz8866.h"
}

extern "C" uint32_t tb321fu_qup2_vote_update(uint32_t mask, uint32_t value);
extern "C" void tb710fu_gop_blank_now(void);

#define BL_LOG(fmt, ...) IOLog("TB710FU Backlight: " fmt, ##__VA_ARGS__)

namespace {

struct BlRegion {
    IOMemoryMap *map;
    uintptr_t va;
};

bool map_bl_region(uint64_t phys, uint64_t len, BlRegion &out)
{
    out.map = nullptr;
    out.va = 0;
    IODeviceMemory *mem = IODeviceMemory::withRange((IOPhysicalAddress)phys, (IOByteCount)len);
    if (!mem) return false;
    out.map = mem->map(kIOMapAnywhere | kIOMapInhibitCache);
    mem->release();
    out.va = out.map ? (uintptr_t)out.map->getVirtualAddress() : 0;
    return out.va != 0;
}

void unmap_bl_region(BlRegion &r)
{
    if (r.map) {
        r.map->release();
        r.map = nullptr;
    }
    r.va = 0;
}

inline uint32_t rd32(const BlRegion &r, uint32_t off)
{
    return tb710fu_mmio_read32((const void *)r.va, off);
}

inline void wr32(const BlRegion &r, uint32_t off, uint32_t val)
{
    tb710fu_mmio_write32((void *)r.va, off, val);
    tb710fu_mmio_fence();
}

constexpr unsigned kSavedRegs[] = {
    GENI_DMA_MODE, GENI_TX_PACK0, GENI_TX_PACK1, GENI_RX_PACK0, GENI_RX_PACK1,
    GENI_BYTE_GRAN, GENI_TX_WATERMARK, GENI_TX_LEN, GENI_RX_LEN, GENI_M_IRQ_EN,
    GENI_SE_IRQ_EN
};

struct I2cBus {
    bool useGpio;
    /* GENI FIFO path */
    GeniI2c i2c;
    BlRegion reg;
    uint32_t saved[11];
    bool configured;
    /* Open-drain TLMM GPIO bit-bang path (offset 0 = SDA, offset 0x1000 = SCL) */
    BlRegion pins;
    uint32_t savedPinCfg[2];
    uint32_t savedPinOut[2];
    bool pinsSaved;
    uint32_t failure;
    uint32_t irq;
};

static_assert(sizeof(I2cBus::saved) == sizeof(kSavedRegs), "GENI I2C saved register count");

/* ---- True open-drain TLMM GPIO I2C (SM8650: +0x0 CFG, +0x4 IN_OUT) ---- */
constexpr uint32_t kTlmmOeBit = (1u << 9);
constexpr uint32_t kTlmmPullUp = 3u;
constexpr uint32_t kTlmmOpenDrainHigh = kTlmmPullUp;             /* func=0, OE=0, pull-up */
constexpr uint32_t kTlmmDriveLow = kTlmmOeBit;                   /* func=0, OE=1, 2mA, no-pull */

inline void bb_sda_low(const I2cBus &b)
{
    wr32(b.pins, 0x0004u, 0u);
    wr32(b.pins, 0x0000u, kTlmmDriveLow);
}

inline void bb_sda_high(const I2cBus &b)
{
    wr32(b.pins, 0x0000u, kTlmmOpenDrainHigh);
}

inline bool bb_sda_in(const I2cBus &b)
{
    return (rd32(b.pins, 0x0004u) & 1u) != 0u;
}

inline void bb_scl_low(const I2cBus &b)
{
    wr32(b.pins, 0x1004u, 0u);
    wr32(b.pins, 0x1000u, kTlmmDriveLow);
}

inline bool bb_scl_high(const I2cBus &b)
{
    wr32(b.pins, 0x1000u, kTlmmOpenDrainHigh);
    for (unsigned i = 0; i < 200u; ++i) {
        if ((rd32(b.pins, 0x1004u) & 1u) != 0u) return true;
        IODelay(1);
    }
    return false;
}

bool bb_prepare(I2cBus &b, uint64_t pinBase, uint32_t pinCfgOut[2])
{
    if (!map_bl_region(pinBase, 0x2000u, b.pins)) return false;
    b.savedPinCfg[0] = rd32(b.pins, 0x0000u);
    b.savedPinOut[0] = rd32(b.pins, 0x0004u);
    b.savedPinCfg[1] = rd32(b.pins, 0x1000u);
    b.savedPinOut[1] = rd32(b.pins, 0x1004u);
    pinCfgOut[0] = b.savedPinCfg[0];
    pinCfgOut[1] = b.savedPinCfg[1];
    if (b.savedPinCfg[0] == UINT32_MAX || b.savedPinCfg[1] == UINT32_MAX) {
        unmap_bl_region(b.pins);
        return false;
    }
    b.pinsSaved = true;
    bb_sda_high(b);
    (void)bb_scl_high(b);
    IODelay(5);
    /* Recover bus if SDA is stuck low from an interrupted transaction. */
    for (unsigned i = 0; i < 9u && !bb_sda_in(b); ++i) {
        bb_scl_low(b);
        IODelay(5);
        (void)bb_scl_high(b);
        IODelay(5);
    }
    b.useGpio = true;
    return true;
}

void bb_release(I2cBus &b)
{
    if (!b.pinsSaved) return;
    bb_sda_high(b);
    (void)bb_scl_high(b);
    IODelay(5);
    wr32(b.pins, 0x0004u, b.savedPinOut[0] & 2u);
    wr32(b.pins, 0x1004u, b.savedPinOut[1] & 2u);
    wr32(b.pins, 0x0000u, b.savedPinCfg[0]);
    wr32(b.pins, 0x1000u, b.savedPinCfg[1]);
    b.pinsSaved = false;
    unmap_bl_region(b.pins);
}

bool bb_start(const I2cBus &b)
{
    bb_sda_high(b);
    if (!bb_scl_high(b)) return false;
    IODelay(5);
    bb_sda_low(b);
    IODelay(5);
    bb_scl_low(b);
    IODelay(5);
    return true;
}

void bb_stop(const I2cBus &b)
{
    bb_sda_low(b);
    IODelay(5);
    (void)bb_scl_high(b);
    IODelay(5);
    bb_sda_high(b);
    IODelay(5);
}

bool bb_write_byte(const I2cBus &b, uint8_t byte)
{
    for (unsigned bit = 0; bit < 8u; ++bit) {
        if (byte & (0x80u >> bit)) bb_sda_high(b);
        else bb_sda_low(b);
        IODelay(5);
        if (!bb_scl_high(b)) return false;
        IODelay(5);
        bb_scl_low(b);
        IODelay(2);
    }
    /* Read ACK bit (slave pulls SDA LOW). */
    bb_sda_high(b);
    IODelay(5);
    if (!bb_scl_high(b)) return false;
    IODelay(3);
    const bool ack = !bb_sda_in(b);
    IODelay(2);
    bb_scl_low(b);
    IODelay(5);
    return ack;
}

bool bb_read_byte(const I2cBus &b, uint8_t &out, bool sendAck)
{
    uint8_t val = 0u;
    bb_sda_high(b);
    for (unsigned bit = 0; bit < 8u; ++bit) {
        IODelay(5);
        if (!bb_scl_high(b)) return false;
        IODelay(3);
        val = (uint8_t)((val << 1) | (bb_sda_in(b) ? 1u : 0u));
        IODelay(2);
        bb_scl_low(b);
        IODelay(2);
    }
    if (sendAck) bb_sda_low(b);
    else bb_sda_high(b);
    IODelay(5);
    if (!bb_scl_high(b)) return false;
    IODelay(5);
    bb_scl_low(b);
    bb_sda_high(b);
    IODelay(5);
    out = val;
    return true;
}

bool bb_xfer(I2cBus &b, uint8_t addr7, uint8_t reg, uint8_t &value, bool write)
{
    const uint8_t wrAddr = (uint8_t)(addr7 << 1);
    const uint8_t rdAddr = (uint8_t)((addr7 << 1) | 1u);
    if (!bb_start(b)) {
        if (!b.failure) b.failure = 0x20001u | ((uint32_t)reg << 8);
        return false;
    }
    if (!bb_write_byte(b, wrAddr)) {
        bb_stop(b);
        if (!b.failure) b.failure = 0x20002u | ((uint32_t)reg << 8);
        return false;
    }
    if (!bb_write_byte(b, reg)) {
        bb_stop(b);
        if (!b.failure) b.failure = 0x20003u | ((uint32_t)reg << 8);
        return false;
    }
    if (write) {
        if (!bb_write_byte(b, value)) {
            bb_stop(b);
            if (!b.failure) b.failure = 0x30004u | ((uint32_t)reg << 8);
            return false;
        }
        bb_stop(b);
        return true;
    }
    /* Repeated start + read 1 byte + NACK + stop */
    if (!bb_start(b) || !bb_write_byte(b, rdAddr) || !bb_read_byte(b, value, false)) {
        bb_stop(b);
        if (!b.failure) b.failure = 0x20005u | ((uint32_t)reg << 8);
        return false;
    }
    bb_stop(b);
    return true;
}

/* ---- GENI FIFO I2C path (used if FIFO_IF_DISABLE == 0) ---- */
uint32_t bus_read(void *ctx, uint32_t offset)
{
    return rd32(static_cast<I2cBus *>(ctx)->reg, offset);
}

void bus_write_poll(void *ctx, uint32_t offset, uint32_t value)
{
    auto *bus = static_cast<I2cBus *>(ctx);
    const uint32_t filtered = (offset == GENI_SE_IRQ_EN) ? (value & ~GENI_SE_M_IRQ_EN) : value;
    wr32(bus->reg, offset, filtered);
}

bool bus_prepare_geni(I2cBus &bus)
{
    for (unsigned i = 0; i < 11u; ++i) {
        bus.saved[i] = rd32(bus.reg, kSavedRegs[i]);
    }
    wr32(bus.reg, GENI_SE_IRQ_EN, rd32(bus.reg, GENI_SE_IRQ_EN) & ~GENI_SE_M_IRQ_EN);
    bus.configured = true;
    GeniIo io{bus_read, bus_write_poll, &bus};
    return geni_i2c_prepare(&bus.i2c, &io, TB321FU_KTZ8866_ADDR, nullptr) == 0;
}

void bus_release(I2cBus &bus)
{
    if (bus.useGpio) {
        bb_release(bus);
        return;
    }
    if (!bus.configured) return;
    for (unsigned i = 0; i < 11u; ++i) {
        wr32(bus.reg, kSavedRegs[i], bus.saved[i]);
    }
    bus.configured = false;
}

bool bus_xfer(I2cBus &bus, uint8_t reg, uint8_t &value, bool write)
{
    if (bus.useGpio) {
        return bb_xfer(bus, TB321FU_KTZ8866_ADDR, reg, value, write);
    }
    if (rd32(bus.reg, 0x40u) & 0x1001u) return false;
    const int rc = write ? geni_i2c_start_write(&bus.i2c, reg, value)
                         : geni_i2c_start_read(&bus.i2c, reg);
    if (rc != 0) return false;
    int result = GeniPending;
    for (unsigned phase = 0; phase < 3u && result == GeniPending; ++phase) {
        for (unsigned i = 0; i < 150u && result == GeniPending; ++i) {
            result = geni_i2c_poll(&bus.i2c);
            if (result == GeniPending) IODelay(20);
        }
        if (result == GeniPending) result = geni_i2c_timeout(&bus.i2c);
    }
    if (result != GeniDone) {
        if (!bus.failure) {
            bus.failure = (write ? 0x10000u : 0u) | ((uint32_t)reg << 8) | bus.i2c.error;
            bus.irq = bus.i2c.error_status;
        }
        return false;
    }
    if (!write) value = bus.i2c.data;
    return true;
}

struct EngineState {
    uint64_t phys;
    uint64_t pinBase;
    uint32_t seNum;
    uint32_t cbcrOff;
    uint32_t branch;
    uint32_t fw, ifDis, clk, scl, status, dma, tx, rx, gsi;
    uint32_t pins[2];
    uint32_t failure, irq;
    bool present;
    bool usedGpio;
    bool is12Bit;
    uint8_t devId;
    uint8_t devCtl;
    uint8_t savedLedEnable;
    bool hasLedEnable;
    uint32_t savedLevel;
    uint32_t curLevel;
};

IOLock *gBlLock = nullptr;
bool gBlEnabled = false;
bool gBlProbed = false;
volatile uint32_t gBlPanelOff = 0u;
uint32_t gBlSleeps = 0u;
uint32_t gBlWakes = 0u;
uint32_t gBlSets = 0u;
bool gBlPanelLevelUncertain = false;
thread_call_t gBlNativeCall = nullptr;
// Low word is the requested level. The high word distinguishes submissions
// that return to the same level while a previous attempt is still running.
uint64_t gBlNativeRequest = 0u;
uint32_t gBlNativeSets = 0u;
int gBlLastResult = 0;
uint32_t gBlVoteBefore = 0u;
uint32_t gBlVoteHeld = 0u;
uint32_t gBlVoteAfter = 0u;

// Ambient-light auto-brightness state (protected by gBlLock)
int gAutoEnabled = 0;
bool gAutoHasLux = false;
bool gAutoJumpNext = true;
uint32_t gAutoLastMlux = 0u;
uint32_t gAutoEmaMlux = 0u;
uint32_t gAutoBaseLevel = 0u;
uint32_t gAutoGoalLevel = 0u;
int32_t gAutoTrim = 0;
uint32_t gAutoSets = 0u;

static uint32_t clamp_auto_level(int32_t v)
{
    if (v < 40) return 40u;
    if (v > (int32_t)TB710FU_SY7758_MAX_LEVEL) return TB710FU_SY7758_MAX_LEVEL;
    return (uint32_t)v;
}

static void record_manual_trim_locked(uint32_t level)
{
    if (!gAutoEnabled || !gAutoHasLux || !gAutoBaseLevel) return;
    int32_t delta = (int32_t)level - (int32_t)gAutoBaseLevel;
    if (delta < -2800) delta = -2800;
    if (delta > 2800) delta = 2800;
    gAutoTrim = delta;
    gAutoGoalLevel = clamp_auto_level((int32_t)gAutoBaseLevel + gAutoTrim);
}

EngineState gEngines[1] = {
    {TB710FU_I2C10_BASE,
     TB710FU_TLMM_BASE + (uint64_t)TB710FU_GPIO_I2C10_SDA * TB710FU_TLMM_GPIO_STRIDE,
     10u, (TB710FU_GCC_WRAP2_SE2_CBCR - 0x1E000u),
     0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
     {0, 0}, 0, 0, false, false, true, 0, 0, 0, false, 0, 0},
};

constexpr unsigned kBlCount = 1u;

uint16_t ktz_code_from_logical(uint32_t level)
{
    if (level == 0u) return 0u;
    uint32_t scaled = (level * TB321FU_KTZ8866_MAX_LEVEL + (TB710FU_SY7758_MAX_LEVEL / 2u)) /
                      TB710FU_SY7758_MAX_LEVEL;
    if (scaled < 1u) scaled = 1u;
    return tb321fu_ktz8866_level_to_code(scaled);
}

uint32_t ktz_logical_from_code(uint16_t code)
{
    if (code == 0u) return 0u;
    uint32_t logical = ((uint32_t)code * TB710FU_SY7758_MAX_LEVEL + (TB321FU_KTZ8866_MAX_LEVEL / 2u)) /
                       TB321FU_KTZ8866_MAX_LEVEL;
    return tb710fu_backlight_clamp(logical < 1u ? 1u : logical);
}

IOLock *ensure_bl_lock(void)
{
    IOLock *lock = __atomic_load_n(&gBlLock, __ATOMIC_ACQUIRE);
    if (lock) return lock;
    IOLock *fresh = IOLockAlloc();
    if (!fresh) return nullptr;
    IOLock *expected = nullptr;
    if (!__atomic_compare_exchange_n(&gBlLock, &expected, fresh, false, __ATOMIC_ACQ_REL,
                                     __ATOMIC_ACQUIRE)) {
        IOLockFree(fresh);
        return expected;
    }
    return fresh;
}

bool ensure_ktz8866_linear(I2cBus &bus, uint8_t &cfg1Cached)
{
    const uint8_t target = tb321fu_ktz8866_linear_cfg1(cfg1Cached);
    if (cfg1Cached == target) return true;
    uint8_t val = target;
    if (!bus_xfer(bus, TB321FU_KTZ8866_REG_CFG1, val, true)) return false;
    cfg1Cached = target;
    return true;
}

bool read_ktz8866_code(I2cBus &bus, uint16_t &codeOut)
{
    uint8_t lsb = 0, msb = 0;
    if (!bus_xfer(bus, TB321FU_KTZ8866_REG_BRT_LSB, lsb, false)) return false;
    if (!bus_xfer(bus, TB321FU_KTZ8866_REG_BRT_MSB, msb, false)) return false;
    codeOut = (uint16_t)(((uint16_t)msb << 3) | (lsb & 0x07u));
    return true;
}

bool write_ktz8866_code(I2cBus &bus, uint16_t code)
{
    uint8_t lsb = 0, msb = 0;
    tb321fu_ktz8866_encode_brt(code, &lsb, &msb);
    if (!bus_xfer(bus, TB321FU_KTZ8866_REG_BRT_LSB, lsb, true)) return false;
    if (!bus_xfer(bus, TB321FU_KTZ8866_REG_BRT_MSB, msb, true)) return false;
    return true;
}

bool prepare_backlight_bus(EngineState &e, I2cBus &bus, bool tryGeni)
{
    bool busReady = false;
    if (tryGeni && map_bl_region(e.phys, TB710FU_I2C_SE_BYTES, bus.reg)) {
        e.fw = rd32(bus.reg, GENI_FW_REVISION);
        e.ifDis = rd32(bus.reg, GENI_IF_DISABLE);
        e.clk = rd32(bus.reg, GENI_CLK_CFG);
        e.scl = rd32(bus.reg, GENI_SCL_COUNTERS);
        e.status = rd32(bus.reg, 0x40u);
        e.dma = rd32(bus.reg, GENI_DMA_MODE);
        e.tx = rd32(bus.reg, GENI_TX_FIFO_STATUS);
        e.rx = rd32(bus.reg, GENI_RX_FIFO_STATUS);
        e.gsi = rd32(bus.reg, 0xE18u);

        const bool geniUsable = (((e.fw >> 8) & 0xFFu) == GENI_PROTO_I2C) &&
                                ((e.ifDis & 1u) == 0u) && ((e.clk & 1u) != 0u) &&
                                (e.scl != 0u) && ((e.status & 0x1001u) == 0u) &&
                                (e.dma == 0u) && (e.gsi == 0u) &&
                                (GENI_TX_FIFO_WORDS(e.tx) == 0u) &&
                                (GENI_RX_FIFO_WORDS(e.rx) == 0u);
        if (geniUsable && bus_prepare_geni(bus)) {
            busReady = true;
            e.usedGpio = false;
        }
    }

    if (!busReady) {
        /* TB710FU i2c6/i2c2 have FIFO_IF_DISABLE=1: fall back cleanly to open-drain
         * TLMM GPIO bit-bang I2C on GPIO 56/57 (i2c6) and GPIO 40/41 (i2c2). */
        unmap_bl_region(bus.reg);
        if (bb_prepare(bus, e.pinBase, e.pins)) {
            busReady = true;
            e.usedGpio = true;
        }
    }

    return busReady;
}

int apply_panel_level(bool wrapOk, bool seReady, uint32_t level)
{
    I2cBus bus{};
    if (!prepare_backlight_bus(gEngines[0], bus, wrapOk && seReady)) {
        return -EIO;
    }
    const uint16_t code = ktz_code_from_logical(level);
    uint16_t prevCode = 0, actual = 0;
    int rc = -EIO;
    if (read_ktz8866_code(bus, prevCode) &&
        ensure_ktz8866_linear(bus, gEngines[0].devCtl) &&
        write_ktz8866_code(bus, code) &&
        read_ktz8866_code(bus, actual) && actual == code) {
        gEngines[0].curLevel = level;
        gEngines[0].savedLevel = level;
        gBlPanelLevelUncertain = false;
        rc = 0;
    } else {
        (void)write_ktz8866_code(bus, prevCode);
        if (!read_ktz8866_code(bus, actual) || actual != prevCode) {
            gBlPanelLevelUncertain = true;
            BL_LOG("panel brightness rollback failed\n");
        }
    }
    gEngines[0].failure = bus.failure;
    gEngines[0].irq = bus.irq;
    bus_release(bus);
    unmap_bl_region(bus.reg);
    return rc;
}

bool panel_level_supported()
{
    return gBlEnabled && gEngines[0].present && gEngines[0].savedLevel > 0u;
}

enum BlOp { kOpProbe, kOpPowerOff, kOpPowerOn, kOpSetLevel, kOpPanelLevel };

int run_backlight_op(BlOp op, uint32_t reqLevel)
{
    BlRegion wrapper{}, branches{};
    if (!map_bl_region(TB710FU_GCC_WRAP1_CBCR_BASE, 0x1000u, wrapper) ||
        !map_bl_region(TB710FU_GCC_WRAP2_SE2_CBCR_BASE, 0x1000u, branches)) {
        unmap_bl_region(wrapper);
        unmap_bl_region(branches);
        return -12;
    }

    const uint32_t wanted = TB710FU_GCC_QUP2_SE2_VOTE_MASK;
    const uint32_t before = tb321fu_qup2_vote_update(wanted, wanted);
    gBlVoteBefore = before;
    const uint32_t added = (before != UINT32_MAX) ? (wanted & ~before) : 0u;
    gBlVoteHeld = (before != UINT32_MAX) ? (before | wanted) : UINT32_MAX;

    bool wrapOk = false;
    bool seReady = false;
    if (before != UINT32_MAX) {
        const uint32_t wrapOffs[3] = {0x294u, 0x290u, 0x28Cu};
        for (unsigned retry = 0; retry < 25u; ++retry) {
            wrapOk = true;
            for (unsigned i = 0; i < 3u; ++i) {
                const uint32_t v = rd32(wrapper, wrapOffs[i]);
                const bool hwGate = (i >= 1u) && ((v & 2u) != 0u);
                if (v == UINT32_MAX || ((v & TB710FU_GCC_BRANCH_OFF) && !hwGate)) wrapOk = false;
            }
            gEngines[0].branch = rd32(branches, gEngines[0].cbcrOff);
            seReady = (gEngines[0].branch != UINT32_MAX) &&
                      ((gEngines[0].branch & TB710FU_GCC_BRANCH_OFF) == 0u);
            if (wrapOk && seReady) break;
            IODelay(1000);
        }
    }

    int result = op == kOpPanelLevel ? apply_panel_level(wrapOk, seReady, reqLevel) : 0;
    unsigned found = 0u;
    unsigned acted = 0u;

    for (unsigned i = 0; op != kOpPanelLevel && i < kBlCount; ++i) {
        auto &e = gEngines[i];
        if (op != kOpProbe && !e.present) continue;

        I2cBus bus{};
        const bool busReady = prepare_backlight_bus(e, bus, wrapOk && seReady);

        if (busReady) {
            if (op == kOpProbe) {
                uint8_t cfg1 = 0, blEn = 0;
                uint16_t code = 0;
                if (bus_xfer(bus, TB321FU_KTZ8866_REG_CFG1, cfg1, false) &&
                    bus_xfer(bus, TB321FU_KTZ8866_REG_BL_EN, blEn, false) &&
                    read_ktz8866_code(bus, code)) {
                    e.devId = TB321FU_KTZ8866_ADDR;
                    e.devCtl = cfg1;
                    e.is12Bit = true;
                    e.savedLedEnable = blEn;
                    e.hasLedEnable = true;
                    const uint32_t lvl = ktz_logical_from_code(code);
                    e.curLevel = lvl;
                    e.savedLevel = lvl ? lvl : tb710fu_backlight_level_for_percent(50u);
                    e.present = true;
                    ++found;
                    BL_LOG("se=%u ktz8866 cfg1=0x%02x bl_en=0x%02x code=%u logical=%u\n",
                           e.seNum, (unsigned)cfg1, (unsigned)blEn, (unsigned)code, lvl);
                }
            } else if (op == kOpPowerOff) {
                uint16_t curCode = 0;
                if (!gBlPanelLevelUncertain && e.savedLevel > 0u &&
                    read_ktz8866_code(bus, curCode) && curCode > 0u) {
                    e.savedLevel = ktz_logical_from_code(curCode);
                }
                bool ok = write_ktz8866_code(bus, 0u);
                uint8_t offEn = (uint8_t)(e.savedLedEnable & ~TB321FU_KTZ8866_BL_EN_BIT);
                ok = bus_xfer(bus, TB321FU_KTZ8866_REG_BL_EN, offEn, true) && ok;
                if (ok) {
                    e.curLevel = 0u;
                    ++acted;
                }
            } else if (op == kOpPowerOn) {
                uint8_t en = (uint8_t)(e.savedLedEnable | TB321FU_KTZ8866_BL_EN_BIT | TB321FU_KTZ8866_SINKS_MASK);
                bool ok = ensure_ktz8866_linear(bus, e.devCtl);
                ok = bus_xfer(bus, TB321FU_KTZ8866_REG_BL_EN, en, true) && ok;
                if (e.savedLevel > 0u) {
                    IODelay(5000);
                    ok = write_ktz8866_code(bus, ktz_code_from_logical(e.savedLevel)) && ok;
                }
                if (ok) {
                    e.curLevel = e.savedLevel;
                    ++acted;
                }
            } else if (op == kOpSetLevel) {
                const uint32_t clamped = tb710fu_backlight_clamp(reqLevel);
                const uint16_t code = ktz_code_from_logical(clamped);
                bool ok = ensure_ktz8866_linear(bus, e.devCtl);
                if (clamped > 0u) {
                    e.savedLevel = clamped;
                    uint8_t en = (uint8_t)(e.savedLedEnable | TB321FU_KTZ8866_BL_EN_BIT | TB321FU_KTZ8866_SINKS_MASK);
                    ok = bus_xfer(bus, TB321FU_KTZ8866_REG_BL_EN, en, true) && ok;
                }
                if (write_ktz8866_code(bus, code) && ok) {
                    e.curLevel = clamped;
                    if (clamped == 0u) {
                        uint8_t offEn = (uint8_t)(e.savedLedEnable & ~TB321FU_KTZ8866_BL_EN_BIT);
                        (void)bus_xfer(bus, TB321FU_KTZ8866_REG_BL_EN, offEn, true);
                    }
                    ++acted;
                }
            }
            e.failure = bus.failure;
            e.irq = bus.irq;
            bus_release(bus);
        }
        unmap_bl_region(bus.reg);
    }

    if (op == kOpPowerOn && acted == kBlCount) gBlPanelLevelUncertain = false;
    if (op == kOpProbe && found == 0u) result = -19;
    if (op != kOpProbe && op != kOpPanelLevel && acted == 0u) result = -5;

    if (added) {
        (void)tb321fu_qup2_vote_update(added, 0u);
    }
    gBlVoteAfter = tb321fu_qup2_vote_update(0u, 0u);
    unmap_bl_region(wrapper);
    unmap_bl_region(branches);
    return result;
}

int set_panel_level_locked(uint32_t level)
{
    if (!level || level > TB710FU_SY7758_MAX_LEVEL) return EINVAL;
    if (!panel_level_supported()) return ENXIO;
    if (tb710fu_backlight_is_off()) {
        for (auto &engine : gEngines) engine.savedLevel = level;
    } else {
        gBlLastResult = run_backlight_op(kOpPanelLevel, level);
        if (gBlLastResult) return -gBlLastResult;
    }
    ++gBlSets;
    return 0;
}

void apply_native_brightness(thread_call_param_t, thread_call_param_t)
{
    IOLock *lock = ensure_bl_lock();
    if (!lock) return;
    IOLockLock(lock);
    uint64_t request = __atomic_load_n(&gBlNativeRequest, __ATOMIC_ACQUIRE);
    const uint32_t level = static_cast<uint32_t>(request);
    if (level) {
        if (set_panel_level_locked(level) == 0) {
            record_manual_trim_locked(level);
            __atomic_add_fetch(&gBlNativeSets, 1u, __ATOMIC_RELAXED);
        } else {
            // A failed attempt only clears its own target so a repeated
            // request can try again without discarding a newer submission.
            const uint64_t cleared = request & ~uint64_t(UINT32_MAX);
            __atomic_compare_exchange_n(&gBlNativeRequest, &request, cleared, false,
                                        __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
        }
    }
    IOLockUnlock(lock);
}

} /* namespace */

extern "C" void tb710fu_backlight_init(void)
{
    int enabled = 1;
    PE_parse_boot_argn("tb710fu-backlight", &enabled, sizeof(enabled));
    if (enabled == 0) {
        BL_LOG("disabled (tb710fu-backlight=0)\n");
        return;
    }
    IOLock *lock = ensure_bl_lock();
    if (!lock) return;
    IOLockLock(lock);
    if (!gBlProbed) {
        gBlProbed = true;
        gBlLastResult = run_backlight_op(kOpProbe, 0u);
        gBlEnabled = (gBlLastResult == 0);
        for (unsigned i = 0; i < kBlCount; ++i) {
            const auto &e = gEngines[i];
            BL_LOG("se=%u mode=%s present=%u id=0x%02x ctl=0x%02x 12bit=%u led=0x%02x level=%u "
                   "pins=%x/%x branch=0x%08x fw=0x%08x if=0x%x clk=0x%x scl=0x%x err=0x%x\n",
                   e.seNum, e.usedGpio ? "gpio" : "geni", e.present ? 1u : 0u,
                   (unsigned)e.devId, (unsigned)e.devCtl, e.is12Bit ? 1u : 0u,
                   (unsigned)e.savedLedEnable, e.curLevel, e.pins[0], e.pins[1],
                   e.branch, e.fw, e.ifDis, e.clk, e.scl, e.failure);
        }
        BL_LOG("probe rc=%d enabled=%u votes=%x/%x/%x\n",
               gBlLastResult, gBlEnabled ? 1u : 0u, gBlVoteBefore, gBlVoteHeld, gBlVoteAfter);
    }
    IOLockUnlock(lock);
}

extern "C" bool tb710fu_backlight_power(bool on)
{
    IOLock *lock = ensure_bl_lock();
    if (!lock) return false;
    IOLockLock(lock);
    if (!gBlProbed) {
        int enabled = 1;
        PE_parse_boot_argn("tb710fu-backlight", &enabled, sizeof(enabled));
        if (enabled != 0) {
            gBlProbed = true;
            gBlLastResult = run_backlight_op(kOpProbe, 0u);
            gBlEnabled = (gBlLastResult == 0);
        }
    }
    if (!gBlEnabled) {
        IOLockUnlock(lock);
        return false;
    }
    const bool currentlyOff = (__atomic_load_n(&gBlPanelOff, __ATOMIC_ACQUIRE) != 0u);
    if (on && !currentlyOff) {
        IOLockUnlock(lock);
        return true;
    }
    if (!on && currentlyOff) {
        IOLockUnlock(lock);
        return true;
    }
    /* Physical SY7758 LEDs extinguish immediately on kOpPowerOff, so keep the
     * last rendered GOP scanout intact instead of painting 25.6 MiB solid black;
     * waking then shows the frame immediately without a lit-black flash. */
    gBlLastResult = run_backlight_op(on ? kOpPowerOn : kOpPowerOff, 0u);
    if (gBlLastResult == 0) {
        __atomic_store_n(&gBlPanelOff, on ? 0u : 1u, __ATOMIC_RELEASE);
        if (on) {
            ++gBlWakes;
            gAutoJumpNext = true;
        }
        else ++gBlSleeps;
        BL_LOG("power %s ok (sleeps=%u wakes=%u level=%u)\n",
               on ? "ON" : "OFF", gBlSleeps, gBlWakes, gEngines[0].curLevel);
    } else {
        BL_LOG("power %s FAILED rc=%d (err=%x)\n",
               on ? "ON" : "OFF", gBlLastResult, gEngines[0].failure);
    }
    const bool ok = (gBlLastResult == 0);
    IOLockUnlock(lock);
    return ok;
}

extern "C" bool tb710fu_backlight_is_off(void)
{
    return __atomic_load_n(&gBlPanelOff, __ATOMIC_ACQUIRE) != 0u;
}

extern "C" int tb710fu_backlight_set_level(uint32_t level)
{
    IOLock *lock = ensure_bl_lock();
    if (!lock) return -12;
    IOLockLock(lock);
    if (!gBlEnabled) {
        IOLockUnlock(lock);
        return -19;
    }
    gBlLastResult = run_backlight_op(kOpSetLevel, level);
    if (gBlLastResult == 0) {
        ++gBlSets;
        __atomic_store_n(&gBlPanelOff, level == 0u ? 1u : 0u, __ATOMIC_RELEASE);
    }
    const int rc = gBlLastResult;
    IOLockUnlock(lock);
    return rc;
}

extern "C" int tb710fu_backlight_panel_get(int *percent)
{
    IOLock *lock = ensure_bl_lock();
    if (!lock) return ENOMEM;
    IOLockLock(lock);
    int error = 0;
    if (!panel_level_supported()) {
        error = ENXIO;
    } else if (!tb710fu_backlight_is_off() && gBlPanelLevelUncertain) {
        error = EIO;
    } else {
        *percent = (int)tb710fu_backlight_percent_for_level(gEngines[0].savedLevel);
    }
    IOLockUnlock(lock);
    return error;
}

extern "C" int tb710fu_backlight_panel_set(int percent)
{
    if (percent < 1 || percent > 100) return EINVAL;
    if (IOUserClient::clientHasPrivilege(current_task(), kIOClientPrivilegeConsoleUser) != kIOReturnSuccess &&
        IOUserClient::clientHasPrivilege(current_task(), kIOClientPrivilegeAdministrator) != kIOReturnSuccess)
        return EPERM;

    IOLock *lock = ensure_bl_lock();
    if (!lock) return ENOMEM;
    IOLockLock(lock);
    const uint32_t level = tb710fu_backlight_level_for_percent((unsigned)percent);
    const int error = set_panel_level_locked(level);
    if (error == 0) record_manual_trim_locked(level);
    IOLockUnlock(lock);
    return error;
}

extern "C" void tb710fu_backlight_auto_enable(int enabled)
{
    IOLock *lock = ensure_bl_lock();
    if (!lock) return;
    IOLockLock(lock);
    gAutoEnabled = enabled ? 1 : 0;
    if (gAutoEnabled) gAutoJumpNext = true;
    IOLockUnlock(lock);
}

extern "C" int tb710fu_backlight_auto_get_enabled(void)
{
    IOLock *lock = ensure_bl_lock();
    if (!lock) return 0;
    IOLockLock(lock);
    const int v = gAutoEnabled;
    IOLockUnlock(lock);
    return v;
}

extern "C" void tb710fu_backlight_auto_lux(uint32_t milli_lux)
{
    IOLock *lock = ensure_bl_lock();
    if (!lock) return;
    IOLockLock(lock);
    gAutoLastMlux = milli_lux;
    if (!gAutoHasLux || gAutoJumpNext) {
        gAutoEmaMlux = milli_lux;
    } else {
        // Asymmetric EMA: 40% new weight on brightening, 25% on darkening for calm indoor feel
        const uint32_t w = (milli_lux > gAutoEmaMlux) ? 4u : 2u;
        gAutoEmaMlux = (uint32_t)(((uint64_t)gAutoEmaMlux * (10u - w) + (uint64_t)milli_lux * w) / 10u);
    }
    gAutoHasLux = true;
    const uint32_t base = tb710fu_backlight_level_for_mlux(gAutoEmaMlux);
    const uint32_t goal = clamp_auto_level((int32_t)base + gAutoTrim);
    const uint32_t cur = gEngines[0].savedLevel ? gEngines[0].savedLevel : base;
    const uint32_t diff = (goal > cur) ? (goal - cur) : (cur - goal);
    // Deadband of 40 levels (~1%) unless jumping immediately on wake or large swing
    if (gAutoJumpNext || !gAutoBaseLevel || diff >= 40u) {
        gAutoBaseLevel = base;
        gAutoGoalLevel = goal;
    }
    if (gAutoEnabled && gAutoJumpNext && panel_level_supported() && !tb710fu_backlight_is_off()) {
        if (set_panel_level_locked(gAutoGoalLevel) == 0) {
            ++gAutoSets;
            gAutoJumpNext = false;
        }
    }
    IOLockUnlock(lock);
}

extern "C" bool tb710fu_backlight_auto_tick(void)
{
    IOLock *lock = ensure_bl_lock();
    if (!lock) return false;
    IOLockLock(lock);
    if (!gAutoEnabled || !gAutoHasLux || !gAutoGoalLevel || !panel_level_supported() || tb710fu_backlight_is_off()) {
        IOLockUnlock(lock);
        return false;
    }
    const uint32_t cur = gEngines[0].savedLevel;
    const uint32_t goal = gAutoGoalLevel;
    if (!cur || cur == goal) {
        IOLockUnlock(lock);
        return false;
    }
    uint32_t next = goal;
    if (!gAutoJumpNext) {
        const uint32_t dist = (goal > cur) ? (goal - cur) : (cur - goal);
        uint32_t step = dist / 4u;
        if (step < 24u) step = 24u;
        if (step > 140u) step = 140u;
        if (dist <= step) {
            next = goal;
        } else {
            next = (goal > cur) ? (cur + step) : (cur - step);
        }
    }
    if (set_panel_level_locked(next) == 0) {
        ++gAutoSets;
        gAutoJumpNext = false;
    }
    const bool more = (gEngines[0].savedLevel != goal);
    IOLockUnlock(lock);
    return more;
}

extern "C" void tb710fu_backlight_auto_get_info(uint32_t *out_mlux, int32_t *out_trim,
                                                uint32_t *out_goal, uint32_t *out_cur)
{
    IOLock *lock = ensure_bl_lock();
    if (!lock) return;
    IOLockLock(lock);
    if (out_mlux) *out_mlux = gAutoLastMlux;
    if (out_trim) *out_trim = gAutoTrim;
    if (out_goal) *out_goal = gAutoGoalLevel;
    if (out_cur)  *out_cur  = gEngines[0].savedLevel;
    IOLockUnlock(lock);
}

extern "C" bool tb710fu_backlight_start_native(int *percent)
{
    int mode = 1;
    PE_parse_boot_argn("tb710fu-backlight", &mode, sizeof(mode));
    if (mode < 2 || tb710fu_backlight_panel_get(percent) != 0) return false;
    IOLockLock(gBlLock);
    if (!__atomic_load_n(&gBlNativeCall, __ATOMIC_ACQUIRE)) {
        const auto call = thread_call_allocate_with_options(apply_native_brightness, nullptr,
            THREAD_CALL_PRIORITY_KERNEL, THREAD_CALL_OPTIONS_ONCE);
        __atomic_store_n(&gBlNativeCall, call, __ATOMIC_RELEASE);
    }
    const bool ready = gBlNativeCall != nullptr;
    IOLockUnlock(gBlLock);
    return ready;
}

extern "C" void tb710fu_backlight_submit_native(uint64_t bits)
{
    const auto call = __atomic_load_n(&gBlNativeCall, __ATOMIC_ACQUIRE);
    if (!call) return;
    const uint32_t level = tb710fu_backlight_level_for_swap_nits(bits);
    if (!level) return;
    uint64_t previous = __atomic_load_n(&gBlNativeRequest, __ATOMIC_RELAXED);
    do {
        if (static_cast<uint32_t>(previous) == level) return;
        const uint32_t sequence = static_cast<uint32_t>(previous >> 32) + 1u;
        const uint64_t next = (uint64_t(sequence) << 32) | level;
        if (__atomic_compare_exchange_n(&gBlNativeRequest, &previous, next, true,
                                        __ATOMIC_RELEASE, __ATOMIC_RELAXED)) {
            thread_call_enter(call);
            return;
        }
    } while (true);
}

extern "C" void tb710fu_backlight_report(void)
{
    printf("TB710FU Backlight: enabled=%u off=%u rc=%d sleeps=%u wakes=%u sets=%u native=%u votes=%x/%x/%x\n",
           gBlEnabled ? 1u : 0u, (unsigned)__atomic_load_n(&gBlPanelOff, __ATOMIC_ACQUIRE),
           gBlLastResult, gBlSleeps, gBlWakes, gBlSets,
           __atomic_load_n(&gBlNativeSets, __ATOMIC_RELAXED), gBlVoteBefore, gBlVoteHeld, gBlVoteAfter);
    for (unsigned i = 0; i < kBlCount; ++i) {
        const auto &e = gEngines[i];
        printf("TB710FU Backlight:   se=%u mode=%s present=%u id=0x%02x ctl=0x%02x 12bit=%u "
               "led=0x%02x cur=%u saved=%u pins=%x/%x branch=%x fw=%x if=%x clk=%x scl=%x err=%x\n",
               e.seNum, e.usedGpio ? "gpio" : "geni", e.present ? 1u : 0u,
               (unsigned)e.devId, (unsigned)e.devCtl, e.is12Bit ? 1u : 0u,
               (unsigned)e.savedLedEnable, e.curLevel, e.savedLevel, e.pins[0], e.pins[1],
               e.branch, e.fw, e.ifDis, e.clk, e.scl, e.failure);
    }
}
