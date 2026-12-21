// SPDX-License-Identifier: BSD-2-Clause-Patent
// Weak fallback stubs for optional Stage 3/4 subsystem hooks (ADSP, Audio,
// Sensors, Camera, Wi-Fi, Bluetooth, Iris33). On arm64e static kernel links,
// __attribute__((weak_import)) alone fails ld when the defining archive is
// intentionally omitted from CONFIG_XNU_EXTRA_LD_ARCHIVES. Each weak definition
// below is automatically overridden once the corresponding Stage 3/4 archive
// is linked in.
#include <stddef.h>
#include <stdint.h>

extern "C" {

__attribute__((weak)) void tb710fu_audio_meta_init(void) __asm__("__GLOBAL__sub_I_Tb710fuAudioService.cpp");
__attribute__((weak)) void tb710fu_audio_meta_init(void) {}
__attribute__((weak)) void tb710fu_audio_start(void) {}
__attribute__((weak)) void tb710fu_audio_report(void) {}

__attribute__((weak)) void tb710fu_adsp_probe(void) {}
__attribute__((weak)) void tb710fu_adsp_report(void) {}

__attribute__((weak)) void tb710fu_bluetooth_probe(void) {}
__attribute__((weak)) void tb710fu_camera_start(void) {}
__attribute__((weak)) void tb710fu_sensors_start(void) {}

__attribute__((weak)) void tb710fu_wifi_probe(void) {}
__attribute__((weak)) void tb710fu_wifi_cdc_command(const char *) {}

__attribute__((weak)) int tb710fu_iris_validate_boot_firmware(void) { return -1; }
__attribute__((weak)) void tb710fu_iris_query_pas(void) {}
__attribute__((weak)) void tb710fu_iris_check_hfi_bootstrap(void) {}
__attribute__((weak)) int tb710fu_iris_prepare_rails(void) { return -1; }
__attribute__((weak)) int tb710fu_iris_exercise_clocks(void) { return -1; }
__attribute__((weak)) void tb710fu_iris33_start(void) {}
__attribute__((weak)) unsigned tb710fu_iris33_report(char *, size_t) { return 0; }
__attribute__((weak)) void tb710fu_iris_inspect_smmu(uintptr_t, void (*)(const char *, ...)) {}

__attribute__((weak)) int tb710fu_fw_open_addon_path(const char *, void **, uint64_t *) { return -2; }
__attribute__((weak)) int tb710fu_fw_read(void *, uint64_t, void *, size_t) { return -1; }
__attribute__((weak)) void tb710fu_fw_close(void *) {}

__attribute__((weak)) void *tb710fu_power_link_acquire(const char *, uint32_t, uint32_t, const void *, void *)
{
    return nullptr;
}
__attribute__((weak)) int tb710fu_power_link_send(void *, const void *, uint32_t) { return -1; }

} // extern "C"
