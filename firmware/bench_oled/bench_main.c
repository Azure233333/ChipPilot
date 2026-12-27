/* ChipPilot F103 + 4-pin OLED minimal bench test.
 *
 * Hardware: STM32F103C8T6 (Blue Pill style), 4-pin I2C OLED, ST-Link/V2.
 * No USB-TTL and no ChipPilot serial protocol are required.
 *
 *   OLED: VCC=3V3, GND=GND, SCL=PB6, SDA=PB7
 *   Loop: PB0 -- 1k -- PB1   (matches old-firmware / JP1 1-2)
 *         PB0 -- 1k -- PA7   (matches new-firmware / JP1 2-3)
 *   ST-Link: SWDIO=PA13, SWCLK=PA14, GND, 3V3 (flash only)
 *
 * The display refreshes every ~0.45 s. PB1/PA7 are pulled down internally;
 * a PASS means the pin followed PB0 low then high, OPEN means it stayed low.
 * The PC13 LED toggles as a heartbeat once the OLED is found; it blinks
 * quickly while the display is not answering (then retries every ~4 s).
 *
 * Bare metal: 8 MHz HSI, no HAL/Cube dependency. THIS IS A BENCH TEST IMAGE,
 * not the v0.3 ChipPilot protocol firmware.
 */

#include "regs.h"
#include "oled.h"

/* ---------------------------------------------------------------- startup */

extern uint32_t _estack;
extern uint32_t _sidata;
extern uint32_t _sdata;
extern uint32_t _edata;
extern uint32_t _sbss;
extern uint32_t _ebss;

int main(void);
void Reset_Handler(void);
void Default_Handler(void);

__attribute__((section(".isr_vector"), used))
const uint32_t g_vectors[16] = {
    [0] = (uint32_t)&_estack,
    [1] = (uint32_t)Reset_Handler,
    [2] = (uint32_t)Default_Handler,   /* NMI */
    [3] = (uint32_t)Default_Handler,   /* HardFault */
    [4] = (uint32_t)Default_Handler,   /* MemManage */
    [5] = (uint32_t)Default_Handler,   /* BusFault */
    [6] = (uint32_t)Default_Handler,   /* UsageFault */
    [7] = 0U, [8] = 0U, [9] = 0U, [10] = 0U,
    [11] = (uint32_t)Default_Handler,  /* SVCall */
    [12] = (uint32_t)Default_Handler,  /* DebugMon */
    [13] = 0U,
    [14] = (uint32_t)Default_Handler,  /* PendSV */
    [15] = (uint32_t)Default_Handler   /* SysTick */
};

void Default_Handler(void)
{
    for (;;) {
    }
}

void Reset_Handler(void)
{
    uint32_t *src = &_sidata;
    uint32_t *dst = &_sdata;

    while (dst < &_edata) {
        *dst++ = *src++;
    }
    dst = &_sbss;
    while (dst < &_ebss) {
        *dst++ = 0U;
    }
    (void)main();
    for (;;) {
    }
}

/* --------------------------------------------------------------- time/GPIO */

void cp_delay_us(uint32_t us)
{
    uint32_t ticks = us * 8U;      /* SysTick runs at the 8 MHz HSI */
    uint32_t last;
    uint32_t now;
    uint32_t elapsed = 0U;

    if (ticks == 0U) {
        return;
    }
    last = CP_SYSTICK_VAL;
    while (elapsed < ticks) {
        now = CP_SYSTICK_VAL;
        if (now <= last) {
            elapsed += last - now;
        } else {
            elapsed += last + 8000U - now;
        }
        last = now;
    }
}

static void systick_init(void)
{
    CP_SYSTICK_LOAD = 7999U;       /* 8000 ticks = 1 ms at 8 MHz */
    CP_SYSTICK_VAL = 0U;
    CP_SYSTICK_CTRL = 5U;          /* CLKSOURCE=CPU, ENABLE, no interrupt */
}

static void leds_init_and_gpio(void)
{
    uint32_t value;

    CP_RCC_APB2ENR |= CP_RCC_IOPAEN | CP_RCC_IOPBEN | CP_RCC_IOPCEN;
    (void)CP_RCC_APB2ENR;
    cp_delay_us(20U);

    /* PB0 output push-pull 2 MHz; PB1 input pull-down; PB6/PB7 open-drain 50 MHz. */
    value = CP_GPIOB->CRL;
    value &= ~((0xFUL << 0) | (0xFUL << 4) | (0xFUL << 24) | (0xFUL << 28));
    value |= (0x2UL << 0) | (0x8UL << 4) | (0x7UL << 24) | (0x7UL << 28);
    CP_GPIOB->CRL = value;
    CP_GPIOB->ODR &= ~(CP_PB0 | CP_PB1);
    CP_GPIOB->ODR |= (CP_PB6 | CP_PB7);       /* release I2C lines */

    /* PA7 input pull-down. */
    value = CP_GPIOA->CRL;
    value &= ~(0xFUL << 28);
    value |= (0x8UL << 28);
    CP_GPIOA->CRL = value;
    CP_GPIOA->ODR &= ~CP_PA7;

    /* PC13 output push-pull 2 MHz; Blue Pill user LED is active-low. */
    value = CP_GPIOC->CRH;
    value &= ~(0xFUL << 20);
    value |= (0x2UL << 20);
    CP_GPIOC->CRH = value;
    CP_GPIOC->ODR |= CP_PC13;                /* LED off */
}

