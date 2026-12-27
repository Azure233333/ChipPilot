#ifndef CP_PROBE_H
#define CP_PROBE_H
#include <stdint.h>

typedef enum {
    CP_IDLE = 0,
    CP_RUNNING,
    CP_PASS,
    CP_LOW_MISMATCH,   /* drove low, sampled high */
    CP_HIGH_MISMATCH   /* drove high, sampled low */
} CP_Result;

#define CP_CHECK_COUNT 10U
#define CP_SETTLE_MS 50U

extern volatile CP_Result cp_result;
extern volatile uint32_t cp_checks;

void CP_GPIO_Init(void);
void CP_Start(void);
void CP_Poll(void);
#endif
