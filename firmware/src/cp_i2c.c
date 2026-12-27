#include "cp_i2c.h"

CP_BusResult CP_CheckAddress(I2C_HandleTypeDef *bus, uint16_t address7)
{
    if (!bus || address7 < 0x08U || address7 > 0x77U) {
        return CP_BAD_ARGUMENT;
    }
    switch (HAL_I2C_IsDeviceReady(bus, (uint16_t)(address7 << 1), 2U, 20U)) {
    case HAL_OK:      return CP_ACK;
    case HAL_BUSY:    return CP_BUSY;
    case HAL_TIMEOUT: return CP_TIMEOUT;
    default:          return CP_NO_ACK_OR_ERROR;
    }
}
