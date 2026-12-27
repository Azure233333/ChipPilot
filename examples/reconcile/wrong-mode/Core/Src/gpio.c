#include "main.h"
void MX_GPIO_Init(void)
{
    GPIO_InitTypeDef GPIO_InitStruct = {0};
    GPIO_InitStruct.Pin = PROBE_OUT_Pin;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStruct.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(PROBE_OUT_GPIO_Port, &GPIO_InitStruct);

    GPIO_InitStruct.Pin = PROBE_IN_Pin;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP; /* Intentional PB1 error for static review only. */
    GPIO_InitStruct.Pull = GPIO_PULLDOWN;
    HAL_GPIO_Init(PROBE_IN_GPIO_Port, &GPIO_InitStruct);
}
