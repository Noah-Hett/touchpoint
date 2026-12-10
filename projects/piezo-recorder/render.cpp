// Record piezo contact mics to a WAV file, from analog inputs (biased piezos) or audio inputs.
// Recording starts when the program starts and is saved to /root/recordings/ when it stops.
// Prints each input's level once a second so you can check the bias and the gain.
//
// The WAV has one channel per entry in kInputChannels, in that order, sampled in the same frame.
// Analog mode: the WAV holds the raw reading, 0..1 = 0..4.096 V (bias included).
// The analog sample rate depends on -C in settings.json: 8 ch = 22.05 kHz, 4 ch = 44.1 kHz, 2 ch = 88.2 kHz.
#include <Bela.h>
#include <libraries/AudioFile/AudioFile.h>
#include <cmath>
#include <ctime>
#include <string>
#include <vector>
#include <sys/stat.h>

const bool kUseAnalog = true;			// false: audio inputs (AC coupled, gain set by -I)
const unsigned int kInputChannels[] = { 0, 1, 2, 3 };	// analog in 0..3 = disc 1..4 (S7)
const unsigned int kNumChannels = sizeof(kInputChannels) / sizeof(kInputChannels[0]);
const float kMaxSeconds = 120.0f;		// recording stops (but keeps running) after this long
const char* kRecordingDir = "/root/recordings";
const float kAnalogFullScaleVolts = 4.096f;

std::vector<float> gRecording;			// interleaved, kNumChannels per frame
unsigned int gWritePos = 0;			// frames written
unsigned int gMaxFrames;
std::string gFileName;
float gSampleRate;

unsigned int gMeterFrames;			// frames between level printouts
unsigned int gMeterCount = 0;
float gMeterMin[kNumChannels];
float gMeterMax[kNumChannels];
double gMeterSum[kNumChannels];
bool gReportedFull = false;

void resetMeter()
{
	for(unsigned int c = 0; c < kNumChannels; c++) {
		gMeterMin[c] = 1.0f;
		gMeterMax[c] = -1.0f;
		gMeterSum[c] = 0.0;
	}
	gMeterCount = 0;
}

bool setup(BelaContext *context, void *userData)
{
	unsigned int available = kUseAnalog ? context->analogInChannels : context->audioInChannels;
	for(unsigned int c = 0; c < kNumChannels; c++) {
		if(kInputChannels[c] >= available) {
			fprintf(stderr, "piezo-recorder: input %u not available (%u enabled)\n", kInputChannels[c], available);
			return false;
		}
	}
	gSampleRate = kUseAnalog ? context->analogSampleRate : context->audioSampleRate;
	gMaxFrames = (unsigned int)(kMaxSeconds * gSampleRate);
	gRecording.resize((size_t)gMaxFrames * kNumChannels);
	gMeterFrames = (unsigned int)gSampleRate;
	resetMeter();

	mkdir(kRecordingDir, 0755);
	char stamp[32];
	time_t now = time(nullptr);
	strftime(stamp, sizeof(stamp), "%Y%m%d-%H%M%S", localtime(&now));
	gFileName = std::string(kRecordingDir) + "/piezo-" + stamp + ".wav";

	rt_printf("piezo-recorder: recording %u %s input(s) at %d Hz (max %.0f s)\n", kNumChannels,
		kUseAnalog ? "analog" : "audio", (int)gSampleRate, kMaxSeconds);
	rt_printf("piezo-recorder: tap the table; stop the program to save %s\n", gFileName.c_str());
	return true;
}

void printLevel()
{
	// One line per second: per input, mean (expect the bias) and min/max (near 0 V or 4.096 V = clipping)
	char line[256];
	int len = snprintf(line, sizeof(line), "%5.1f s", gWritePos / gSampleRate);
	for(unsigned int c = 0; c < kNumChannels && len < (int)sizeof(line); c++) {
		if(kUseAnalog) {
			float v = kAnalogFullScaleVolts;
			len += snprintf(line + len, sizeof(line) - len, "  | in%u %.3f V [%.3f, %.3f]%s", kInputChannels[c],
				gMeterSum[c] / gMeterFrames * v, gMeterMin[c] * v, gMeterMax[c] * v,
				(gMeterMin[c] <= 0.002f || gMeterMax[c] >= 0.998f) ? " CLIP" : "");
		} else {
			float peak = fmaxf(fabsf(gMeterMin[c]), fabsf(gMeterMax[c]));
			len += snprintf(line + len, sizeof(line) - len, "  | in%u peak %6.1f dBFS%s", kInputChannels[c],
				20.0f * log10f(peak + 1e-9f), peak >= 0.99f ? " CLIP" : "");
		}
	}
	rt_printf("%s\n", line);
}

void render(BelaContext *context, void *userData)
{
	unsigned int frames = kUseAnalog ? context->analogFrames : context->audioFrames;
	for(unsigned int n = 0; n < frames; n++) {
		for(unsigned int c = 0; c < kNumChannels; c++) {
			unsigned int ch = kInputChannels[c];
			float in = kUseAnalog ? analogRead(context, n, ch) : audioRead(context, n, ch);
			if(gWritePos < gMaxFrames)
				gRecording[gWritePos * kNumChannels + c] = in;
			gMeterMin[c] = fminf(gMeterMin[c], in);
			gMeterMax[c] = fmaxf(gMeterMax[c], in);
			gMeterSum[c] += in;
		}
		if(gWritePos < gMaxFrames)
			gWritePos++;
		if(++gMeterCount >= gMeterFrames) {
			printLevel();
			resetMeter();
		}
	}
	if(gWritePos >= gMaxFrames && !gReportedFull) {
		rt_printf("piezo-recorder: buffer full (%.0f s), no longer recording\n", kMaxSeconds);
		gReportedFull = true;
	}
}

void cleanup(BelaContext *context, void *userData)
{
	if(gWritePos == 0)
		return;
	// returns the number of frames written, 0 on error
	if(!AudioFileUtilities::write(gFileName, gRecording.data(), kNumChannels, gWritePos, gSampleRate))
		fprintf(stderr, "piezo-recorder: failed to write %s\n", gFileName.c_str());
	else
		printf("piezo-recorder: saved %.1f s x %u channels to %s\n", gWritePos / gSampleRate, kNumChannels,
			gFileName.c_str());
}
