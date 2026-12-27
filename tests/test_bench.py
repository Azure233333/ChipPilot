import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREBUILT = ROOT / "firmware" / "bench_oled" / "prebuilt"
BENCH = ROOT / "firmware" / "bench_oled"


def parse_ihex(text):
    data = {}
    base = 0
    seen_eof = False
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        assert line.startswith(":") and len(line) >= 11, line
        raw = bytes.fromhex(line[1:])
        assert sum(raw) & 0xFF == 0, "bad checksum: " + line
        count, addr, kind = raw[0], (raw[1] << 8) | raw[2], raw[3]
        payload = raw[4:4 + count]
        if kind == 0:
            for i, b in enumerate(payload):
                data[base + addr + i] = b
        elif kind == 4:
            base = int.from_bytes(payload, "big") << 16
        elif kind == 1:
            seen_eof = True
            break
    assert seen_eof
    return data


def flash_bytes(hex_path, bin_path):
    data = parse_ihex(hex_path.read_text(encoding="ascii"))
    binary = bin_path.read_bytes()
    assert min(data) == 0x08000000, hex(min(data))
    blob = bytes(data.get(0x08000000 + i, 0xFF) for i in range(max(data) - 0x08000000 + 1))
    assert blob == binary, "HEX and BIN differ"
    return blob


class BenchFirmwareTests(unittest.TestCase):
    def test_both_prebuilt_images_have_valid_vectors_and_fit_f103c8(self):
        for variant in ("ssd1306", "sh1106"):
            with self.subTest(variant=variant):
                blob = flash_bytes(PREBUILT / ("chippilot-bench-%s.hex" % variant),
                                   PREBUILT / ("chippilot-bench-%s.bin" % variant))
                stack = int.from_bytes(blob[0:4], "little")
                reset = int.from_bytes(blob[4:8], "little")
                self.assertEqual(stack, 0x20005000)
                self.assertEqual(reset & 1, 1, "Thumb bit expected")
                self.assertTrue(0x08000000 <= reset - 1 < 0x08010000)
                self.assertGreater(len(blob), 1000)
                self.assertLessEqual(len(blob), 64 * 1024)
                self.assertEqual(blob[8:12], (0x08000041).to_bytes(4, "little"), "default handler placeholder")

    def test_source_wiring_and_display_text_fit_the_oled(self):
        main = (BENCH / "bench_main.c").read_text(encoding="utf-8")
        oled = (BENCH / "oled.c").read_text(encoding="utf-8")
        regs = (BENCH / "regs.h").read_text(encoding="utf-8")
        for text in ("CHIPPILOT", "F103 OLED BENCH", "WIRE PB0 1K PB1", "OR PB0 1K PA7",
                     "STLINK 3V3 GND", "OLED 3V3 GND B6 B7", "I2C SCL PB6 SDA PB7",
                     "STLINK SWD PA13 PA14"):
            self.assertIn(text, main)
            self.assertLessEqual(len(text), 21)
        self.assertIn('"PB1"', main)
        self.assertIn('"PA7"', main)
        self.assertIn("CP_PB6", regs)
        self.assertIn("CP_PB7", regs)
        self.assertIn("0x7UL << 24", main)   # PB6 open-drain
        self.assertIn("0x7UL << 28", main)   # PB7 open-drain
        self.assertIn("0x8UL << 4", main)    # PB1 input pull-down
        self.assertIn("0x8UL << 28", main)   # PA7 input pull-down
        self.assertIn("OLED 0X3C OK", main)
        self.assertIn("i2c_ping(0x3CU)", oled)
        self.assertIn("i2c_ping(0x3DU)", oled)
        self.assertNotIn("HAL_", main + oled, "bench image is deliberately HAL-free")

    def test_font_table_has_all_needed_glyphs(self):
        text = (BENCH / "font5x7.h").read_text(encoding="ascii")
        rows = re.findall(r"^\s*\{ ([^}]+) \},", text, re.M)
        self.assertEqual(len(rows), 37)
        glyphs = [[int(x, 16) for x in row.split(",")] for row in rows]
        self.assertEqual(glyphs[0], [0, 0, 0, 0, 0])
        for i, glyph in enumerate(glyphs[1:], 1):
            self.assertEqual(len(glyph), 5)
            self.assertTrue(any(glyph), "empty glyph at index %d" % i)
        self.assertEqual(glyphs[11][0], 0x7E)  # 'A' first column: rows 1..6 lit

    def test_official_v03_prebuilt_is_a_serial_firmware(self):
        prebuilt = ROOT / "firmware" / "standalone" / "prebuilt"
        blob = flash_bytes(prebuilt / "chippilot-v0.3-pb1.hex",
                           prebuilt / "chippilot-v0.3-pb1.bin")
        self.assertEqual(int.from_bytes(blob[0:4], "little"), 0x20005000)
        reset = int.from_bytes(blob[4:8], "little")
        self.assertEqual(reset & 1, 1)
        self.assertTrue(0x08000000 <= reset - 1 < 0x08010000)
        self.assertGreater(len(blob), 5000)
        for marker in (b"ChipPilot-F103-R1", b"FW=0.3", b"CP:INFO", b"CP:PING",
                       b"CP:SCAN", b"CP:START", b"CP:STATUS", b"CP:PONG"):
            self.assertIn(marker, blob, marker.decode())
        # The official image must not contain the bench-only OLED banner text.
        self.assertNotIn(b"F103 OLED BENCH", blob)
        self.assertNotIn(b"WIRE PB0 1K PB1", blob)

    def test_gcc_official_build_inputs_and_flash_entry_exist(self):
        build = (ROOT / "tools" / "build_f103_gcc.py").read_text(encoding="utf-8")
        self.assertIn("startup_stm32f103xb.s", build)
        self.assertIn("stm32f103c8.ld", build)
        self.assertIn("gcc_stubs.c", build)
        self.assertIn("--defsym=end=_ebss", build)
        self.assertTrue((ROOT / "firmware" / "standalone" / "stm32f103c8.ld").is_file())
        stubs = (ROOT / "firmware" / "standalone" / "gcc_stubs.c").read_text(encoding="utf-8")
        self.assertIn("void _init(void)", stubs)
        self.assertIn("void _fini(void)", stubs)
        self.assertTrue((ROOT / "v03_flash.cmd").is_file())


if __name__ == "__main__":
    unittest.main()
