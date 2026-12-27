#ifndef CP_FAKE_HAL_H
#define CP_FAKE_HAL_H
#include <stdint.h>
typedef struct { uint32_t Pin, Mode, Pull, Speed; } GPIO_InitTypeDef;
typedef enum { GPIO_PIN_RESET = 0, GPIO_PIN_SET } GPIO_PinState;
typedef struct { int id; } GPIO_TypeDef;
typedef struct { int id; } I2C_HandleTypeDef;
typedef enum { HAL_OK, HAL_ERROR, HAL_BUSY, HAL_TIMEOUT } HAL_StatusTypeDef;

extern GPIO_TypeDef port_a, port_b;
extern int clocks;
#define GPIOA (&port_a)
#define GPIOB (&port_b)
#define __HAL_RCC_GPIOA_CLK_ENABLE() (clocks |= 1)
#define __HAL_RCC_GPIOB_CLK_ENABLE() (clocks |= 2)
#define GPIO_PIN_0 1U
#define GPIO_PIN_1 2U
#define GPIO_PIN_7 128U
#define GPIO_MODE_INPUT 1U
#define GPIO_MODE_OUTPUT_PP 2U
#define GPIO_PULLDOWN 2U
#define GPIO_NOPULL 0U
#define GPIO_SPEED_FREQ_LOW 1U

uint32_t HAL_GetTick(void);
GPIO_PinState HAL_GPIO_ReadPin(GPIO_TypeDef *port, uint16_t pin);
void HAL_GPIO_WritePin(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState state);
void HAL_GPIO_Init(GPIO_TypeDef *port, GPIO_InitTypeDef *cfg);
HAL_StatusTypeDef HAL_I2C_IsDeviceReady(I2C_HandleTypeDef *bus, uint16_t addr,
                                        uint32_t trials, uint32_t timeout);
#endif
