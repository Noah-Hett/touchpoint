// Tap locator: detection, capture and template matching for two piezo channels.
// Plain C++11 with no Bela dependencies, so it also builds on the Mac for testing (test_locator.cpp).
// Must stay identical to the reference in tools/tap_locator_ref.py: change both together.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <algorithm>
#include <cstring>
#include <string>
#include <vector>

namespace locator {

const double kRate = 44100.0;
const double kHpHz = 60.0, kLpHz = 1000.0;
const double kButterQ[2] = { 0.5411961, 1.3065630 };	// 4th-order Butterworth as two biquads
const double kNoiseTcS = 2.0;
const double kWarmupS = 1.0, kWarmupTcS = 0.1;
const double kTriggerX = 15.0;
const double kRefractoryS = 0.35;
const int kPre = 441;					// int(0.010 * 44100)
const int kPost = 882;					// int(0.020 * 44100)
const int kDecim = 4;
const int kMaxLag = 22;					// decimated samples = ±2.0 ms
const int kSpanBefore = kPre + kMaxLag * kDecim;
const int kSpanAfter = kPost + kMaxLag * kDecim;
const int kWinLen = (kSpanBefore + kSpanAfter + kDecim - 1) / kDecim;	// decimated window incl. lag margins
const int kTplLen = kWinLen - 2 * kMaxLag;				// per channel, without margins
const int kRingSize = 4096;						// power of two, > kSpanBefore + kSpanAfter
const float kMinScore = 0.8f;		// below this the match is reported as "not sure"
const float kMarkStepMm = 25.0f;	// calibration mark spacing
const int kMaxMarks = 32;

struct Biquad {
	double b0, b1, b2, a1, a2;
	double x1 = 0, x2 = 0, y1 = 0, y2 = 0;
	void design(bool highpass, double f0, double q)
	{
		double w0 = 2 * M_PI * f0 / kRate, c = cos(w0), s = sin(w0), alpha = s / (2 * q);
		double a0 = 1 + alpha;
		if(highpass) {
			b0 = (1 + c) / 2; b1 = -(1 + c); b2 = (1 + c) / 2;
		} else {
			b0 = (1 - c) / 2; b1 = 1 - c; b2 = (1 - c) / 2;
		}
		b0 /= a0; b1 /= a0; b2 /= a0;
		a1 = -2 * c / a0; a2 = (1 - alpha) / a0;
	}
	double process(double x)
	{
		double y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
		x2 = x1; x1 = x; y2 = y1; y1 = y;
		return y;
	}
};

// Band-pass for one channel: 2 high-pass + 2 low-pass sections; the first is primed on the first sample.
struct BandPass {
	Biquad s[4];
	bool primed = false;
	BandPass()
	{
		s[0].design(true, kHpHz, kButterQ[0]);
		s[1].design(true, kHpHz, kButterQ[1]);
		s[2].design(false, kLpHz, kButterQ[0]);
		s[3].design(false, kLpHz, kButterQ[1]);
	}
	double process(double x)
	{
		if(!primed) {
			s[0].x1 = s[0].x2 = x;
			primed = true;
		}
		for(int k = 0; k < 4; k++)
			x = s[k].process(x);
		return x;
	}
};

// Real-time part: call process() once per frame. When it returns true, a window is ready in window().
class Detector {
public:
	Detector() : ring_(2 * kRingSize, 0.0f), win_(2 * kWinLen, 0.0f) {}

