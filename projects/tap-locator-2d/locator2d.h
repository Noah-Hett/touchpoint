// 2D tap locator: detection, capture and template matching for four piezo discs.
// Plain C++11 with no Bela dependencies: the same header builds tools/locator2d_tool.cpp on the Mac,
// which makes the template file and tests the algorithm offline. One implementation, used both ways.
//
// Per channel, sample by sample (44.1 kHz analog input, values 0..1):
//  1. Band-pass 60 Hz - 1 kHz: 2 high-pass + 2 low-pass biquads (4th-order Butterworth each), direct form I,
//     float64; the first high-pass is primed on the first sample (no start-up transient). Optional 50 Hz notch
//     (Q 5) after it when kNotch50 is set.
//  2. Noise level per channel: exponential average of |y| outside taps (fast during the first second).
//  3. Trigger when sum over channels of |y_c| / noise_c > kTriggerX, at least kRefractoryS after the last.
//  4. Window: kPre before to kPost after the trigger, all 4 channels, decimated by kDecim, with kMaxLag margin.
//     Strength gate (9 Dec): the window is dropped if its loudest channel never reaches kMinPeakMv after the
//     trigger (board vibrations from footsteps etc. peak at 1-9 mV; the weakest of 3046 real taps at 21 mV).
// Matching (auxiliary task):
//  5. Score per template = max over lags +-kMaxLag of the normalised dot product of the 4-channel window
//     (channels concatenated and shifted together) with the template.
//  6. Position = score-weighted mean of the positions of the kTopK best templates
//     (weights = score - score of the (kTopK+1)th best + 1e-3). Best score < kMinScore: "not sure".
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <algorithm>
#include <string>
#include <vector>

namespace loc2d {

const int kCh = 4;
const double kRate = 44100.0;
const double kHpHz = 60.0, kLpHz = 1000.0;
const double kButterQ[2] = { 0.5411961, 1.3065630 };
const double kNoiseTcS = 2.0;
const double kWarmupS = 1.0, kWarmupTcS = 0.1;
extern double kTriggerX;			// defined once (render.cpp / tool) so the tool can sweep it
extern bool kNotch50;			// add a 50 Hz notch after the band-pass (defined with kTriggerX)
extern int kSkipCh;			// channel (0-3) treated as silent everywhere, -1 = none (9 Dec: ch3 after its repair)
const double kNotchQ = 5.0;
const double kRefractoryS = 0.30;
const double kFullScaleMv = 4096.0;	// analog input 0..1 = 0..4.096 V
const double kMinPeakMv = 15.0;		// strength gate (step 4)
const int kPre = 441;				// 10 ms
const int kPost = 882;				// 20 ms
const int kDecim = 4;
const int kMaxLag = 22;				// decimated samples = +-2.0 ms
const int kSpanBefore = kPre + kMaxLag * kDecim;
const int kSpanAfter = kPost + kMaxLag * kDecim;
const int kWinLen = (kSpanBefore + kSpanAfter + kDecim - 1) / kDecim;
const int kTplLen = kWinLen - 2 * kMaxLag;	// per channel
const int kRingSize = 4096;
const float kMinScore = 0.8f;
const int kMaxTopK = 8;

struct Biquad {
	double b0 = 0, b1 = 0, b2 = 0, a1 = 0, a2 = 0;
	double x1 = 0, x2 = 0, y1 = 0, y2 = 0;
	void notch(double f0, double q)
	{
		double w0 = 2 * M_PI * f0 / kRate, c = cos(w0), alpha = sin(w0) / (2 * q), a0 = 1 + alpha;
		b0 = 1 / a0; b1 = -2 * c / a0; b2 = 1 / a0;
		a1 = -2 * c / a0; a2 = (1 - alpha) / a0;
	}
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

struct BandPass {
	Biquad s[5];
	bool primed = false;
	int n = kNotch50 ? 5 : 4;
	BandPass()
	{
		s[4].notch(50.0, kNotchQ);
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
		for(int k = 0; k < n; k++)
			x = s[k].process(x);
		return x;
	}
};

// Real-time part: call process() once per frame with the 4 inputs. Returns true when a window is ready.
class Detector {
public:
	Detector() : ring_(kCh * kRingSize, 0.0f), win_(kCh * kWinLen, 0.0f) {}

