#ifndef CP_BENCH_REGS_H
#define CP_BENCH_REGS_H

#include <stdint.h>

/* Minimal STM32F103C8 register access for the bench firmware.
   No Cube/HAL dependency, so the prebuilt image can be reproduced with only
   arm-none-eabi-gcc.  The chip is clocked from its 8 MHz HSI (reset default). */

typedef struct {
    volatile uint32_t CRL;
    volatile uint32_t CRH;
    volatile uint32_t IDR;
    volatile uint32_t ODR;
    volatile uint32_t BSRR;
    volatile uint32_t BRR;
    volatile uint32_t LCKR;
} cp_gpio_t;

#define CP_GPIOA ((cp_gpio_t *)0x40010800UL)
#define CP_GPIOB ((cp_gpio_t *)0x40010C00UL)
#define CP_GPIOC ((cp_gpio_t *)0x40011000UL)

#define CP_RCC_APB2ENR (*(volatile uint32_t *)0x40021018UL)
#define CP_RCC_IOPAEN (1UL << 2)
#define CP_RCC_IOPBEN (1UL << 3)
#define CP_RCC_IOPCEN (1UL << 4)

#define CP_SYSTICK_CTRL (*(volatile uint32_t *)0xE000E010UL)
#define CP_SYSTICK_LOAD (*(volatile uint32_t *)0xE000E014UL)
#define CP_SYSTICK_VAL (*(volatile uint32_t *)0xE000E018UL)

#define CP_PB0 (1UL << 0)
#define CP_PB1 (1UL << 1)
#define CP_PB6 (1UL << 6)
#define CP_PB7 (1UL << 7)
#define CP_PA7 (1UL << 7)
#define CP_PC13 (1UL << 13)

void cp_delay_us(uint32_t us);

static inline void cp_delay_ms(uint32_t ms)
{
    cp_delay_us(ms * 1000UL);
}

static inline void cp_gpio_high(cp_gpio_t *port, uint32_t mask)
{
    port->BSRR = mask;
}

static inline void cp_gpio_low(cp_gpio_t *port, uint32_t mask)
{
    port->BRR = mask;
}

static inline uint32_t cp_gpio_read(cp_gpio_t *port, uint32_t mask)
{
    return port->IDR & mask;
}

#endif
