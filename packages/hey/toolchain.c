#ifndef HEY_TOOLCHAIN_EFFECTS
#define HEY_TOOLCHAIN_EFFECTS
#ifdef CID(move_program)
static Term hey_move_program(Env e, Term *f, IoWork *w) {
  return io_str(e, HEY_MV, strlen(HEY_MV));
}
#endif
#ifdef CID(build_monitor_program)
#ifndef HEY_ROM
#define HEY_ROM "rom"
#endif
static Term hey_build_monitor_program(Env e, Term *f, IoWork *w) {
  return io_str(e, HEY_ROM, strlen(HEY_ROM));
}
#endif
static void __attribute__((constructor)) hey_toolchain_use(void) {
#ifdef CID(move_program)
  io_eff(CID(move_program), hey_move_program);
#endif
#ifdef CID(build_monitor_program)
  io_eff(CID(build_monitor_program), hey_build_monitor_program);
#endif
}
#endif
