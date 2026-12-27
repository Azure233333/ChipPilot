/* Exercise real production C through an in-memory HAL, including GPIO init. */
#include <stdio.h>
#include <assert.h>
#include "cp_probe.h"
#include "cp_i2c.h"
#include "cp_map.h"

GPIO_TypeDef port_a = {1}, port_b = {2};
int clocks;
static GPIO_PinState level;
static unsigned init_mask, writes;
static uint32_t now;
static enum { WIRE_PB1, WIRE_PA7, OPEN, STUCK_HIGH } wire;
static HAL_StatusTypeDef i2c_status;
static unsigned i2c_calls;
static uint16_t expected_address;

void HAL_GPIO_Init(GPIO_TypeDef *port, GPIO_InitTypeDef *cfg)
{
    assert(clocks == 3);
    if (cfg->Mode == GPIO_MODE_INPUT) {
        assert(cfg->Pull == GPIO_PULLDOWN);
        if (port == GPIOB && cfg->Pin == GPIO_PIN_1) {
            init_mask |= 1U;
        } else {
            assert(port == GPIOA && cfg->Pin == GPIO_PIN_7);
            init_mask |= 2U;
        }
    } else {
        assert(init_mask == 3U && writes == 1U && level == GPIO_PIN_RESET);
        assert(port == GPIOB && cfg->Pin == GPIO_PIN_0);
        assert(cfg->Mode == GPIO_MODE_OUTPUT_PP && cfg->Pull == GPIO_NOPULL);
        assert(cfg->Speed == GPIO_SPEED_FREQ_LOW);
        init_mask |= 4U;
    }
}

void HAL_GPIO_WritePin(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState state)
{
    assert(port == GPIOB && pin == GPIO_PIN_0);
    ++writes;
    level = state;
}

GPIO_PinState HAL_GPIO_ReadPin(GPIO_TypeDef *port, uint16_t pin)
{
    int pb1 = port == GPIOB && pin == GPIO_PIN_1;
    int pa7 = port == GPIOA && pin == GPIO_PIN_7;
    assert(pb1 || pa7);
    assert((unsigned)level == cp_checks % 2U);
    if (wire == STUCK_HIGH) return GPIO_PIN_SET;
    if ((wire == WIRE_PB1 && pb1) || (wire == WIRE_PA7 && pa7)) return level;
    return GPIO_PIN_RESET;
}

uint32_t HAL_GetTick(void) { return now; }

HAL_StatusTypeDef HAL_I2C_IsDeviceReady(I2C_HandleTypeDef *bus, uint16_t addr,
                                        uint32_t trials, uint32_t timeout)
{
    assert(bus && addr == expected_address && trials == 2U && timeout == 20U);
    ++i2c_calls;
    return i2c_status;
}

static void check_run(const char *name, CP_Result expected, uint32_t count)
{
    uint32_t n;
    unsigned before;
    CP_Start();
    assert(cp_result == CP_RUNNING && cp_checks == 0U && level == GPIO_PIN_RESET);
    for (n = 0; n < count; ++n) {
        now += CP_SETTLE_MS - 1U;
        CP_Poll();
        assert(cp_checks == n && cp_result == CP_RUNNING);
        ++now;
        CP_Poll();
        assert(cp_checks == n + 1U);
    }
    assert(cp_result == expected && level == GPIO_PIN_RESET);
    before = writes;
    now += 100U;
    CP_Poll();
    assert(cp_result == expected && cp_checks == count && writes == before);
    printf("ok %-17s result=%d checks=%u\n", name, (int)cp_result, (unsigned)cp_checks);
}

static void check_i2c(void)
{
    I2C_HandleTypeDef bus = {1};
    assert(CP_CheckAddress(NULL, 0x38) == CP_BAD_ARGUMENT);
    assert(CP_CheckAddress(&bus, 0x78) == CP_BAD_ARGUMENT);
    assert(CP_CheckAddress(&bus, 0x01) == CP_BAD_ARGUMENT);
    assert(i2c_calls == 0U);
    expected_address = 0x70U;
    i2c_status = HAL_OK;
    assert(CP_CheckAddress(&bus, 0x38) == CP_ACK);
    expected_address = 0x78U;
    i2c_status = HAL_ERROR;
    assert(CP_CheckAddress(&bus, 0x3C) == CP_NO_ACK_OR_ERROR);
    expected_address = 0x7AU;
    i2c_status = HAL_TIMEOUT;
    assert(CP_CheckAddress(&bus, 0x3D) == CP_TIMEOUT);
    i2c_status = HAL_BUSY;
    assert(CP_CheckAddress(&bus, 0x3D) == CP_BUSY);
    assert(i2c_calls == 4U);
    puts("ok I2C addresses and status codes (mock)");
}

int main(void)
{
    CP_Poll();
    assert(cp_result == CP_IDLE && writes == 0U);
    CP_GPIO_Init();
    assert(init_mask == 7U);
#if EXPECT_ALT
    assert(CP_IN_PORT == GPIOA && CP_IN_PIN == GPIO_PIN_7);
    wire = WIRE_PA7;
#else
    assert(CP_IN_PORT == GPIOB && CP_IN_PIN == GPIO_PIN_1);
    wire = WIRE_PB1;
#endif
    check_run("loop", CP_PASS, 10);
    now = UINT32_MAX - 20U;
    check_run("tick wrap", CP_PASS, 10);
    wire = OPEN;
    check_run("open / stuck low", CP_HIGH_MISMATCH, 2);
    wire = STUCK_HIGH;
    check_run("stuck high", CP_LOW_MISMATCH, 1);
    wire = EXPECT_ALT ? WIRE_PB1 : WIRE_PA7;
    check_run("wrong route", CP_HIGH_MISMATCH, 2);
    wire = EXPECT_ALT ? WIRE_PA7 : WIRE_PB1;
    check_run("restart", CP_PASS, 10);
    check_i2c();
    return 0;
}