	bool process(float in0, float in1)
	{
		double y[2] = { bp_[0].process(in0), bp_[1].process(in1) };
		unsigned int idx = (unsigned int)(n_ & (kRingSize - 1));
		ring_[idx] = (float)y[0];
		ring_[kRingSize + idx] = (float)y[1];

		bool ready = false;
		if(pending_ && n_ == trig_ + kSpanAfter - 1) {	// last sample of the window has arrived
			capture();
			pending_ = false;
			ready = true;
		}
		double a0 = fabs(y[0]), a1 = fabs(y[1]);
		if(n_ - last_ >= refractory_) {
			if(n_ >= warm_ && a0 / noise_[0] + a1 / noise_[1] > kTriggerX) {
				last_ = n_;
				trig_ = n_;
				pending_ = true;
			} else {
				double k = n_ < warm_ ? kFast : kSlow;
				noise_[0] += k * (a0 - noise_[0]);
				noise_[1] += k * (a1 - noise_[1]);
			}
		}
		n_++;
		return ready;
	}
	const float* window() const { return win_.data(); }	// [channel][kWinLen], decimated
	int64_t triggerFrame() const { return winTrig_; }
	float noise(int ch) const { return (float)noise_[ch]; }

private:
	void capture()
	{
		// Same samples as Python: slice(t - kSpanBefore, t + kSpanAfter, kDecim)
		for(int c = 0; c < 2; c++)
			for(int i = 0; i < kWinLen; i++) {
				int64_t f = trig_ - kSpanBefore + (int64_t)i * kDecim;
				win_[c * kWinLen + i] = ring_[c * kRingSize + (f & (kRingSize - 1))];
			}
		winTrig_ = trig_;
	}
	const double kSlow = 1.0 / (kNoiseTcS * kRate), kFast = 1.0 / (kWarmupTcS * kRate);
	BandPass bp_[2];
	std::vector<float> ring_, win_;
	double noise_[2] = { 1e-6, 1e-6 };
	// Frame counters are signed so "frames since the last trigger" works from the first frame
	int64_t n_ = 0, trig_ = 0, winTrig_ = 0;
	const int64_t refractory_ = (int64_t)(kRefractoryS * kRate);
	int64_t last_ = -refractory_;
	const int64_t warm_ = (int64_t)(kWarmupS * kRate);
	bool pending_ = false;
};

// Templates and matching (not real-time: run in an auxiliary task).
struct Templates {
	int count = 0;
	std::vector<float> marks;		// mm from disc 1
	std::vector<float> data;		// count x (2 * kTplLen)
	std::vector<float> norms;
	std::vector<float> markList;		// distinct marks, ascending
	std::vector<int> markIndex;		// per template: index into markList

