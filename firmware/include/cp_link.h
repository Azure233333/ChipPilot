#ifndef CP_LINK_H
#define CP_LINK_H

/*
 * ChipPilot v0.3 serial link.
 *
 * USART1: PA9 = TX, PA10 = RX, 115200 8N1, 3.3 V TTL.
 * Call CP_Link_Poll() frequently from the main loop.  The link only answers
 * read-only info/scan/status commands and can start a loopback test; it never
 * flashes or changes firmware.
 */
void CP_Link_Init(void);
void CP_Link_Poll(void);

#endif
