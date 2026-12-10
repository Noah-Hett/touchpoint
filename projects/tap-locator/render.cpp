// Tap locator (proof of concept): shows where a tap is on the line between two piezo discs.
// Disc 1 on analog in 0, disc 2 on analog in 1 (circuit S4 in the lab book), 4 analog channels (44.1 kHz).
//
// render(): band-pass, detect taps and capture a window (locator.h).
// Auxiliary task: match the window against templates.bin (built by tools/tap_locator_ref.py),
// print the result and send it to the browser GUI (sketch.js) at http://192.168.7.2/gui
#include <Bela.h>
#include <libraries/Gui/Gui.h>
#include <cstring>
#include "locator.h"

const char* kTemplateFile = "templates.bin";

locator::Detector gDetector;
locator::Templates gTemplates;
Gui gGui;
AuxiliaryTask gMatchTask;

float gJob[2 * locator::kWinLen];		// window handed to the matcher
double gJobTime = 0;
volatile bool gMatcherBusy = false;
unsigned int gTapCount = 0;
unsigned int gDropped = 0;

void matchTask(void*)
{
	locator::Match m = locator::match(gJob, gTemplates);
	gTapCount++;
	bool sure = m.score >= locator::kMinScore;
	// GUI buffer 0: position (mm from disc 1), match score, tap number, tap time (s), 1 if sure else 0,
	// best-matching calibration mark (mm)
	float out[6] = { m.pos, m.score, (float)gTapCount, (float)gJobTime, sure ? 1.f : 0.f, m.mark };
	gGui.sendBuffer(0, out);
	printf("tap %3u at %7.2f s: %6.1f mm  (best mark %3.0f, match %.3f)%s\n", gTapCount, gJobTime, m.pos, m.mark,
		m.score, sure ? "" : "  not sure");
	fflush(stdout);
	gMatcherBusy = false;
}

bool setup(BelaContext *context, void *userData)
{
	if(context->analogInChannels < 2 || fabs(context->analogSampleRate - locator::kRate) > 1) {
		fprintf(stderr, "tap-locator: needs analog in 0 and 1 at 44.1 kHz (-C4 in settings.json)\n");
		return false;
	}
	if(!gTemplates.load(kTemplateFile)) {
		fprintf(stderr, "tap-locator: can't load %s (build it with tools/tap_locator_ref.py build)\n", kTemplateFile);
		return false;
	}
	gMatchTask = Bela_createAuxiliaryTask(matchTask, 50, "tap-match");
	gGui.setup(context->projectName);
	printf("tap-locator: %d templates loaded; open http://192.168.7.2/gui\n", gTemplates.count);
	return true;
}

void render(BelaContext *context, void *userData)
{
	for(unsigned int n = 0; n < context->analogFrames; n++) {
		if(!gDetector.process(analogRead(context, n, 0), analogRead(context, n, 1)))
			continue;
		if(gMatcherBusy) {
			gDropped++;			// previous tap still being matched
			continue;
		}
		memcpy(gJob, gDetector.window(), sizeof(gJob));
		gJobTime = gDetector.triggerFrame() / locator::kRate;
		gMatcherBusy = true;
		Bela_scheduleAuxiliaryTask(gMatchTask);
	}
}

void cleanup(BelaContext *context, void *userData)
{
	printf("tap-locator: %u taps located, %u dropped while busy\n", gTapCount, gDropped);
}