static void led_toggle(void)
{
    if ((CP_GPIOC->ODR & CP_PC13) != 0U) {
        CP_GPIOC->BRR = CP_PC13;
    } else {
        CP_GPIOC->BSRR = CP_PC13;
    }
}

/* ------------------------------------------------------------- loopback test */

typedef struct {
    uint8_t pb1_low;
    uint8_t pb1_high;
    uint8_t pa7_low;
    uint8_t pa7_high;
} bench_sample_t;

static void read_inputs(uint8_t *pb1, uint8_t *pa7)
{
    *pb1 = (uint8_t)((cp_gpio_read(CP_GPIOB, CP_PB1) != 0U) ? 1U : 0U);
    *pa7 = (uint8_t)((cp_gpio_read(CP_GPIOA, CP_PA7) != 0U) ? 1U : 0U);
}

static void sample_pins(bench_sample_t *s)
{
    CP_GPIOB->BRR = CP_PB0;                   /* drive low */
    cp_delay_ms(6U);
    read_inputs(&s->pb1_low, &s->pa7_low);

    CP_GPIOB->BSRR = CP_PB0;                  /* drive high */
    cp_delay_ms(6U);
    read_inputs(&s->pb1_high, &s->pa7_high);

    CP_GPIOB->BRR = CP_PB0;                   /* leave driver low */
}

static const char *classify(uint8_t low, uint8_t high)
{
    if (low == 0U && high == 1U) {
        return "PASS";
    }
    if (low == 0U && high == 0U) {
        return "OPEN";
    }
    if (low == 1U && high == 1U) {
        return "HIGH";
    }
    return "FAIL";
}

static char *copy_text(char *dst, const char *src)
{
    while (*src != '\0') {
        *dst++ = *src++;
    }
    *dst = '\0';
    return dst;
}

static void make_pin_line(char *out, const char *pin, uint8_t low, uint8_t high)
{
    char *p = out;
    const char *cls = classify(low, high);

    while (*pin != '\0') {
        *p++ = *pin++;
    }
    *p++ = ' ';
    while (*cls != '\0') {
        *p++ = *cls++;
    }
    *p++ = ' ';
    *p++ = 'L';
    *p++ = (char)('0' + (low != 0U ? 1 : 0));
    *p++ = ' ';
    *p++ = 'H';
    *p++ = (char)('0' + (high != 0U ? 1 : 0));
    *p = '\0';
}

/* --------------------------------------------------------------------- main */

int main(void)
{
    uint8_t addr;
    uint8_t show_page = 0U;
    uint32_t loops = 0U;

    systick_init();
    leds_init_and_gpio();
    cp_delay_ms(120U);
    addr = oled_scan_and_init();

    for (;;) {
        bench_sample_t s;
        char oled_line[16];
        char pin_line[24];

        sample_pins(&s);

        if (addr != 0U) {
            oled_text(0U, "CHIPPILOT");
            oled_text(1U, "F103 OLED BENCH");
            copy_text(oled_line, "OLED 0X3C OK");
            if ((addr & 0x7FU) == 0x3DU) {
                oled_line[8] = 'D';
            }
            oled_text(2U, oled_line);
            make_pin_line(pin_line, "PB1", s.pb1_low, s.pb1_high);
            oled_text(3U, pin_line);
            make_pin_line(pin_line, "PA7", s.pa7_low, s.pa7_high);
            oled_text(4U, pin_line);
            if (show_page == 0U) {
                oled_text(5U, "WIRE PB0 1K PB1");
                oled_text(6U, "OR PB0 1K PA7");
                oled_text(7U, "STLINK 3V3 GND");
            } else {
                oled_text(5U, "OLED 3V3 GND B6 B7");
                oled_text(6U, "I2C SCL PB6 SDA PB7");
                oled_text(7U, "STLINK SWD PA13 PA14");
            }
            oled_flush();
            led_toggle();                     /* heartbeats while display is alive */
            ++loops;
            if (loops >= 10U) {
                loops = 0U;
                show_page = (uint8_t)(show_page ^ 1U);
            }
        } else {
            /* Fast blink + retry: user can fix OLED wiring while powered down,
               reconnect, and the display should appear within a few seconds. */
            led_toggle();
            ++loops;
            if ((loops & 7U) == 0U) {
                addr = oled_scan_and_init();
            }
        }
        cp_delay_ms(450U);
    }
}
