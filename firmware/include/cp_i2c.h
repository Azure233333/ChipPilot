#ifndef CP_I2C_H
#define CP_I2C_H
#include "stm32f1xx_hal.h"

typedef enum {
    CP_UNTESTED = 0, CP_ACK, CP_NO_ACK_OR_ERROR, CP_BUSY, CP_TIMEOUT, CP_BAD_ARGUMENT
} CP_BusResult;

/* Caller owns the initialized bus. Pass an unshifted 7-bit address. */
CP_BusResult CP_CheckAddress(I2C_HandleTypeDef *bus, uint16_t address7);
#endif
