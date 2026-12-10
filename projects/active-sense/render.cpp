// Active sensing: drive one piezo with a repeating sweep and record what another piezo picks up.
// A touch on the board changes how the sweep travels from transmitter to receiver.
//
// Transmitter: disc 2 across audio out L and R (100 ohm in each lead), driven in opposite phase, so the
// disc sees twice the voltage of one output. Receiver: disc 1 on analog in 0 (gain stage S5).
// Analog in must run at the audio rate (-C4 in settings.json), so input and output frames line up exactly.
// The WAV holds 3 channels per frame: analog in 0, analog in 1 (raw, 0..1 = 0..4.096 V) and the
// sweep sent to audio out L (-1..1; R gets its negative), so the analysis can divide received by sent.
// Saved to /root/recordings/active-<time>.wav when the program stops.
#include <Bela.h>
#include <libraries/AudioFile/AudioFile.h>
#include <cmath>
#include <ctime>
#include <string>
#include <vector>
#include <sys/stat.h>

// Sweep band: 2-5 kHz, where the bridged disc 2 -> disc 1 link is strongest (characterisation run
// active-20261206-133846, 200 Hz-15 kHz). Earlier: 200-1400 Hz arrived only ~3 dB above the noise.
const float kF0 = 2000.0f, kF1 = 5000.0f;	// sweep range (Hz)
const float kSweepS = 0.100f;			// sweep length
const float kPeriodS = 0.250f;			// sweep + silence for the board to ring down (4 sweeps/s)
const float kFadeS = 0.005f;			// raised-cosine fade at both ends (no clicks)
const float kAmplitude = 0.9f;			// of audio full scale
const bool kBridged = true;			// true: L = +sweep, R = -sweep (disc across L and R); false: L only
const float kMaxSeconds = 120.0f;
const unsigned int kNumChannels = 3;		// analog in 0, analog in 1, sweep sent
const char* kRecordingDir = "/root/recordings";
const float kAnalogFullScaleVolts = 4.096f;

std::vector<float> gSweep;			// one period: sweep then silence
unsigned int gSweepPos = 0;
std::vector<float> gRecording;
unsigned int gWritePos = 0, gMaxFrames;
std::string gFileName;
float gSampleRate;

unsigned int gMeterFrames, gMeterCount = 0;
float gMeterMin[2], gMeterMax[2];
bool gReportedFull = false;

void resetMeter()
{
	for(unsigned int c = 0; c < 2; c++) {
		gMeterMin[c] = 1.0f;
		gMeterMax[c] = 0.0f;
	}
	gMeterCount = 0;
}

bool setup(BelaContext *context, void *userData)
{
	if(context->analogInChannels < 2 || context->analogFrames != context->audioFrames) {
		fprintf(stderr, "active-sense: needs analog in at the audio rate (-C4 in settings.json)\n");
		return false;
	}
	gSampleRate = context->audioSampleRate;

	// Linear sweep: phase = 2*pi*(f0*t + (f1-f0)*t^2 / (2*T))
	unsigned int period = (unsigned int)(kPeriodS * gSampleRate);
	unsigned int sweep = (unsigned int)(kSweepS * gSampleRate);
	unsigned int fade = (unsigned int)(kFadeS * gSampleRate);
	gSweep.assign(period, 0.0f);
	for(unsigned int n = 0; n < sweep; n++) {
		double t = n / gSampleRate;
		double phase = 2 * M_PI * (kF0 * t + (kF1 - kF0) * t * t / (2 * kSweepS));
		double env = 1.0;
		if(n < fade)
			env = 0.5 - 0.5 * cos(M_PI * n / fade);
		else if(n >= sweep - fade)
			env = 0.5 - 0.5 * cos(M_PI * (sweep - 1 - n) / fade);
		gSweep[n] = (float)(kAmplitude * env * sin(phase));
	}

	gMaxFrames = (unsigned int)(kMaxSeconds * gSampleRate);
	gRecording.resize((size_t)gMaxFrames * kNumChannels);
	gMeterFrames = (unsigned int)gSampleRate;
	resetMeter();

	mkdir(kRecordingDir, 0755);
	char stamp[32];
	time_t now = time(nullptr);
	strftime(stamp, sizeof(stamp), "%Y%m%d-%H%M%S", localtime(&now));
	gFileName = std::string(kRecordingDir) + "/active-" + stamp + ".wav";

	rt_printf("active-sense: sweep %.0f-%.0f Hz, %.0f ms every %.0f ms, amplitude %.2f, %s\n",
		kF0, kF1, kSweepS * 1000, kPeriodS * 1000, kAmplitude, kBridged ? "bridged L/-R" : "audio out L only");
	rt_printf("active-sense: recording analog in 0, 1 and the sweep; stop the program to save %s\n", gFileName.c_str());
	return true;
}

void render(BelaContext *context, void *userData)
{
	for(unsigned int n = 0; n < context->audioFrames; n++) {
		float out = gSweep[gSweepPos];
		if(++gSweepPos >= gSweep.size())
			gSweepPos = 0;
		audioWrite(context, n, 0, out);
		audioWrite(context, n, 1, kBridged ? -out : 0.0f);

		float in[2] = { analogRead(context, n, 0), analogRead(context, n, 1) };
		if(gWritePos < gMaxFrames) {
			float* f = &gRecording[(size_t)gWritePos * kNumChannels];
			f[0] = in[0];
			f[1] = in[1];
			f[2] = out;
			gWritePos++;
		}
		for(unsigned int c = 0; c < 2; c++) {
			gMeterMin[c] = fminf(gMeterMin[c], in[c]);
			gMeterMax[c] = fmaxf(gMeterMax[c], in[c]);
		}
		if(++gMeterCount >= gMeterFrames) {
			// Peak-to-peak per second: with the sweep running, in0 should swing well beyond its quiet ~25 mV
			float v = kAnalogFullScaleVolts * 1000;
			rt_printf("%5.1f s  | in0 p-p %6.1f mV  | in1 p-p %6.1f mV\n", gWritePos / gSampleRate,
				(gMeterMax[0] - gMeterMin[0]) * v, (gMeterMax[1] - gMeterMin[1]) * v);
			resetMeter();
		}
	}
	if(gWritePos >= gMaxFrames && !gReportedFull) {
		rt_printf("active-sense: buffer full (%.0f s), no longer recording\n", kMaxSeconds);
		gReportedFull = true;
	}
}

void cleanup(BelaContext *context, void *userData)
{
	if(gWritePos == 0)
		return;
	// returns the number of frames written, 0 on error
	if(!AudioFileUtilities::write(gFileName, gRecording.data(), kNumChannels, gWritePos, gSampleRate))
		fprintf(stderr, "active-sense: failed to write %s\n", gFileName.c_str());
	else
		printf("active-sense: saved %.1f s x %u channels to %s\n", gWritePos / gSampleRate, kNumChannels,
			gFileName.c_str());
}