	bool process(const float* in)
	{
		unsigned int idx = (unsigned int)(n_ & (kRingSize - 1));
		double sum = 0, a[kCh];
		for(int c = 0; c < kCh; c++) {
			double y = c == kSkipCh ? 0.0 : bp_[c].process(in[c]);
			ring_[c * kRingSize + idx] = (float)y;
			a[c] = fabs(y);
			sum += a[c] / noise_[c];
		}
		bool ready = false;
		if(pending_ && n_ == trig_ + kSpanAfter - 1) {
			capture();
			pending_ = false;
			ready = peakMv_ >= kMinPeakMv;
			if(!ready)
				gated_++;
		}
		if(n_ - last_ >= refractory_) {
			if(n_ >= warm_ && sum > kTriggerX) {
				last_ = n_;
				trig_ = n_;
				pending_ = true;
			} else {
				double k = n_ < warm_ ? kFast : kSlow;
				for(int c = 0; c < kCh; c++)
					noise_[c] += k * (a[c] - noise_[c]);
			}
		}
		n_++;
		return ready;
	}
	const float* window() const { return win_.data(); }	// [channel][kWinLen]
	int64_t triggerFrame() const { return winTrig_; }
	int gated() const { return gated_; }			// triggers dropped by the strength gate
	double peakMv() const { return peakMv_; }		// loudest channel after the trigger, last captured window

private:
	void capture()
	{
		for(int c = 0; c < kCh; c++)
			for(int i = 0; i < kWinLen; i++) {
				int64_t f = trig_ - kSpanBefore + (int64_t)i * kDecim;
				win_[c * kWinLen + i] = ring_[c * kRingSize + (f & (kRingSize - 1))];
			}
		winTrig_ = trig_;
		float pk = 0;
		for(int c = 0; c < kCh; c++)
			for(int i = kSpanBefore / kDecim; i < kWinLen; i++)
				pk = std::max(pk, std::fabs(win_[c * kWinLen + i]));
		peakMv_ = pk * kFullScaleMv;
	}
	const double kSlow = 1.0 / (kNoiseTcS * kRate), kFast = 1.0 / (kWarmupTcS * kRate);
	BandPass bp_[kCh];
	std::vector<float> ring_, win_;
	double noise_[kCh] = { 1e-6, 1e-6, 1e-6, 1e-6 };
	int64_t n_ = 0, trig_ = 0, winTrig_ = 0;
	const int64_t refractory_ = (int64_t)(kRefractoryS * kRate);
	int64_t last_ = -refractory_;
	const int64_t warm_ = (int64_t)(kWarmupS * kRate);
	bool pending_ = false;
	int gated_ = 0;
	double peakMv_ = 0;
};

// Template file "TPL2": uint32 count, length (= kCh * kTplLen), maxlag; count x (x_mm, y_mm) float32;
// count x length float32.
struct Templates {
	int count = 0;
	std::vector<float> xy, data, norms;

