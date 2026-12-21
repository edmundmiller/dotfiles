// Prints one line per CoreAudio device-list or default-input change.
// The sorter blocks on this stream instead of polling SwitchAudioSource.
#include <CoreAudio/CoreAudio.h>
#include <dispatch/dispatch.h>
#include <stdio.h>
#include <stdlib.h>

static void watch(AudioObjectPropertySelector selector) {
  AudioObjectPropertyAddress address = {
    selector, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain};
  OSStatus status = AudioObjectAddPropertyListenerBlock(
    kAudioObjectSystemObject, &address, dispatch_get_main_queue(),
    ^(UInt32 count, const AudioObjectPropertyAddress *addresses) {
      (void)count;
      (void)addresses;
      // A closed reader ends this process through SIGPIPE or the error check.
      if (puts("changed") == EOF || fflush(stdout) == EOF) exit(0);
    });
  if (status != noErr) {
    fprintf(stderr, "audio-device-watch: listener registration failed: %d\n", (int)status);
    exit(1);
  }
}

int main(void) {
  watch(kAudioHardwarePropertyDevices);
  watch(kAudioHardwarePropertyDefaultInputDevice);
  puts("ready");
  fflush(stdout);
  dispatch_main();
}
