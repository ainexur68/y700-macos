// SPDX-License-Identifier: BSD-2-Clause-Patent
// Fallback stubs for optional Stage 3/4 subsystem hooks (ADSP, Audio, Sensors,
// Camera, Wi-Fi, Bluetooth, Iris33) while their archives are omitted from
// CONFIG_XNU_EXTRA_LD_ARCHIVES. Must be strong definitions (not weak) because
// Apple ld emits LC_DYLD_CHAINED_FIXUPS weak-lookup imports for N_WEAK_DEF,
// which XnuPrelink rejects. Remove or guard each stub once its Stage 3/4
// archive is added to CONFIG_XNU_EXTRA_LD_ARCHIVES.
#include <stddef.h>
#include <stdint.h>

extern "C" {

void tb710fu_audio_meta_init(void) __asm__("__GLOBAL__sub_I_Tb710fuAudioService.cpp");
void tb710fu_audio_meta_init(void) {}
void tb710fu_audio_start(void) {}
void tb710fu_audio_report(void) {}

void tb710fu_adsp_probe(void) {}
void tb710fu_adsp_report(void) {}

void tb710fu_bluetooth_probe(void) {}
void tb710fu_camera_start(void) {}
void tb710fu_sensors_start(void) {}

void tb710fu_wifi_probe(void) {}
void tb710fu_wifi_cdc_command(const char *) {}

int tb710fu_iris_validate_boot_firmware(void) { return -1; }
void tb710fu_iris_query_pas(void) {}
void tb710fu_iris_check_hfi_bootstrap(void) {}
int tb710fu_iris_prepare_rails(void) { return -1; }
int tb710fu_iris_exercise_clocks(void) { return -1; }
void tb710fu_iris33_start(void) {}
unsigned tb710fu_iris33_report(char *, size_t) { return 0; }
void tb710fu_iris_inspect_smmu(uintptr_t, void (*)(const char *, ...)) {}

int tb710fu_fw_open_addon_path(const char *, void **, uint64_t *) { return -2; }
int tb710fu_fw_read(void *, uint64_t, void *, size_t) { return -1; }
void tb710fu_fw_close(void *) {}

void *tb710fu_power_link_acquire(const char *, uint32_t, uint32_t, const void *, void *)
{
    return nullptr;
}
int tb710fu_power_link_send(void *, const void *, uint32_t) { return -1; }

} // extern "C"
