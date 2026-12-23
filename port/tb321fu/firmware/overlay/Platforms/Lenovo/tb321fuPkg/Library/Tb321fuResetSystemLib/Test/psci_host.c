#include <assert.h>
#include <stdint.h>
#include <stdio.h>

#include "../Tb321fuPsciArgs.h"

typedef struct {
  uintptr_t Arg0, Arg1, Arg2, Arg3, Arg4, Arg5, Arg6, Arg7, Arg8;
  uintptr_t Arg9, Arg10, Arg11, Arg12, Arg13, Arg14, Arg15, Arg16, Arg17;
} HOST_MONITOR_ARGS;

static void
AssertZeroExceptFirstTwo(const HOST_MONITOR_ARGS *Args, uintptr_t FunctionId, uintptr_t FirstArgument)
{
  const uintptr_t Values[] = {
    Args->Arg0, Args->Arg1, Args->Arg2, Args->Arg3, Args->Arg4, Args->Arg5,
    Args->Arg6, Args->Arg7, Args->Arg8, Args->Arg9, Args->Arg10, Args->Arg11,
    Args->Arg12, Args->Arg13, Args->Arg14, Args->Arg15, Args->Arg16, Args->Arg17
  };
  size_t Index;
  assert(Values[0] == FunctionId);
  assert(Values[1] == FirstArgument);
  for (Index = 2; Index < sizeof(Values) / sizeof(Values[0]); Index++) {
    assert(Values[Index] == 0);
  }
}

static void
Poison(HOST_MONITOR_ARGS *Args)
{
  uintptr_t *Words = (uintptr_t *)Args;
  size_t Index;
  for (Index = 0; Index < 18; Index++) {
    Words[Index] = (uintptr_t)0xA5A5A5A5A5A5A5A5ULL;
  }
}

int
main(void)
{
  HOST_MONITOR_ARGS Args;

  Poison(&Args);
  TB321FU_PSCI_SET_ARGS(Args, (uintptr_t)0x84000009U, (uintptr_t)0);
  AssertZeroExceptFirstTwo(&Args, (uintptr_t)0x84000009U, 0);

  Poison(&Args);
  TB321FU_PSCI_SET_ARGS(Args, (uintptr_t)0x8400000AU, (uintptr_t)0xC4000012U);
  AssertZeroExceptFirstTwo(&Args, (uintptr_t)0x8400000AU, (uintptr_t)0xC4000012U);

  Poison(&Args);
  TB321FU_PSCI_SET_ARGS(Args, (uintptr_t)0xC4000012U, (uintptr_t)0);
  AssertZeroExceptFirstTwo(&Args, (uintptr_t)0xC4000012U, 0);

  Poison(&Args);
  TB321FU_PSCI_SET_ARGS(Args, (uintptr_t)0x84000008U, (uintptr_t)0);
  AssertZeroExceptFirstTwo(&Args, (uintptr_t)0x84000008U, 0);

  puts("TB321FU PSCI register ABI host tests: PASS");
  return 0;
}