	bool load(const std::string& path)
	{
		FILE* f = fopen(path.c_str(), "rb");
		if(!f)
			return false;
		char magic[4];
		uint32_t n = 0, len = 0, maxlag = 0;
		bool ok = fread(magic, 1, 4, f) == 4 && fread(&n, 4, 1, f) == 1 && fread(&len, 4, 1, f) == 1
			&& fread(&maxlag, 4, 1, f) == 1 && !memcmp(magic, "TPL2", 4)
			&& len == (uint32_t)(kCh * kTplLen) && maxlag == (uint32_t)kMaxLag;
		if(ok) {
			xy.resize(2 * n);
			data.resize((size_t)n * len);
			ok = fread(xy.data(), 4, 2 * n, f) == 2 * n && fread(data.data(), 4, data.size(), f) == data.size();
			count = n;
		}
		fclose(f);
		if(ok)
			computeNorms();
		return ok;
	}
	void add(const float* win, float x, float y)		// central part of a captured window
	{
		for(int c = 0; c < kCh; c++)
			data.insert(data.end(), win + c * kWinLen + kMaxLag, win + c * kWinLen + kMaxLag + kTplLen);
		xy.push_back(x);
		xy.push_back(y);
		count++;
	}
	void computeNorms()
	{
		norms.resize(count);
		for(int t = 0; t < count; t++) {
			double s = 0;
			for(int i = 0; i < kCh * kTplLen; i++)
				s += (double)data[(size_t)t * kCh * kTplLen + i] * data[(size_t)t * kCh * kTplLen + i];
			norms[t] = (float)sqrt(s);
		}
	}
	bool save(const std::string& path) const
	{
		FILE* f = fopen(path.c_str(), "wb");
		if(!f)
			return false;
		uint32_t h[3] = { (uint32_t)count, (uint32_t)(kCh * kTplLen), (uint32_t)kMaxLag };
		fwrite("TPL2", 1, 4, f);
		fwrite(h, 4, 3, f);
		fwrite(xy.data(), 4, xy.size(), f);
		fwrite(data.data(), 4, data.size(), f);
		fclose(f);
		return true;
	}
};

struct Match {
	float x = 0, y = 0, score = -1;
	int best = -1;
};

// Norm of the window at each lag (all channels): depends only on the window, so computed once per tap
inline void windowNorms(const float* win, float* norms)
{
	for(int lag = 0; lag <= 2 * kMaxLag; lag++) {
		float ss = 0;
		for(int c = 0; c < kCh; c++) {
			const float* seg = win + c * kWinLen + lag;
			for(int i = 0; i < kTplLen; i++)
				ss += seg[i] * seg[i];
		}
		norms[lag] = sqrtf(ss);
	}
}

inline float dot(const float* a, const float* b, int n)
{
	float s0 = 0, s1 = 0, s2 = 0, s3 = 0;	// 4 partial sums so the compiler can pipeline / vectorise
	int i = 0;
	for(; i + 4 <= n; i += 4) {
		s0 += a[i] * b[i];
		s1 += a[i + 1] * b[i + 1];
		s2 += a[i + 2] * b[i + 2];
		s3 += a[i + 3] * b[i + 3];
	}
	for(; i < n; i++)
		s0 += a[i] * b[i];
	return (s0 + s1) + (s2 + s3);
}

// Score of one template: max over lags of the normalised dot product, channels shifted together
inline float templateScore(const float* win, const float* wnorms, const float* tp, float tnorm)
{
	float best = -2;
	for(int lag = 0; lag <= 2 * kMaxLag; lag++) {
		float d = 0;
		for(int c = 0; c < kCh; c++)
			d += dot(win + c * kWinLen + lag, tp + c * kTplLen, kTplLen);
		float v = d / (wnorms[lag] * tnorm + 1e-12f);
		best = v > best ? v : best;
	}
	return best;
}

// exclude: template index to skip (leave-one-out tests), or -1. scores: optional output, count entries.
// cand/ncand: score only these template indices (the shortlist, T45); nullptr = all templates.
inline Match match(const float* win, const Templates& tpl, int topK, int exclude = -1, float* scores = nullptr,
	const int* cand = nullptr, int ncand = 0)
{
	Match m;
	float bs[kMaxTopK + 1];
	int bi[kMaxTopK + 1];
	int nk = 0, K = std::min(topK, kMaxTopK);
	float wn[2 * kMaxLag + 1];
	windowNorms(win, wn);
	int nloop = cand ? ncand : tpl.count;
	for(int j = 0; j < nloop; j++) {
		int t = cand ? cand[j] : j;
		if(t == exclude)
			continue;
		float s = templateScore(win, wn, &tpl.data[(size_t)t * kCh * kTplLen], tpl.norms[t]);
		if(scores)
			scores[t] = s;
		// keep the K+1 best, sorted descending
		int p = nk < K + 1 ? nk++ : K + 1;
		if(p == K + 1 && s <= bs[K])
			continue;
		if(p == K + 1)
			p = K;
		while(p > 0 && bs[p - 1] < s) {
			bs[p] = bs[p - 1];
			bi[p] = bi[p - 1];
			p--;
		}
		bs[p] = s;
		bi[p] = t;
	}
	if(nk == 0)
		return m;
	int use = std::min(K, nk);
	float floorScore = nk > use ? bs[use] : bs[use - 1] - 1e-3f;
	double wx = 0, wy = 0, ws = 0;
	for(int k = 0; k < use; k++) {
		double w = bs[k] - floorScore + 1e-3;
		wx += w * tpl.xy[2 * bi[k]];
		wy += w * tpl.xy[2 * bi[k] + 1];
		ws += w;
	}
	m.x = (float)(wx / ws);
	m.y = (float)(wy / ws);
	m.score = bs[0];
	m.best = bi[0];
	return m;
}

// ---------------------------------------------------------------------------------------------------------------
// Learned model (labbook T40, T42): kernel ridge regression. Features of the detector window: for each of the 6
// channel pairs (i, j), the normalised cross-correlation of channel i's central part with channel j at lags
// +-kMaxLag (45 values), then 3 x the log10 RMS level of each channel over the 20 ms after the trigger minus the
// mean over channels. Prediction = sum_k exp(-gamma |z - Z_k|^2) alpha_k + mean, z = (features - mu) / sd.
// Trained in labbook/make_figures.py (export_krr) and saved as krr.bin.
const int kPairs = 6;
const int kPairA[kPairs] = { 0, 0, 0, 1, 1, 2 }, kPairB[kPairs] = { 1, 2, 3, 2, 3, 3 };
const int kLevelFrom = (kSpanBefore + kDecim - 1) / kDecim, kLevelTo = (kSpanBefore + 882) / kDecim;
const int kNumFeat = kPairs * (2 * kMaxLag + 1) + kCh;

inline void features(const float* win, float* f)
{
	int k = 0;
	for(int p = 0; p < kPairs; p++) {
		const float* a = win + kPairA[p] * kWinLen + kMaxLag;
		float na = sqrtf(dot(a, a, kTplLen)) + 1e-12f;
		for(int lag = 0; lag <= 2 * kMaxLag; lag++) {
			const float* b = win + kPairB[p] * kWinLen + lag;
			float nb = sqrtf(dot(b, b, kTplLen)) + 1e-12f;
			f[k++] = (kPairA[p] == kSkipCh || kPairB[p] == kSkipCh) ? 0.0f : dot(a, b, kTplLen) / (na * nb);
		}
	}
	float lv[kCh], mean = 0;
	for(int c = 0; c < kCh; c++) {
		const float* s = win + c * kWinLen + kLevelFrom;
		lv[c] = log10f(sqrtf(dot(s, s, kLevelTo - kLevelFrom) / (kLevelTo - kLevelFrom)) + 1e-9f);
		if(c != kSkipCh)
			mean += lv[c] / (kSkipCh >= 0 ? kCh - 1 : kCh);
	}
	for(int c = 0; c < kCh; c++)
		f[k++] = c == kSkipCh ? 0.0f : 3.0f * (lv[c] - mean);
}

struct KRR {
	int n = 0, p = 0;
	float gamma = 0, mx = 0, my = 0;
	std::vector<float> mu, sd, Z, alpha;
	bool load(const char* path)
	{
		FILE* f = fopen(path, "rb");
		if(!f)
			return false;
		char magic[4];
		int32_t h[2];
		float g[3];
		bool ok = fread(magic, 1, 4, f) == 4 && !memcmp(magic, "KRR1", 4) && fread(h, 4, 2, f) == 2
			&& fread(g, 4, 3, f) == 3 && h[1] == kNumFeat && h[0] > 0;
		if(ok) {
			n = h[0];
			p = h[1];
			gamma = g[0];
			mx = g[1];
			my = g[2];
			mu.resize(p);
			sd.resize(p);
			Z.resize((size_t)n * p);
			alpha.resize((size_t)n * 2);
			ok = fread(mu.data(), 4, p, f) == (size_t)p && fread(sd.data(), 4, p, f) == (size_t)p
				&& fread(Z.data(), 4, Z.size(), f) == Z.size() && fread(alpha.data(), 4, alpha.size(), f) == alpha.size();
		}
		fclose(f);
		return ok;
	}
	// score = largest kernel value (1 = identical to a training tap, near 0 = unlike any of them)
	Match predict(const float* win) const
	{
		float f[kNumFeat], z[kNumFeat];
		features(win, f);
		for(int i = 0; i < p; i++)
			z[i] = (f[i] - mu[i]) / sd[i];
		double x = 0, y = 0;
		float best = 0;
		int bi = -1;
		for(int k = 0; k < n; k++) {
			const float* zk = &Z[(size_t)k * p];
			float d2 = 0;
			for(int i = 0; i < p; i++) {
				float d = z[i] - zk[i];
				d2 += d * d;
			}
			float kv = expf(-gamma * d2);
			x += kv * alpha[2 * k];
			y += kv * alpha[2 * k + 1];
			if(kv > best) {
				best = kv;
				bi = k;
			}
		}
		Match m;
		m.x = (float)x + mx;
		m.y = (float)y + my;
		m.score = best;
		m.best = bi;
		return m;
	}
};

// Shortlist (labbook T45): the N templates whose features (as above) are nearest to the tap's, after scaling each
// feature by its mean and standard deviation over the templates. Template matching then scores only those N.
// File "TFT1": uint32 count, nfeat; count x nfeat float32 (raw features, same order as templates.bin).
struct Shortlist {
	int n = 0;
	std::vector<float> mu, sd, Z;
	void build(const std::vector<float>& raw, int count)
	{
		n = count;
		mu.assign(kNumFeat, 0);
		sd.assign(kNumFeat, 0);
		for(int i = 0; i < kNumFeat; i++) {
			double s = 0, ss = 0;
			for(int t = 0; t < n; t++)
				s += raw[(size_t)t * kNumFeat + i];
			double m = s / n;
			for(int t = 0; t < n; t++) {
				double d = raw[(size_t)t * kNumFeat + i] - m;
				ss += d * d;
			}
			mu[i] = (float)m;
			sd[i] = (float)(sqrt(ss / n) + 1e-9);
		}
		Z.resize((size_t)n * kNumFeat);
		for(int t = 0; t < n; t++)
			for(int i = 0; i < kNumFeat; i++)
				Z[(size_t)t * kNumFeat + i] = (raw[(size_t)t * kNumFeat + i] - mu[i]) / sd[i];
	}
	bool load(const std::string& path)
	{
		FILE* f = fopen(path.c_str(), "rb");
		if(!f)
			return false;
		char magic[4];
		uint32_t h[2];
		bool ok = fread(magic, 1, 4, f) == 4 && !memcmp(magic, "TFT1", 4) && fread(h, 4, 2, f) == 2
			&& h[1] == (uint32_t)kNumFeat && h[0] > 0;
		std::vector<float> raw;
		if(ok) {
			raw.resize((size_t)h[0] * kNumFeat);
			ok = fread(raw.data(), 4, raw.size(), f) == raw.size();
		}
		fclose(f);
		if(ok)
			build(raw, h[0]);
		return ok;
	}
	static bool save(const std::string& path, const std::vector<float>& raw)
	{
		FILE* f = fopen(path.c_str(), "wb");
		if(!f)
			return false;
		uint32_t h[2] = { (uint32_t)(raw.size() / kNumFeat), (uint32_t)kNumFeat };
		fwrite("TFT1", 1, 4, f);
		fwrite(h, 4, 2, f);
		fwrite(raw.data(), 4, raw.size(), f);
		fclose(f);
		return true;
	}
	// indices of the N nearest templates -> out (N entries); returns how many were written
	int select(const float* win, int N, int* out) const
	{
		float f[kNumFeat], z[kNumFeat];
		features(win, f);
		for(int i = 0; i < kNumFeat; i++)
			z[i] = (f[i] - mu[i]) / sd[i];
		std::vector<std::pair<float, int>> d(n);
		for(int t = 0; t < n; t++) {
			const float* zt = &Z[(size_t)t * kNumFeat];
			float d2 = 0;
			for(int i = 0; i < kNumFeat; i++) {
				float v = z[i] - zt[i];
				d2 += v * v;
			}
			d[t] = std::make_pair(d2, t);
		}
		N = std::min(N, n);
		std::partial_sort(d.begin(), d.begin() + N, d.end());
		for(int k = 0; k < N; k++)
			out[k] = d[k].second;
		return N;
	}
};

// Shortlist then template matching (T45)
inline Match matchShortlist(const float* win, const Templates& tpl, const Shortlist& sl, int topK, int N,
	int exclude = -1)
{
	std::vector<int> cand(N);
	int nc = sl.select(win, N, cand.data());
	return match(win, tpl, topK, exclude, nullptr, cand.data(), nc);
}

} // namespace loc2d
