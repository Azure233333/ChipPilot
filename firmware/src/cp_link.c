/*
 * ChipPilot v0.3 serial link — ASCII line protocol on USART1.
 *
 *   CP:INFO    -> CP:INFO,PROTO=1,FW=0.3,DEV=ChipPilot-F103-R1,MCU=STM32F103C8T6,IN=<pin>,UID=<96-bit>
 *   CP:PING    -> CP:PONG,OK=1
 *   CP:SCAN    -> CP:SCAN,ROUTE=<1-2|2-3|open|both|uncertain>,PB1_HIGH=n,PA7_HIGH=n,ROUNDS=6
 *   CP:START   -> CP:START,OK=1
 *   CP:STATUS  -> CP:STATUS,RESULT=<IDLE|RUNNING|CP_PASS|CP_LOW_MISMATCH|CP_HIGH_MISMATCH>,CHECKS=n
 *
 * SCAN drives PB0 high for 50 ms and records whether PB1 and PA7 follow.  Both
 * inputs already have pulldown resistors on R1, so a floating/disconnected
 * input stays low.  This is a physical scan: it does not trust a declaration.
 */
#include "stm32f1xx_hal.h"
#include "cp_link.h"
#include "cp_map.h"
#include "cp_probe.h"
#include <stdio.h>
#include <string.h>

#define CP_LINK_BAUD 115200U
#define CP_LINK_LINE 128U
#define CP_SCAN_ROUNDS 6U
#define CP_SCAN_SETTLE_MS 50U

static char link_line[CP_LINK_LINE];
static uint32_t link_len = 0U;

static void link_tx_char(char c)
{
    while ((USART1->SR & USART_SR_TXE) == 0U) {
    }
    USART1->DR = (uint32_t)(uint8_t)c;
}

static void link_tx_str(const char *s)
{
    while (*s != '\0') {
        link_tx_char(*s++);
    }
}

static const char *link_input_pin(void)
{
    if (CP_IN_PORT == GPIOA && CP_IN_PIN == GPIO_PIN_7) {
        return "PA7";
    }
    if (CP_IN_PORT == GPIOB && CP_IN_PIN == GPIO_PIN_1) {
        return "PB1";
    }
    return "OTHER";
}

static const char *link_result_name(CP_Result value)
{
    switch (value) {
    case CP_RUNNING:      return "RUNNING";
    case CP_PASS:         return "CP_PASS";
    case CP_LOW_MISMATCH: return "CP_LOW_MISMATCH";
    case CP_HIGH_MISMATCH:return "CP_HIGH_MISMATCH";
    default:              return "IDLE";
    }
}

static const char *link_scan_route(uint32_t pb1_high, uint32_t pa7_high, uint32_t rounds)
{
    const uint32_t good = (rounds > 1U) ? (rounds - 1U) : 1U;

    if (pb1_high >= good && pa7_high >= good) {
        return "both";
    }
    if (pb1_high <= 1U && pa7_high <= 1U) {
        return "open";
    }
    if (pb1_high >= good && pa7_high <= 1U) {
        return "1-2";
    }
    if (pa7_high >= good && pb1_high <= 1U) {
        return "2-3";
    }
    return "uncertain";
}

static void link_send_info(void)
{
    char out[192];
    const volatile uint32_t *uid = (const volatile uint32_t *)0x1FFFF7E8UL;

    (void)snprintf(out, sizeof(out),
                   "CP:INFO,PROTO=1,FW=0.3,DEV=ChipPilot-F103-R1,MCU=STM32F103C8T6,IN=%s,UID=%08lX%08lX%08lX\r\n",
                   link_input_pin(), (unsigned long)uid[0], (unsigned long)uid[1], (unsigned long)uid[2]);
    link_tx_str(out);
}

