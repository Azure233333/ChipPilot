/* Minimal software-I2C SSD1306/SH1106 driver for the F103 bench firmware.
   Pins: PB6 = SCL, PB7 = SDA, both open-drain with the module's pull-ups.
   No HAL, no dynamic allocation. */

#include "regs.h"
#include "oled.h"
#include "font5x7.h"

#ifndef OLED_SH1106
#define OLED_SH1106 0
#endif

#define OLED_HALF_US 2U
#define OLED_CMD 0x00U
#define OLED_DATA 0x40U

static uint8_t g_oled_addr;
static uint8_t g_fb[8][128];

static void i2c_delay(void)
{
    cp_delay_us(OLED_HALF_US);
}

static void scl_high(void) { cp_gpio_high(CP_GPIOB, CP_PB6); }
static void scl_low(void)  { cp_gpio_low(CP_GPIOB, CP_PB6); }
static void sda_high(void) { cp_gpio_high(CP_GPIOB, CP_PB7); }
static void sda_low(void)  { cp_gpio_low(CP_GPIOB, CP_PB7); }

static void i2c_start(void)
{
    sda_high();
    scl_high();
    i2c_delay();
    sda_low();
    i2c_delay();
    scl_low();
    i2c_delay();
}

static void i2c_stop(void)
{
    scl_low();
    sda_low();
    i2c_delay();
    scl_high();
    i2c_delay();
    sda_high();
    i2c_delay();
}

/* Returns 0 when the slave acknowledged. */
static uint8_t i2c_write_byte(uint8_t value)
{
    uint8_t mask;
    uint8_t ack;

    for (mask = 0x80U; mask != 0U; mask >>= 1) {
        scl_low();
        if ((value & mask) != 0U) {
            sda_high();
        } else {
            sda_low();
        }
        i2c_delay();
        scl_high();
        i2c_delay();
    }
    scl_low();
    sda_high();
    i2c_delay();
    scl_high();
    i2c_delay();
    ack = (uint8_t)((cp_gpio_read(CP_GPIOB, CP_PB7) != 0U) ? 1U : 0U);
    scl_low();
    i2c_delay();
    return ack;
}

static void i2c_recover(void)
{
    uint8_t i;

    sda_high();
    scl_high();
    i2c_delay();
    for (i = 0U; i < 9U; ++i) {
        scl_low();
        i2c_delay();
        scl_high();
        i2c_delay();
    }
    i2c_stop();
}

static uint8_t i2c_ping(uint8_t addr7)
{
    uint8_t ack;

    i2c_start();
    ack = i2c_write_byte((uint8_t)(addr7 << 1));
    i2c_stop();
    return (uint8_t)(ack == 0U ? 1U : 0U);
}

static void oled_send_cmds(const uint8_t *cmds, uint32_t count)
{
    uint32_t i;

    i2c_start();
    if (i2c_write_byte((uint8_t)(g_oled_addr << 1)) != 0U) {
        i2c_stop();
        return;
    }
    (void)i2c_write_byte(OLED_CMD);
    for (i = 0U; i < count; ++i) {
        (void)i2c_write_byte(cmds[i]);
    }
    i2c_stop();
}

static void oled_send_data(const uint8_t *data, uint32_t count)
{
    uint32_t i;

    i2c_start();
    if (i2c_write_byte((uint8_t)(g_oled_addr << 1)) != 0U) {
        i2c_stop();
        return;
    }
    (void)i2c_write_byte(OLED_DATA);
    for (i = 0U; i < count; ++i) {
        (void)i2c_write_byte(data[i]);
    }
    i2c_stop();
}

static uint8_t font_index(char c)
{
    if (c >= 'a' && c <= 'z') {
        c = (char)(c - 'a' + 'A');
    }
    if (c >= '0' && c <= '9') {
        return (uint8_t)(1U + (uint8_t)(c - '0'));
    }
    if (c >= 'A' && c <= 'Z') {
        return (uint8_t)(11U + (uint8_t)(c - 'A'));
    }
    return 0U;
}

uint8_t oled_address(void)
{
    return g_oled_addr;
}

uint8_t oled_scan_and_init(void)
{
#if OLED_SH1106
    static const uint8_t init_sh1106[] = {
        0xAEU, 0xD5U, 0x80U, 0xA8U, 0x3FU, 0xD3U, 0x00U, 0x40U,
        0xADU, 0x8BU, 0x32U, 0xA1U, 0xC8U, 0xDAU, 0x12U, 0x81U,
        0xCFU, 0xD9U, 0xF1U, 0xDBU, 0x40U, 0xA4U, 0xA6U, 0x2EU,
        0xAFU
    };
#else
    static const uint8_t init_ssd1306[] = {
        0xAEU, 0xD5U, 0x80U, 0xA8U, 0x3FU, 0xD3U, 0x00U, 0x40U,
        0x8DU, 0x14U, 0x20U, 0x02U, 0xA1U, 0xC8U, 0xDAU, 0x12U,
        0x81U, 0xCFU, 0xD9U, 0xF1U, 0xDBU, 0x30U, 0xA4U, 0xA6U,
        0x2EU, 0xAFU
    };
#endif
    uint8_t addr = 0U;

    i2c_recover();
    if (i2c_ping(0x3CU) != 0U) {
        addr = 0x3CU;
    } else if (i2c_ping(0x3DU) != 0U) {
        addr = 0x3DU;
    }
    if (addr == 0U) {
        g_oled_addr = 0U;
        return 0U;
    }

    g_oled_addr = addr;
    cp_delay_ms(80U);
#if OLED_SH1106
    oled_send_cmds(init_sh1106, (uint32_t)sizeof(init_sh1106));
#else
    oled_send_cmds(init_ssd1306, (uint32_t)sizeof(init_ssd1306));
#endif
    oled_clear();
    oled_flush();
    return addr;
}

void oled_clear(void)
{
    uint8_t page;
    uint8_t col;

    for (page = 0U; page < 8U; ++page) {
        for (col = 0U; col < 128U; ++col) {
            g_fb[page][col] = 0U;
        }
    }
}

void oled_text(uint8_t row, const char *text)
{
    uint8_t col = 0U;
    uint8_t glyph;
    uint8_t i;

    if (row >= 8U || text == 0) {
        return;
    }
    for (i = 0U; i < 128U; ++i) {
        g_fb[row][i] = 0U;
    }
    while (*text != '\0' && (uint32_t)col + 6U <= 128U) {
        glyph = font_index(*text);
        for (i = 0U; i < 5U; ++i) {
            g_fb[row][col + i] = cp_font5x7[glyph][i];
        }
        /* one blank spacing column already cleared above */
        col = (uint8_t)(col + 6U);
        ++text;
    }
}

void oled_flush(void)
{
    uint8_t page;
#if OLED_SH1106
    const uint8_t col_offset = 2U;
#else
    const uint8_t col_offset = 0U;
#endif

    for (page = 0U; page < 8U; ++page) {
        uint8_t cmd[3];
        cmd[0] = (uint8_t)(0xB0U | page);
        cmd[1] = (uint8_t)(0x00U | (col_offset & 0x0FU));
        cmd[2] = (uint8_t)(0x10U | ((col_offset >> 4) & 0x0FU));
        oled_send_cmds(cmd, 3U);
        oled_send_data(g_fb[page], 128U);
    }
}
