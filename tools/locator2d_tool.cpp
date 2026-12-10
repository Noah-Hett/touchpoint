// Mac-side tool for the 2D tap locator (projects/tap-locator-2d/locator2d.h), so the offline numbers come
// from the exact code that runs on the Bela.
//   clang++ -std=c++11 -O2 tools/locator2d_tool.cpp -o /tmp/locator2d_tool
//   locator2d_tool build OUT.bin LABELS.csv [...]          templates from labelled taps
//   locator2d_tool triggers WAV                              trigger times (s), one per line
//   locator2d_tool dump  OUT.bin LABELS.csv[,...]            every labelled tap's detector window + full-rate
//                                                           band-passed window, for offline methods (labbook T40)
//   locator2d_tool krrtest KRR.bin TEST.csv[,...]           test taps placed by the learned model (krr.bin)
//   locator2d_tool test  TRAIN.csv[,TRAIN2.csv...] TEST.csv[,...]   test taps placed by templates from train
//                                                           (a tap present in both is left out of its own match)
// LABELS.csv: the camera labeller's format (wav, t_peak_s, x_mm, y_mm, ..., matched, burst; header row).
// Only rows with matched=1 and burst=0 are used. Each row is joined to the detector's trigger at most 40 ms
// before and 5 ms after its peak. Env: REC_DIR (default recordings), TRIGGER_X (default 20), TOPK (default 3), NOTCH50 (0/1).
#include "../projects/tap-locator-2d/locator2d.h"
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <map>
#include <sstream>

double loc2d::kTriggerX = 20.0;
bool loc2d::kNotch50 = false;
int loc2d::kSkipCh = -1;
using namespace loc2d;

