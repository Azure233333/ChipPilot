#ifndef CP_BENCH_OLED_H
#define CP_BENCH_OLED_H

#include <stdint.h>

/* 4-pin I2C OLED on PB6 (SCL) / PB7 (SDA). Returns the 7-bit address found
   (0x3C or 0x3D), or 0 when no display answers. */
uint8_t oled_scan_and_init(void);
uint8_t oled_address(void);

void oled_clear(void);
void oled_text(uint8_t row, const char *text);   /* row 0..7, max 21 chars */
void oled_flush(void);

#endif
