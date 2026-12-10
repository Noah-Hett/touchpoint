// 2D tap locator: shows where a tap lands on the 320 x 320 mm board with four piezo discs.
// Discs on analog in 0-3 (circuit S7), hardware 3 (board flipped), seen from where you tap (electronics box on
// the left): ch 1 bottom-left (35,285), ch 2 top-left (35,35), ch 3 top-right (285,35), ch 4 bottom-right
// (285,285), mm from the board's top-left corner. 4 analog channels at 44.1 kHz. Templates: the ten hardware 3
// camera-labelled runs (labbook T40, decision 46), built with the notch on (decision 44).
//
// render(): band-pass, detect taps and capture a window (locator2d.h).
// Auxiliary task: locate the tap with the learned model (krr.bin, kUseKRR) or (default, T45) by shortlisting the 25 templates with the nearest features and matching the window against templates.bin (camera-labelled and grid taps, built with
// tools/locator2d_tool.cpp), print the result and send it to the browser GUI (sketch.js) at http://192.168.7.2/gui
// and, if the ESP32-C3 wireless link (esp/, decision 36) is plugged into the USB-A port, to it as one line
//   T,<tap #>,<x mm>,<y mm>,<score>,<sure>,b
// which it forwards over Wi-Fi (tools/esp_link/taplink.py --radio wifi live). Without the C3 the app runs as
// before and looks for it again every 5 s.
#include <Bela.h>
#include <libraries/Gui/Gui.h>
#include <libraries/Serial/Serial.h>
#include <cstring>
#include <time.h>
#include <unistd.h>
#include <vector>
#include "locator2d.h"

double loc2d::kTriggerX = 40.0;   // decision 44 (with the notch)
bool loc2d::kNotch50 = true;      // decision 44: templates must be built with the same setting
int loc2d::kSkipCh = 2;           // 9 Dec: ignore ch3 (changed by its repair); templates built with SKIP_CH=3
const char* kTemplateFile = "templates.bin";
const int kTopK = 5;
// Locator: the learned model (kernel ridge, krr.bin; labbook T42) or template matching (templates.bin, T40)
const bool kUseKRR = false;
// Shortlist (T45): score only the kShortlist templates with the nearest features (templates-feat.bin); 0 = all
const int kShortlist = 25;
const char* kShortlistFile = "templates-feat.bin";
const char* kKrrFile = "krr.bin";
const float kKrrMinScore = 0.8f;	// largest kernel value below this = unlike every training tap ("not sure")

loc2d::Detector gDetector;
loc2d::Templates gTemplates;
loc2d::Shortlist gShortlist;
bool gUseShortlist = false;
loc2d::KRR gKrr;
Gui gGui;
AuxiliaryTask gMatchTask;

float gJob[loc2d::kCh * loc2d::kWinLen];
double gJobTime = 0;
volatile bool gMatcherBusy = false;
unsigned int gTapCount = 0;
unsigned int gDropped = 0;

// Wireless link (ESP32-C3 on USB). Only used from the auxiliary task.
const char* kLinkDevice = "/dev/ttyACM0";
Serial gLink;
bool gLinkOpen = false;
double gLinkRetryAt = 0;	// monotonic seconds
unsigned int gLinkSent = 0, gLinkErrors = 0;