static void link_send_scan(void)
{
    char out[128];
    uint32_t pb1_high = 0U;
    uint32_t pa7_high = 0U;
    uint32_t i;

    if (cp_result == CP_RUNNING) {
        link_tx_str("CP:ERR,CODE=BUSY\r\n");
        return;
    }

    /* Re-initialize the probe pins safely, leave PB0 low, then pulse through R3. */
    CP_GPIO_Init();
    cp_result = CP_IDLE;
    cp_checks = 0U;
    for (i = 0U; i < CP_SCAN_ROUNDS; ++i) {
        HAL_GPIO_WritePin(CP_OUT_PORT, CP_OUT_PIN, GPIO_PIN_SET);
        HAL_Delay(CP_SCAN_SETTLE_MS);
        if (HAL_GPIO_ReadPin(CP_DEFAULT_PORT, CP_DEFAULT_PIN) != GPIO_PIN_RESET) {
            ++pb1_high;
        }
        if (HAL_GPIO_ReadPin(CP_ALT_PORT, CP_ALT_PIN) != GPIO_PIN_RESET) {
            ++pa7_high;
        }
        HAL_GPIO_WritePin(CP_OUT_PORT, CP_OUT_PIN, GPIO_PIN_RESET);
        HAL_Delay(CP_SCAN_SETTLE_MS);
    }
    HAL_GPIO_WritePin(CP_OUT_PORT, CP_OUT_PIN, GPIO_PIN_RESET);

    (void)snprintf(out, sizeof(out),
                   "CP:SCAN,ROUTE=%s,PB1_HIGH=%lu,PA7_HIGH=%lu,ROUNDS=%u\r\n",
                   link_scan_route(pb1_high, pa7_high, CP_SCAN_ROUNDS),
                   (unsigned long)pb1_high, (unsigned long)pa7_high, (unsigned)CP_SCAN_ROUNDS);
    link_tx_str(out);
}

static void link_send_start(void)
{
    if (cp_result == CP_RUNNING) {
        link_tx_str("CP:ERR,CODE=BUSY\r\n");
        return;
    }
    CP_GPIO_Init();
    CP_Start();
    link_tx_str("CP:START,OK=1\r\n");
}

static void link_send_status(void)
{
    char out[96];

    (void)snprintf(out, sizeof(out), "CP:STATUS,RESULT=%s,CHECKS=%lu\r\n",
                   link_result_name(cp_result), (unsigned long)cp_checks);
    link_tx_str(out);
}

static void link_handle_line(char *line)
{
    while (*line == ' ') {
        ++line;
    }
    if (strcmp(line, "CP:INFO") == 0) {
        link_send_info();
    } else if (strcmp(line, "CP:PING") == 0) {
        link_tx_str("CP:PONG,OK=1\r\n");
    } else if (strcmp(line, "CP:SCAN") == 0) {
        link_send_scan();
    } else if (strcmp(line, "CP:START") == 0) {
        link_send_start();
    } else if (strcmp(line, "CP:STATUS") == 0) {
        link_send_status();
    } else if (strncmp(line, "CP:", 3) == 0) {
        link_tx_str("CP:ERR,CODE=UNKNOWN\r\n");
    }
    /* Non-protocol noise (e.g. bootloader bytes) is silently ignored. */
}

void CP_Link_Poll(void)
{
    while ((USART1->SR & USART_SR_RXNE) != 0U) {
        char c = (char)(USART1->DR & 0xFFU);
        if (c == '\r') {
            continue;
        }
        if (c == '\n') {
            link_line[link_len] = '\0';
            if (link_len > 0U) {
                link_handle_line(link_line);
            }
            link_len = 0U;
            continue;
        }
        if (link_len + 1U < CP_LINK_LINE) {
            link_line[link_len++] = c;
        } else {
            link_len = 0U; /* drop an overlong garbage line */
        }
    }
}

void CP_Link_Init(void)
{
    GPIO_InitTypeDef gpio = {.Pin = 0U};
    uint32_t pclk2;
    uint32_t brr;

    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_AFIO_CLK_ENABLE();
    __HAL_RCC_USART1_CLK_ENABLE();

    gpio.Pin = GPIO_PIN_9;
    gpio.Mode = GPIO_MODE_AF_PP;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(GPIOA, &gpio);

    gpio.Pin = GPIO_PIN_10;
    gpio.Mode = GPIO_MODE_INPUT;
    gpio.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(GPIOA, &gpio);

    USART1->CR1 = 0U;
    USART1->CR2 = 0U;
    USART1->CR3 = 0U;
    pclk2 = HAL_RCC_GetPCLK2Freq();
    brr = (pclk2 + CP_LINK_BAUD / 2U) / CP_LINK_BAUD; /* 16x oversampling */
    if (brr < 16U) {
        brr = 16U;
    }
    USART1->BRR = brr;
    USART1->CR1 = USART_CR1_UE | USART_CR1_TE | USART_CR1_RE;
    link_len = 0U;
}
