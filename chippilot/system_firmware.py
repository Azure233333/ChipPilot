"""Compose independent HAL tasks. User/model strings are never interpolated."""
from . import compose
from .idea_firmware import SERIAL, AHT

KEY=r'''
static uint8_t held;
static uint8_t press(uint32_t now) {
    static uint8_t raw;
    static uint32_t changed;
    uint8_t value = HAL_GPIO_ReadPin(KEY1_GPIO_Port,KEY1_Pin) == GPIO_PIN_RESET;
    if (value != raw) { changed=now; raw=value; }
    if (held!=raw && now-changed>=25U) { held=raw; return held; }
    return 0;
}
'''
STORE=r'''
/* Alternate 64-byte pages, never write on each tick. The previous page
   remains available if a power loss interrupts the new record. */
#define NVM_ADDR (0x50U << 1)
static uint8_t read_count(unsigned page, uint32_t *out) {
    uint32_t rec[3];
    if (HAL_I2C_Mem_Read(&hi2c1,NVM_ADDR,page*64U,I2C_MEMADD_SIZE_16BIT,
                         (uint8_t*)rec,sizeof rec,25)!=HAL_OK) return 0;
    if (rec[0]!=0x43503130U || rec[1]!=~rec[2]) return 1;
    *out=rec[1];
    return 2;
}
static uint8_t restore_count(uint32_t *count) {
    uint32_t a=0,b=0;
    uint8_t r=read_count(0,&a),s=read_count(1,&b);
    *count = a>b ? a:b;
    return r && s;
}
static uint8_t save_count(uint32_t n) {
    uint32_t rec[3]={0x43503130U,n,~n}, verified=0;
    if (HAL_I2C_Mem_Write(&hi2c1,NVM_ADDR,(n&1U)*64U,I2C_MEMADD_SIZE_16BIT,
                          (uint8_t*)rec,sizeof rec,25)!=HAL_OK) return 0;
    HAL_Delay(6);
    return read_count(n&1U,&verified)==2 && verified==n;
}
'''
OLED=r'''
#define SCREEN (0x3cU << 1)
static const char glyphs[]="0123456789-.THNC% ER";
static const uint8_t font[][5]={
 {62,81,73,69,62},{0,66,127,64,0},{98,81,73,73,70},{34,65,73,73,54},{24,20,18,127,16},
 {39,69,69,69,57},{60,74,73,73,48},{1,113,9,5,3},{54,73,73,73,54},{6,73,73,41,30},
 {8,8,8,8,8},{0,96,96,0,0},{1,1,127,1,1},{127,8,8,8,127},{127,2,4,8,127},
 {62,65,65,65,34},{99,19,8,100,99},{0,0,0,0,0},{127,73,73,73,65},{127,9,25,41,70}
};
static uint8_t screen_write(uint8_t *b,uint16_t n) {
    return HAL_I2C_Master_Transmit(&hi2c1,SCREEN,b,n,30)==HAL_OK;
}
static uint8_t screen_line(uint8_t page,const char *s) {
    uint8_t at[]={0,(uint8_t)(0xb0U|page),0,0x10}, pixels[129]={0x40};
    for (unsigned i=0; i<20 && s[i]; ++i) {
        const char *idx=strchr(glyphs,s[i]);
        if (idx) memcpy(pixels+1+6*i,font[idx-glyphs],5);
    }
    return screen_write(at,sizeof at) && screen_write(pixels,sizeof pixels);
}
static uint8_t screen_init(void) {
    uint8_t init[]={0,0xae,0xd5,0x80,0xa8,63,0xd3,0,0x40,0x8d,0x14,0x20,2,
        0xa1,0xc8,0xda,0x12,0x81,0x7f,0xd9,0xf1,0xdb,0x40,0xa4,0xa6,0xaf};
    if (!screen_write(init,sizeof init)) return 0;
    for (unsigned p=0;p<8;++p) if(!screen_line(p,"")) return 0;
    return 1;
}
'''
SENSOR=AHT.split("/* Returns tenths")[0]+r'''
static uint8_t start_sample(void) {
    uint8_t status,query=0x71,start[]={0xac,0x33,0};
    return HAL_I2C_Master_Transmit(&hi2c1,AHT_ADDR,&query,1,20)==HAL_OK &&
        HAL_I2C_Master_Receive(&hi2c1,AHT_ADDR,&status,1,20)==HAL_OK &&
        (status&0x98)==0x18 && HAL_I2C_Master_Transmit(&hi2c1,AHT_ADDR,start,3,20)==HAL_OK;
}
static uint8_t finish_sample(int *temp, unsigned *rh) {
    uint8_t buf[7];
''' + AHT[AHT.index("    if (HAL_I2C_Master_Receive(&hi2c1,AHT_ADDR,buf"):].replace("buf,7,100","buf,7,20")


def predicate(t):
    kind=t["when"]
    op=compose.OPS[t["op"]]
    if kind=="count":
        return f"(count {op} {t['value']}U)"
    return f"(valid && {('temp' if kind=='temp' else 'rh')} {op} {t['value']*10})"