static double nowSeconds()
{
	timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

static void linkTryOpen()
{
	if(gLinkOpen || nowSeconds() < gLinkRetryAt)
		return;
	gLinkRetryAt = nowSeconds() + 5.0;
	if(access(kLinkDevice, F_OK) != 0)	// not plugged in: don't let Serial::setup print an error every time
		return;
	gLinkOpen = gLink.setup(kLinkDevice, 115200) == 0;
	if(gLinkOpen) {
		// The first line after opening the port can be lost (L2-a); the C3 drops '#' lines, so send one first.
		gLink.write("# tap-locator-2d open\n");
		printf("tap-locator-2d: wireless link on %s\n", kLinkDevice);
	}
}

static void linkSend(const loc2d::Match& m, bool sure)
{
	linkTryOpen();
	if(!gLinkOpen)
		return;
	char line[80];
	int n = snprintf(line, sizeof(line), "T,%u,%.1f,%.1f,%.3f,%d,b\n", gTapCount, m.x, m.y, m.score, sure ? 1 : 0);
	if(gLink.write(line, n) == n) {
		gLinkSent++;
		return;
	}
	gLinkErrors++;	// unplugged: close, and look for it again in 5 s
	gLink.cleanup();
	gLinkOpen = false;
	printf("tap-locator-2d: wireless link lost\n");
}

void matchTask(void*)
{
	timespec t0, t1;
	clock_gettime(CLOCK_MONOTONIC, &t0);
	loc2d::Match m = kUseKRR ? gKrr.predict(gJob)
		: gUseShortlist ? loc2d::matchShortlist(gJob, gTemplates, gShortlist, kTopK, kShortlist)
		: loc2d::match(gJob, gTemplates, kTopK);
	clock_gettime(CLOCK_MONOTONIC, &t1);
	double ms = (t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6;
	gTapCount++;
	bool sure = m.score >= (kUseKRR ? kKrrMinScore : loc2d::kMinScore);
	// GUI buffer 0: x mm, y mm, match score, tap number, tap time (s), 1 if sure else 0
	float out[6] = { m.x, m.y, m.score, (float)gTapCount, (float)gJobTime, sure ? 1.f : 0.f };
	gGui.sendBuffer(0, out);
	linkSend(m, sure);
	printf("tap %3u at %7.2f s: (%5.1f, %5.1f) mm  match %.3f  (%.0f ms)%s\n", gTapCount, gJobTime, m.x, m.y, m.score,
		ms, sure ? "" : "  not sure");
	fflush(stdout);
	gMatcherBusy = false;
}

bool setup(BelaContext *context, void *userData)
{
	if(context->analogInChannels < loc2d::kCh || fabs(context->analogSampleRate - loc2d::kRate) > 1) {
		fprintf(stderr, "tap-locator-2d: needs analog in 0-3 at 44.1 kHz (-C4 in settings.json)\n");
		return false;
	}
	if(kUseKRR) {
		if(!gKrr.load(kKrrFile)) {
			fprintf(stderr, "tap-locator-2d: can't load %s (export it with labbook/make_figures.py export_krr)\n", kKrrFile);
			return false;
		}
		std::vector<float> w(loc2d::kCh * loc2d::kWinLen, 0.f);
		for(size_t i = 0; i < w.size(); i++)
			w[i] = sinf(0.05f * i) * (1 + (i % 7));
		timespec t0, t1;
		clock_gettime(CLOCK_MONOTONIC, &t0);
		loc2d::Match m = gKrr.predict(w.data());
		clock_gettime(CLOCK_MONOTONIC, &t1);
		printf("tap-locator-2d: learned model (kernel ridge, %d training taps); self-test predict in %.1f ms (%.0f, %.0f)\n",
			gKrr.n, (t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6, m.x, m.y);
	} else if(!gTemplates.load(kTemplateFile)) {
		fprintf(stderr, "tap-locator-2d: can't load %s (build it with tools/locator2d_tool.cpp)\n", kTemplateFile);
		return false;
	}
	if(!kUseKRR && kShortlist > 0) {
		gUseShortlist = gShortlist.load(kShortlistFile) && gShortlist.n == gTemplates.count;
		printf("tap-locator-2d: shortlist %s\n", gUseShortlist ? "on (nearest features, then template matching)"
			: "file missing or out of step with templates.bin: matching every template");
	}
	if(!kUseKRR) {	// timing check: match a stored template's window-sized copy once
		std::vector<float> w(loc2d::kCh * loc2d::kWinLen, 0.f);
		for(int c = 0; c < loc2d::kCh; c++)
			memcpy(&w[c * loc2d::kWinLen + loc2d::kMaxLag], &gTemplates.data[c * loc2d::kTplLen], loc2d::kTplLen * sizeof(float));
		timespec t0, t1;
		clock_gettime(CLOCK_MONOTONIC, &t0);
		loc2d::Match m = gUseShortlist ? loc2d::matchShortlist(w.data(), gTemplates, gShortlist, kTopK, kShortlist)
			: loc2d::match(w.data(), gTemplates, kTopK);
		clock_gettime(CLOCK_MONOTONIC, &t1);
		printf("tap-locator-2d: self-test match of template 0: score %.3f at (%.0f, %.0f) in %.0f ms\n", m.score, m.x, m.y,
			(t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6);
	}
	gMatchTask = Bela_createAuxiliaryTask(matchTask, 50, "tap-match-2d");
	gGui.setup(context->projectName);
	linkTryOpen();
	if(!gLinkOpen)
		printf("tap-locator-2d: no wireless link (%s); browser display only\n", kLinkDevice);
	printf("tap-locator-2d: %s; open http://192.168.7.2/gui\n", kUseKRR ? "learned model loaded" : gUseShortlist ? "templates + shortlist loaded" : "templates loaded");
	return true;
}

void render(BelaContext *context, void *userData)
{
	float in[loc2d::kCh];
	for(unsigned int n = 0; n < context->analogFrames; n++) {
		for(int c = 0; c < loc2d::kCh; c++)
			in[c] = analogRead(context, n, c);
		if(!gDetector.process(in))
			continue;
		if(gMatcherBusy) {
			gDropped++;
			continue;
		}
		memcpy(gJob, gDetector.window(), sizeof(gJob));
		gJobTime = gDetector.triggerFrame() / loc2d::kRate;
		gMatcherBusy = true;
		Bela_scheduleAuxiliaryTask(gMatchTask);
	}
}

void cleanup(BelaContext *context, void *userData)
{
	printf("tap-locator-2d: %u taps located, %u dropped while busy, %d weak triggers ignored (< %.0f mV); %u sent on the wireless link, %u write errors\n",
		gTapCount, gDropped, gDetector.gated(), loc2d::kMinPeakMv, gLinkSent, gLinkErrors);
	if(gLinkOpen)
		gLink.cleanup();
}
