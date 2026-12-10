// serial-link: bench test 2 for the wireless link. Sends fake tap events to the ESP32-C3 (taplink, esp/)
// over USB serial at a fixed rate, in the same line format tap-locator-2d will use:
//   T,<seq>,<x mm>,<y mm>,<score>,<sure>,b
// and prints the C3's own '#' log lines (status every 5 s). The Mac runs
//   python3 tools/esp_link/taplink.py --radio <wifi|ble> listen --secs <n>
// and counts gaps in seq.
//
// The C3 Super Mini enumerates as /dev/ttyACM0 (USB-Serial/JTAG, cdc_acm driver).
#include <Bela.h>
#include <libraries/Serial/Serial.h>
#include <cstdio>

const char* kDevice = "/dev/ttyACM0";
const float kRateHz = 5.f;

Serial gSerial;
AuxiliaryTask gSendTask;
unsigned int gSeq = 0;
unsigned int gWriteErrors = 0;
unsigned int gFramesPerEvent = 0;
unsigned int gFrameCount = 0;

void sendTask(void*)
{
	char line[64];
	unsigned int s = gSeq++;
	int n = snprintf(line, sizeof(line), "T,%u,%.1f,%.1f,%.3f,1,b\n", s, (float)((s * 37) % 320),
		(float)((s * 91) % 320), 0.9f);
	if(gSerial.write(line, n) != n)
		gWriteErrors++;
}

// Prints whatever the C3 sends back (its '#' log lines) until the program stops.
void readLoop(void*)
{
	char buf[128];
	while(!Bela_stopRequested()) {
		int n = gSerial.read(buf, sizeof(buf) - 1, 100);
		if(n > 0) {
			buf[n] = 0;
			printf("%s", buf);
			fflush(stdout);
		}
	}
}

bool setup(BelaContext *context, void *userData)
{
	if(gSerial.setup(kDevice, 115200)) {
		fprintf(stderr, "serial-link: can't open %s (is the C3 plugged into the BeagleBone's USB-A port?)\n", kDevice);
		return false;
	}
	// L2-a lost the first line written after opening the port (seq 0). Write a throwaway '#' line first:
	// the C3 doesn't forward '#' lines, so it only takes that loss if it happens again.
	gSerial.write("# serial-link open\n");
	gFramesPerEvent = (unsigned int)(context->audioSampleRate / kRateHz);
	gSendTask = Bela_createAuxiliaryTask(sendTask, 50, "taplink-send");
	Bela_runAuxiliaryTask(readLoop, 0);
	printf("serial-link: sending fake taps to %s at %.1f Hz\n", kDevice, kRateHz);
	return true;
}

void render(BelaContext *context, void *userData)
{
	for(unsigned int n = 0; n < context->audioFrames; n++) {
		if(++gFrameCount >= gFramesPerEvent) {
			gFrameCount = 0;
			Bela_scheduleAuxiliaryTask(gSendTask);
		}
	}
}

void cleanup(BelaContext *context, void *userData)
{
	printf("serial-link: %u events sent, %u write errors\n", gSeq, gWriteErrors);
	gSerial.cleanup();
}