static bool readWav(const std::string& path, std::vector<float>& x, int& chans)
{
	std::ifstream f(path, std::ios::binary);
	std::vector<char> d((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
	if(d.size() < 12 || memcmp(&d[0], "RIFF", 4) || memcmp(&d[8], "WAVE", 4))
		return false;
	uint16_t fmt = 0, ch = 0, bits = 0;
	for(size_t p = 12; p + 8 <= d.size();) {
		uint32_t size;
		memcpy(&size, &d[p + 4], 4);
		if(!memcmp(&d[p], "fmt ", 4)) {
			memcpy(&fmt, &d[p + 8], 2);
			memcpy(&ch, &d[p + 10], 2);
			memcpy(&bits, &d[p + 22], 2);
		} else if(!memcmp(&d[p], "data", 4)) {
			if(fmt != 3 || bits != 32 || ch < kCh)
				return false;
			size = std::min<size_t>(size, d.size() - p - 8);
			x.resize(size / 4);
			memcpy(x.data(), &d[p + 8], x.size() * 4);
			chans = ch;
			return true;
		}
		p += 8 + size + (size & 1);
	}
	return false;
}

struct Tap {
	std::string wav;
	double t;
	float x, y;
	std::vector<float> win;
	std::vector<float> full;	// dump only: [channel][kSpanBefore + kSpanAfter] band-passed, full rate
	int src;					// dump only: index of the CSV in the list
};
static const int kFullLen = kSpanBefore + kSpanAfter;

struct Label { double t; float x, y; };

// All labelled taps from one or more CSVs (comma-separated list), windows from the detector
static std::vector<Tap> loadTaps(const std::string& list, int& nLabels, int& nTrig, int& nMissed, bool full = false)
{
	std::map<std::string, std::vector<Label>> byWav;
	std::map<std::string, int> srcOf;
	int src = -1;
	std::stringstream ls(list);
	std::string csv;
	nLabels = 0;
	while(std::getline(ls, csv, ',')) {
		src++;
		std::ifstream f(csv);
		std::string line, hdr;
		std::getline(f, hdr);
		std::vector<std::string> cols;
		{ std::stringstream hs(hdr); std::string c; while(std::getline(hs, c, ',')) cols.push_back(c); }
		auto col = [&](const char* n) { for(size_t i = 0; i < cols.size(); i++) if(cols[i] == n) return (int)i; return -1; };
		int cw = col("wav"), ct = col("t_peak_s"), cx = col("x_mm"), cy = col("y_mm"), cm = col("matched"), cb = col("burst");
		while(std::getline(f, line)) {
			std::vector<std::string> v;
			std::stringstream ss(line); std::string c;
			while(std::getline(ss, c, ',')) v.push_back(c);
			if((int)v.size() <= std::max({ cw, ct, cx, cy, cm, cb }) || v[cm] != "1" || v[cb] != "0")
				continue;
			srcOf[v[cw]] = src;
			byWav[v[cw]].push_back({ atof(v[ct].c_str()), (float)atof(v[cx].c_str()), (float)atof(v[cy].c_str()) });
			nLabels++;
		}
	}
	const char* rd = getenv("REC_DIR");
	std::string dir = rd ? rd : "recordings";
	std::vector<Tap> taps;
	nTrig = nMissed = 0;
	for(auto& kv : byWav) {
		std::vector<float> x;
		int chans = 0;
		if(!readWav(dir + "/" + kv.first, x, chans)) {
			fprintf(stderr, "can't read %s\n", kv.first.c_str());
			exit(1);
		}
		Detector det;
		std::vector<std::pair<double, std::vector<float>>> trig;
		std::vector<int64_t> trigFrame;
		size_t frames = x.size() / chans;
		std::vector<float> filt;
		BandPass bp[kCh];		// same filter as the detector's, kept at full rate for the dump
		if(full)
			filt.resize(frames * kCh);
		for(size_t i = 0; i < frames; i++) {
			if(full)
				for(int c = 0; c < kCh; c++)
					filt[i * kCh + c] = (float)bp[c].process(x[i * chans + c]);
			if(det.process(&x[i * chans])) {
				trig.push_back({ det.triggerFrame() / kRate, std::vector<float>(det.window(), det.window() + kCh * kWinLen) });
				trigFrame.push_back(det.triggerFrame());
			}
		}
		nTrig += trig.size();
		for(auto& lb : kv.second) {
			int best = -1;
			for(size_t k = 0; k < trig.size(); k++)
				if(trig[k].first >= lb.t - 0.040 && trig[k].first <= lb.t + 0.005)
					best = (int)k;
			if(best < 0) {
				nMissed++;
				continue;
			}
			Tap tp{ kv.first, trig[best].first, lb.x, lb.y, trig[best].second, {}, srcOf[kv.first] };
			if(full) {
				tp.full.assign((size_t)kCh * kFullLen, 0.0f);
				for(int c = 0; c < kCh; c++)
					for(int i = 0; i < kFullLen; i++) {
						int64_t fr = trigFrame[best] - kSpanBefore + i;
						if(fr >= 0 && fr < (int64_t)frames)
							tp.full[(size_t)c * kFullLen + i] = filt[fr * kCh + c];
					}
			}
			taps.push_back(tp);
		}
	}
	return taps;
}

int main(int argc, char** argv)
{
	if(getenv("NOTCH50"))
		kNotch50 = atoi(getenv("NOTCH50")) != 0;
	if(getenv("SKIP_CH"))
		kSkipCh = atoi(getenv("SKIP_CH")) - 1;	// 1-based on the command line
	if(getenv("TRIGGER_X"))
		kTriggerX = atof(getenv("TRIGGER_X"));
	int topK = getenv("TOPK") ? atoi(getenv("TOPK")) : 3;
	if(argc == 3 && !strcmp(argv[1], "triggers")) {
		std::vector<float> x;
		int chans = 0;
		if(!readWav(argv[2], x, chans))
			return 1;
		Detector det;
		for(size_t i = 0; i < x.size() / chans; i++)
			if(det.process(&x[i * chans]))
				printf("%.4f\n", det.triggerFrame() / kRate);
		return 0;
	}
	if(argc >= 4 && !strcmp(argv[1], "build")) {
		std::string list = argv[3];
		for(int i = 4; i < argc; i++)
			list += std::string(",") + argv[i];
		int nl, nt, nm;
		std::vector<Tap> taps = loadTaps(list, nl, nt, nm);
		Templates tpl;
		std::vector<float> raw(taps.size() * kNumFeat);
		for(size_t k = 0; k < taps.size(); k++) {
			tpl.add(taps[k].win.data(), taps[k].x, taps[k].y);
			features(taps[k].win.data(), &raw[k * kNumFeat]);
		}
		tpl.save(argv[2]);
		std::string fp = argv[2];	// shortlist features next to the templates: X.bin -> X-feat.bin
		fp = (fp.size() > 4 && fp.substr(fp.size() - 4) == ".bin" ? fp.substr(0, fp.size() - 4) : fp) + "-feat.bin";
		Shortlist::save(fp, raw);
		printf("shortlist features -> %s\n", fp.c_str());
		printf("%zu templates (%d labels, %d not found by the detector, %d triggers) -> %s\n", taps.size(), nl, nm, nt, argv[2]);
		return 0;
	}
	if(argc == 4 && !strcmp(argv[1], "dump")) {
		int nl, nt, nm;
		std::vector<Tap> taps = loadTaps(argv[3], nl, nt, nm, true);
		FILE* f = fopen(argv[2], "wb");
		int32_t h[6] = { (int32_t)taps.size(), kCh, kWinLen, kFullLen, kSpanBefore, kDecim };
		fwrite(h, sizeof h, 1, f);
		for(auto& t : taps) {
			int32_t s = t.src;
			float m[3] = { (float)t.t, t.x, t.y };
			fwrite(&s, 4, 1, f);
			fwrite(m, 4, 3, f);
			fwrite(t.win.data(), 4, t.win.size(), f);
			fwrite(t.full.data(), 4, t.full.size(), f);
		}
		fclose(f);
		printf("%zu taps (%d labels, %d not found by the detector, %d triggers) -> %s\n", taps.size(), nl, nm, nt, argv[2]);
		return 0;
	}
	if(argc == 4 && !strcmp(argv[1], "krrtest")) {
		KRR krr;
		if(!krr.load(argv[2])) {
			fprintf(stderr, "can't load %s\n", argv[2]);
			return 1;
		}
		int nl, nt, nm;
		std::vector<Tap> test = loadTaps(argv[3], nl, nt, nm);
		double ss = 0;
		for(auto& t : test) {
			Match m = krr.predict(t.win.data());
			ss += (m.x - t.x) * (m.x - t.x) + (m.y - t.y) * (m.y - t.y);
			if(getenv("VERBOSE"))
				printf("%s %.3f true %.1f,%.1f est %.2f,%.2f score %.4f\n", t.wav.c_str(), t.t, t.x, t.y, m.x, m.y, m.score);
		}
		printf("krr %d training taps | test %zu taps: RMS %.2f\n", krr.n, test.size(), sqrt(ss / test.size()));
		return 0;
	}
	if(argc == 4 && !strcmp(argv[1], "test")) {
		int nl, nt, nm, nl2, nt2, nm2;
		std::vector<Tap> train = loadTaps(argv[2], nl, nt, nm);
		std::vector<Tap> test = loadTaps(argv[3], nl2, nt2, nm2);
		Templates tpl;
		for(auto& t : train)
			tpl.add(t.win.data(), t.x, t.y);
		tpl.computeNorms();
		int nshort = getenv("SHORTLIST") ? atoi(getenv("SHORTLIST")) : 0;	// 0 = score every template
		Shortlist sl;
		if(nshort) {
			std::vector<float> raw(train.size() * kNumFeat);
			for(size_t k = 0; k < train.size(); k++)
				features(train[k].win.data(), &raw[k * kNumFeat]);
			sl.build(raw, (int)train.size());
		}
		std::vector<double> e;
		int unsure = 0;
		for(auto& t : test) {
			int ex = -1;
			for(size_t k = 0; k < train.size(); k++)
				if(train[k].wav == t.wav && fabs(train[k].t - t.t) < 1e-6)
					ex = (int)k;
			Match m = nshort ? matchShortlist(t.win.data(), tpl, sl, topK, nshort, ex) : match(t.win.data(), tpl, topK, ex);
			if(m.score < kMinScore)
				unsure++;
			e.push_back(hypot(m.x - t.x, m.y - t.y));
			if(getenv("VERBOSE"))
				printf("%s %.3f true %.0f,%.0f est %.0f,%.0f score %.3f\n", t.wav.c_str(), t.t, t.x, t.y, m.x, m.y, m.score);
		}
		std::vector<double> s = e;
		std::sort(s.begin(), s.end());
		double ss = 0;
		int w25 = 0;
		for(double v : e) { ss += v * v; w25 += v <= 25; }
		printf("shortlist %d | trigger %.0f topK %d | train %zu taps (%d missed) | test %zu taps (%d labels, %d missed, %d triggers): "
			"RMS %.1f  median %.1f  within 25 mm %.0f%%  max %.0f  not sure %d\n", nshort, kTriggerX, topK, train.size(), nm,
			test.size(), nl2, nm2, nt2, sqrt(ss / e.size()), s[s.size() / 2], 100.0 * w25 / e.size(), s.back(), unsure);
		return 0;
	}
	fprintf(stderr, "usage: see the comment at the top\n");
	return 1;
}
