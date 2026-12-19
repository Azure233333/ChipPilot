#include "stm32f1xx_hal.h"
#include "cp_map.h"
#include "cp_probe.h"

volatile CP_Result cp_result = CP_IDLE;
volatile uint32_t cp_checks = 0;
static GPIO_PinState driven;
static uint32_t since;

void CP_GPIO_Init(void)
{
    GPIO_InitTypeDef cfg = {.Pin = 0U};
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();

    /* Configure both possible inputs before enabling the driver. */
    cfg.Mode = GPIO_MODE_INPUT;
    cfg.Pull = GPIO_PULLDOWN;
    cfg.Pin = CP_DEFAULT_PIN;
    HAL_GPIO_Init(CP_DEFAULT_PORT, &cfg);
    cfg.Pin = CP_ALT_PIN;
    HAL_GPIO_Init(CP_ALT_PORT, &cfg);

    HAL_GPIO_WritePin(CP_OUT_PORT, CP_OUT_PIN, GPIO_PIN_RESET);
    cfg.Pin = CP_OUT_PIN;
    cfg.Mode = GPIO_MODE_OUTPUT_PP;
    cfg.Pull = GPIO_NOPULL;
    cfg.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(CP_OUT_PORT, &cfg);
}

static void drive(GPIO_PinState state)
{
    driven = state;
    HAL_GPIO_WritePin(CP_OUT_PORT, CP_OUT_PIN, state);
    since = HAL_GetTick();
}

void CP_Start(void)
{
    cp_checks = 0U;
    drive(GPIO_PIN_RESET);
    cp_result = CP_RUNNING;
}

void CP_Poll(void)
{
    GPIO_PinState sampled;
    if (cp_result != CP_RUNNING ||
        (uint32_t)(HAL_GetTick() - since) < CP_SETTLE_MS) {
        return;
    }

    sampled = HAL_GPIO_ReadPin(CP_IN_PORT, CP_IN_PIN);
    ++cp_checks;
    if (sampled != driven) {
        cp_result = (driven == GPIO_PIN_SET) ? CP_HIGH_MISMATCH : CP_LOW_MISMATCH;
    } else if (cp_checks == CP_CHECK_COUNT) {
        cp_result = CP_PASS;
    } else {
        drive(driven == GPIO_PIN_RESET ? GPIO_PIN_SET : GPIO_PIN_RESET);
        return;
    }
    drive(GPIO_PIN_RESET);
}