	bool load(const std::string& path)
	{
		FILE* f = fopen(path.c_str(), "rb");
		if(!f)
			return false;
		char magic[4];
		uint32_t n, len, maxlag;
		bool ok = fread(magic, 1, 4, f) == 4 && fread(&n, 4, 1, f) == 1 && fread(&len, 4, 1, f) == 1
			&& fread(&maxlag, 4, 1, f) == 1 && !memcmp(magic, "TPL1", 4)
			&& len == (uint32_t)(2 * kTplLen) && maxlag == (uint32_t)kMaxLag;
		if(ok) {
			count = n;
			marks.resize(n);
			data.resize((size_t)n * len);
			ok = fread(marks.data(), 4, n, f) == n && fread(data.data(), 4, data.size(), f) == data.size();
		}
		fclose(f);
		if(!ok)
			return false;
		norms.resize(count);
		for(int t = 0; t < count; t++) {
			double s = 0;
			for(int i = 0; i < 2 * kTplLen; i++)
				s += (double)data[t * 2 * kTplLen + i] * data[t * 2 * kTplLen + i];
			norms[t] = (float)sqrt(s);
		}
		markList.clear();
		for(int t = 0; t < count; t++) {
			bool seen = false;
			for(float m : markList)
				seen = seen || m == marks[t];
			if(!seen)
				markList.push_back(marks[t]);
		}
		std::sort(markList.begin(), markList.end());
		markIndex.resize(count);
		for(int t = 0; t < count; t++)
			for(size_t k = 0; k < markList.size(); k++)
				if(markList[k] == marks[t])
					markIndex[t] = (int)k;
		return markList.size() <= kMaxMarks;
	}
};

struct Match {
	int best = -1;
	float mark = 0, score = -1;
	float pos = 0;			// interpolated position, mm from disc 1
};

// Best lag (decimated samples, 0..2*kMaxLag, sub-sample) of one channel window against one template channel
inline double channelLag(const float* wc, const float* tc)
{
	double tn = 0;
	for(int i = 0; i < kTplLen; i++)
		tn += (double)tc[i] * tc[i];
	tn = sqrt(tn) + 1e-12;
	double vals[2 * kMaxLag + 1];
	int k = 0;
	for(int lag = 0; lag <= 2 * kMaxLag; lag++) {
		double dot = 0, ss = 0;
		for(int i = 0; i < kTplLen; i++) {
			dot += (double)wc[lag + i] * tc[i];
			ss += (double)wc[lag + i] * wc[lag + i];
		}
		vals[lag] = dot / (sqrt(ss) * tn + 1e-12);
		if(vals[lag] > vals[k])
			k = lag;
	}
	double d = 0;
	if(k > 0 && k < 2 * kMaxLag) {
		double den = vals[k - 1] - 2 * vals[k] + vals[k + 1];
		d = den != 0 ? 0.5 * (vals[k - 1] - vals[k + 1]) / den : 0;
	}
	return k + d;
}

// Best template for a captured window: max over lags of the normalised dot product,
// both channels shifted together (keeps the time difference between the discs).
inline Match match(const float* win, const Templates& tpl)
{
	Match m;
	float markScore[kMaxMarks];
	int markBest[kMaxMarks];
	for(size_t k = 0; k < tpl.markList.size(); k++) {
		markScore[k] = -2;
		markBest[k] = -1;
	}
	for(int t = 0; t < tpl.count; t++) {
		float tbest = -2;
		const float* tp = &tpl.data[(size_t)t * 2 * kTplLen];
		for(int lag = 0; lag <= 2 * kMaxLag; lag++) {
			double dot = 0, ss = 0;
			for(int c = 0; c < 2; c++) {
				const float* seg = win + c * kWinLen + lag;
				const float* tc = tp + c * kTplLen;
				for(int i = 0; i < kTplLen; i++) {
					dot += (double)seg[i] * tc[i];
					ss += (double)seg[i] * seg[i];
				}
			}
			float v = (float)(dot / (sqrt(ss) * tpl.norms[t] + 1e-12));
			tbest = v > tbest ? v : tbest;
		}
		int k = tpl.markIndex[t];
		if(tbest > markScore[k]) {
			markScore[k] = tbest;
			markBest[k] = t;
		}
		if(tbest > m.score) {
			m.score = tbest;
			m.best = t;
			m.mark = tpl.marks[t];
		}
	}

	// Interpolate: relative lag d = lag(disc 2) - lag(disc 1) against the best template of the best mark
	// and its neighbouring marks; fit d = a + b * mark and take the mark where d = 0.
	int kb = tpl.markIndex[m.best];
	int k0 = kb > 0 ? kb - 1 : kb, k1 = kb + 1 < (int)tpl.markList.size() ? kb + 1 : kb;
	double sx = 0, sy = 0, sxx = 0, sxy = 0;
	int n = 0;
	for(int k = k0; k <= k1; k++) {
		const float* tp = &tpl.data[(size_t)markBest[k] * 2 * kTplLen];
		double d = channelLag(win + kWinLen, tp + kTplLen) - channelLag(win, tp);
		double x = tpl.markList[k];
		sx += x; sy += d; sxx += x * x; sxy += x * d;
		n++;
	}
	m.pos = m.mark;
	double den = n * sxx - sx * sx;
	if(n >= 2 && den != 0) {
		double b = (n * sxy - sx * sy) / den, a = (sy - b * sx) / n;
		if(b > 0) {
			double lo = n == 3 ? tpl.markList[k0] : m.mark - kMarkStepMm;
			double hi = n == 3 ? tpl.markList[k1] : m.mark + kMarkStepMm;
			double p = -a / b;
			m.pos = (float)(p < lo ? lo : (p > hi ? hi : p));
		}
	}
	return m;
}

} // namespace locator
