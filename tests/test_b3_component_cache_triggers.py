import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/b3-component-cache.yml"


class B3ComponentCacheTriggerTests(unittest.TestCase):
    def test_adt_and_b3_final_inputs_refresh_the_component_cache(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        for path in (
            "scripts/fdt_dump.py",
            "scripts/project_live_fdt_adt.py",
            "port/tb321fu/tools/verify/verify_adt.py",
            "port/tb321fu/tools/verify/check_adt_identity.py",
            ".github/workflows/b3-component-cache.yml",
            ".github/workflows/b3-final-candidate.yml",
        ):
            self.assertIn(f"'{path}'", workflow)

    def test_all_component_producer_workflows_refresh_the_cache(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        for name in (
            "TB321FU UEFI Build",
            "TB321FU macOS 27 kernel",
            "TB321FU macOS 27 Data seed and userdata root image",
        ):
            self.assertIn(f'"{name}"', workflow)
        self.assertIn("TRIGGER_WORKFLOW_NAME", workflow)
        self.assertIn("TRIGGER_RUN_ID", workflow)

    def test_workflow_run_artifact_selection_is_type_matched(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('uefi_preferred="$TRIGGER_RUN_ID"', workflow)
        self.assertIn('prelink_preferred="$TRIGGER_RUN_ID"', workflow)
        self.assertIn('seed_preferred="$TRIGGER_RUN_ID"', workflow)
        self.assertIn('artifact_exists_for_run "$TRIGGER_RUN_ID" "tb321fu-prelink-$TRIGGER_RUN_ID"', workflow)
        self.assertIn('artifact_exists_for_run "$TRIGGER_RUN_ID" "tb321fu-data-seed-$TRIGGER_RUN_ID"', workflow)
        self.assertIn('resolve_artifact uefi.yml tb321fu-uefi "$INPUT_UEFI_RUN_ID" "$uefi_preferred"', workflow)
        self.assertIn('resolve_artifact macos-kernel.yml tb321fu-prelink "$INPUT_PRELINK_RUN_ID" "$prelink_preferred"', workflow)
        self.assertIn('resolve_artifact macos-userdata.yml tb321fu-data-seed "$INPUT_DATA_SEED_RUN_ID" "$seed_preferred"', workflow)


if __name__ == "__main__":
    unittest.main()
