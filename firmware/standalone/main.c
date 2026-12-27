#include "stm32f1xx_hal.h"
#include "cp_probe.h"
#include "cp_link.h"

#ifdef CP_ENABLE_I2C
#include "cp_i2c.h"
#include "cp_addresses.h"
volatile CP_BusResult cp_oled[2];
volatile CP_BusResult cp_sensor;
volatile HAL_StatusTypeDef cp_bus_init = HAL_BUSY;

static void check_bus_once(void)
{
    I2C_HandleTypeDef bus = {.Instance = I2C1};
    GPIO_InitTypeDef cfg = {.Pin = 0U};
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_I2C1_CLK_ENABLE();
    cfg.Mode = GPIO_MODE_AF_OD;
    cfg.Pin = GPIO_PIN_6 | GPIO_PIN_7;
    cfg.Speed = GPIO_SPEED_FREQ_HIGH;
    cfg.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(GPIOB, &cfg);
    bus.Init.ClockSpeed = 100000U;
    bus.Init.DutyCycle = I2C_DUTYCYCLE_2;
    bus.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    bus.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    bus.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    bus.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
    cp_bus_init = HAL_I2C_Init(&bus);
    if (cp_bus_init == HAL_OK) {
        HAL_Delay(100U);
        cp_oled[0] = CP_CheckAddress(&bus, CP_OLED_A);
        cp_oled[1] = CP_CheckAddress(&bus, CP_OLED_B);
        cp_sensor = CP_CheckAddress(&bus, CP_AHT20);
    }
}
#endif

void SysTick_Handler(void)
{
    HAL_IncTick();
}

int main(void)
{
#ifdef CP_ENABLE_I2C
    CP_Result last_seen = CP_IDLE;
#endif
    /* Standalone target starts at reset, using HSI. No external crystal required. */
    if (HAL_Init() != HAL_OK) {
        for (;;) {}
    }
    CP_GPIO_Init();
    CP_Link_Init();
    /* Preserve v0.1 boot behavior: run one loopback test right after reset. */
    CP_Start();
    for (;;) {
        CP_Poll();
        CP_Link_Poll();
#ifdef CP_ENABLE_I2C
        /* Optional v0.2 I2C address check after each completed loopback test. */
        if ((cp_result == CP_PASS || cp_result == CP_HIGH_MISMATCH || cp_result == CP_LOW_MISMATCH)
            && last_seen != cp_result) {
            check_bus_once();
        }
        last_seen = cp_result;
#endif
    }
}
