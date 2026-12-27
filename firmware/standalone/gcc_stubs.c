/* Linker hooks for the optional GNU Arm GCC build of the v0.3 firmware.
 * newlib's __libc_init_array calls _init/_fini; nothing needs to run there.
 * The build is linked with --specs=nano.specs --specs=nosys.specs and
 * --defsym=end=_ebss; normal ARMCLANG builds do not use this file. */
void _init(void) {}
void _fini(void) {}
