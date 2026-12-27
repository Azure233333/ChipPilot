"""Emit application logic only inside CubeMX's retained user blocks."""
from .idea import validate, SENSORS, BUTTONS

SERIAL = r'''
static void send_line(const char *s) {
    HAL_UART_Transmit(&huart1, (uint8_t *)s, (uint16_t)strlen(s), 100);
}
'''
LIGHT = r'''
static void light(uint8_t on) {
    HAL_GPIO_WritePin(LED_RUN_GPIO_Port, LED_RUN_Pin, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}
'''
BUTTON = r'''
/* Active low. Emit one event on each stable press, including across tick rollover. */
static uint8_t pressed(uint32_t now) {
    static uint32_t edge;
    static uint8_t sample, stable;
    uint8_t down = HAL_GPIO_ReadPin(KEY1_GPIO_Port, KEY1_Pin) == GPIO_PIN_RESET;
    if (down != sample) { edge = now; sample = down; }
    if (now - edge >= 25U && stable != sample) {
        stable = sample;
        return stable;
    }
    return 0;
}
'''
AHT = r'''
#define AHT_ADDR (0x38U << 1)
static uint8_t valid_crc(const uint8_t *b) {
    uint8_t crc = 0xff;
    for (int i=0; i<6; ++i) {
        crc ^= b[i];
        for (int j=0; j<8; ++j)
            crc = (uint8_t)((crc << 1) ^ ((crc & 0x80) ? 0x31 : 0));
    }
    return crc == b[6];
}

/* Returns tenths of degrees Celsius and tenths of percent RH. */
static uint8_t measure(int *temp, unsigned *rh) {
    uint8_t status, buf[7], query = 0x71, start[] = {0xac,0x33,0x00};
    if (HAL_I2C_Master_Transmit(&hi2c1,AHT_ADDR,&query,1,100)!=HAL_OK ||
        HAL_I2C_Master_Receive(&hi2c1,AHT_ADDR,&status,1,100)!=HAL_OK ||
        (status & 0x98) != 0x18) return 0;
    if (HAL_I2C_Master_Transmit(&hi2c1,AHT_ADDR,start,3,100)!=HAL_OK) return 0;
    HAL_Delay(85);
    if (HAL_I2C_Master_Receive(&hi2c1,AHT_ADDR,buf,7,100)!=HAL_OK ||
        (buf[0] & 0x88) != 0x08 || !valid_crc(buf)) return 0;
    uint32_t raw_h = ((uint32_t)buf[1]<<12) | ((uint32_t)buf[2]<<4) | (buf[3]>>4);
    uint32_t raw_t = ((uint32_t)(buf[3]&15)<<16) | ((uint32_t)buf[4]<<8) | buf[5];
    *rh = (raw_h * 1000U + 524288U) >> 20;
    *temp = (int)((raw_t * 2000U + 524288U) >> 20) - 500;
    return 1;
}
'''
SENSOR_LOOP = r'''
    uint32_t now = HAL_GetTick();
    if (now - last >= INTERVAL_MS) {
        int t;
        unsigned h;
        last = now;
        if (measure(&t, &h)) {
            char line[64];
            int mag = t < 0 ? -t : t;
            snprintf(line,sizeof line,"T=%s%d.%d C  RH=%u.%u %%\r\n",
                     t<0 ? "-" : "",mag/10,mag%10,h/10,h%10);
            send_line(line);
            DECISION
        } else {
            light(0);
            send_line("ERR AHT20: check power, I2C, calibration and CRC\r\n");
        }
    }
'''


def blocks(data):
    d=validate(data)
    mode=d["mode"]
    uart=d["uart"]
    code=LIGHT+(SERIAL if uart else "")
    includes="#include <stdio.h>\n#include <string.h>" if uart else ""
    init='  send_line("ChipIdea ready\\r\\n");\n' if uart else ""
    period=d["periodMs"]
    if period:
        code+=f"\n#define INTERVAL_MS {period}U\n"
    if mode in SENSORS:
        code+=AHT
        init+="  HAL_Delay(120);\n  uint32_t last = HAL_GetTick() - INTERVAL_MS;"
        if mode=="monitor":
            decision="HAL_GPIO_TogglePin(LED_RUN_GPIO_Port, LED_RUN_Pin);"
        else:
            decision=f"light({'t' if mode=='temperature' else 'h'} > {d['threshold']*10});"
        loop=SENSOR_LOOP.replace("DECISION",decision)
    else:
        init+="  uint8_t on = 0;"
        announce=' send_line(on ? "LED ON\\r\\n" : "LED OFF\\r\\n");' if uart else ""
        if mode in BUTTONS:
            code+=BUTTON
        loop="    uint32_t now = HAL_GetTick();\n"
        if mode=="blink":
            init+="\n  uint32_t changed = HAL_GetTick();"
            loop+="""    if (now - changed >= (INTERVAL_MS + on) / 2U) {
        changed = now;
        on ^= 1U;
        light(on);"""+announce+"\n    }"
        elif mode=="timer":
            init+="\n  uint32_t start = 0;"
            for condition, action in (("pressed(now)", "start = now; on = 1;"),
                                      ("on && now - start >= INTERVAL_MS","on = 0;")):
                loop+=f"    if ({condition}) {{ {action} light(on);{announce} }}\n"
        else:
            if mode=="counter":
                init+="\n  unsigned count = 0;"
                announce=r'''
        char line[40];
        snprintf(line,sizeof line,"Count=%u\r\n",++count);
        send_line(line);'''
            loop+="    if (pressed(now)) {\n        on ^= 1U;\n        light(on);"+announce+"\n    }"
    return {"Includes":includes,"0":code,"2":init,"3":loop+"\n    HAL_Delay(1);"}


def inject(src, data):
    from . import system_firmware
    app=system_firmware.blocks(data) if "mcu" in data else blocks(data)
    for group,body in app.items():
        start=f"/* USER CODE BEGIN {group} */"
        end=f"/* USER CODE END {group} */"
        if src.count(start)!=1 or src.count(end)!=1 or src.index(start)>=src.index(end):
            raise ValueError("CubeMX 用户区缺失或重复 "+group)
        src=src.replace(start,start+"\n"+body+"\n")
    return src
