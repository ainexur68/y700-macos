#ifndef TB321FU_PSCI_ARGS_H
#define TB321FU_PSCI_ARGS_H

/*
 * ArmMonitorLib forwards all ARM_MONITOR_ARGS fields to the SMC/HVC conduit.
 * Always initialize the complete register block: x0-x17, not just x0-x3.
 * This macro intentionally accepts both EDK2 ARM_MONITOR_ARGS and the
 * host-test mirror struct, keeping the ABI rule testable without EDK2 headers.
 */
#define TB321FU_PSCI_ZERO_ARGS(Args) do { \
  (Args).Arg0 = 0;  (Args).Arg1 = 0;  (Args).Arg2 = 0;  (Args).Arg3 = 0; \
  (Args).Arg4 = 0;  (Args).Arg5 = 0;  (Args).Arg6 = 0;  (Args).Arg7 = 0; \
  (Args).Arg8 = 0;  (Args).Arg9 = 0;  (Args).Arg10 = 0; (Args).Arg11 = 0; \
  (Args).Arg12 = 0; (Args).Arg13 = 0; (Args).Arg14 = 0; (Args).Arg15 = 0; \
  (Args).Arg16 = 0; (Args).Arg17 = 0; \
} while (0)

#define TB321FU_PSCI_SET_ARGS(Args, FunctionId, FirstArgument) do { \
  TB321FU_PSCI_ZERO_ARGS (Args); \
  (Args).Arg0 = (FunctionId); \
  (Args).Arg1 = (FirstArgument); \
} while (0)

#endif