def blocks(data):
    d=compose.validate(data)
    code=""
    decl=["uint32_t now = HAL_GetTick();"]
    setup=[]
    task=["now = HAL_GetTick();"]
    publish=[]
    flags=[]
    if d.get("profile")=="core":
        code+=r"""
/* Observe these two symbols over SWD. J5 is bits 0..3, J6 is bits 4..7. */
volatile uint32_t cp_heartbeat;
volatile uint8_t cp_inputs;
"""
        decl+=["uint32_t last_tick=now;"]
        task+=["if (now-last_tick >= 1000U) { last_tick=now; ++cp_heartbeat; }",
               "cp_inputs=(uint8_t)(((GPIOA->IDR >> 4) & 15U) | ((GPIOB->IDR >> 8) & 240U));"]
        if d["uart"]:
            publish+=['snprintf(line,sizeof line,"alive %lu inputs %02X",(unsigned long)cp_heartbeat,(unsigned)cp_inputs);',
                      'send_line(line);']
    if d["uart"]:
        code+=SERIAL
        setup.append('send_line("ChipPilot 1.2 ready\\r\\n");')
    if d["key"]:
        code+=KEY
        decl+=["uint32_t count=0;","uint8_t hit;"]
        task+=["hit=press(now);","if (hit && count<0xffffffffU) ++count;"]
    if d["memory"]:
        code+=STORE
        decl+=["uint8_t saved;"]
        setup+=["saved=restore_count(&count);"]
        task+=["if (hit) saved=save_count(count);"]
        flags.append("!saved")
    if d["display"]:
        code+=OLED
        decl+=["uint8_t display_ok;"]
        setup+=["HAL_Delay(120);","display_ok=screen_init();"]
        publish+=["if (!display_ok) display_ok=screen_init();"]
    if d["sensor"]:
        code+=SENSOR
        decl+=["uint8_t waiting=0, valid=0, sampled=0;","int temp=0;","unsigned rh=0;",
               "uint32_t started=0, cycle=now-SAMPLE_MS;"]
        if not d["display"]:
            setup+=["HAL_Delay(120);"]
        task+=["sampled=0;","if (!waiting && now-cycle>=SAMPLE_MS) {",
               "    cycle=now; waiting=start_sample(); started=HAL_GetTick();",
               "    if (!waiting) { valid=0; sampled=1; }","}",
               "if (waiting && HAL_GetTick()-started>=85U) {",
               "    waiting=0; valid=finish_sample(&temp,&rh); sampled=1;","}"]
        flags.append("(!waiting && !valid)")
    if d["uart"] or d["display"]:
        decl+=["char line[64];"]
    for i,l in enumerate(d["lights"],1):
        k=l["when"]
        v=f"on{i}"
        decl.append(f"uint8_t {v}=0;")
        if k=="timer":
            decl.append(f"uint32_t start{i}=0;")
            task.extend([f"if (hit) {{start{i}=now; {v}=1;}}",
                         f"if (now-start{i}>={l['ms']}U) {v}=0;"])
        elif k=="blink":
            decl.append(f"uint32_t tick{i}=now;")
            task.append(f"if (now-tick{i}>=({l['ms']}U+{v})/2U) {{tick{i}=now; {v}^=1U;}}")
        elif k=="toggle":
            task.append(f"if (hit) {v}^=1U;")
        elif k=="held":
            task.append(f"{v}=held;")
        elif k=="fault":
            task.append(f"{v}="+" || ".join(flags)+";")
        elif k=="sample":
            task.append(f"if (sampled) {v}=valid ? ({v}^1U) : 0;")
        elif k in ("any","all"):
            task.append(f"{v}="+(" || " if k=="any" else " && ").join(predicate(t) for t in l["tests"])+";")
        else:
            task.append(f"{v}={predicate(l)};")
        task.append(f"HAL_GPIO_WritePin(LIGHT{i}_GPIO_Port,LIGHT{i}_Pin,{v}?GPIO_PIN_SET:GPIO_PIN_RESET);")
    if d["uart"] or d["display"]:
        if d["sensor"]:
            event="sampled"
            publish+=["int magnitude=temp<0?-temp:temp;",
                      'if (valid) snprintf(line,sizeof line,"T %s%d.%d C",temp<0?"-":"",magnitude/10,magnitude%10);',
                      'else strcpy(line,"T ERR");']
            if d["display"]:
                publish+=["if (display_ok) display_ok=screen_line(0,line);"]
            if d["uart"]:
                publish+=['send_line(line); send_line("  ");']
            publish+=['if (valid) snprintf(line,sizeof line,"H %u.%u %%",rh/10,rh%10); else strcpy(line,"H ERR");']
            if d["display"]:
                publish+=["if (display_ok) display_ok=screen_line(2,line);"]
            if d["uart"]:
                publish+=['send_line(line); send_line("  ");']
        else:
            decl+=["uint32_t reported=now-SAMPLE_MS;"]
            event="now-reported>=SAMPLE_MS"
            publish+=["reported=now;"]
        if d["key"]:
            event+=" || hit"
            suffix=',saved?"":" ERR"' if d["memory"] else ',""'
            publish+=[f'snprintf(line,sizeof line,"N %lu%s",(unsigned long)count{suffix});']
            if d["display"]:
                publish+=["if (display_ok) display_ok=screen_line(4,line);"]
            if d["uart"]:
                publish+=['send_line(line);']
        if d["uart"]:
            for i in range(1,len(d["lights"])+1):
                publish+=[f'send_line(on{i}?" L{i}=1":" L{i}=0");']
            if d["display"]:
                publish+=['if (!display_ok) send_line(" OLED ERR");']
            publish+=[r'send_line("\r\n");']
        task+=["if ("+event+") {",*["    "+s for s in publish],"}"]
    task+=["HAL_Delay(1);"]
    return {"Includes":"#include <stdio.h>\n#include <string.h>",
            "0":f"#define SAMPLE_MS {d['sampleMs']}U\n"+code,
            "2":"  "+"\n  ".join(decl+setup),"3":"    "+"\n    ".join(task)}
