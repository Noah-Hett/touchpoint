// Mac-side test: run the locator on a two-channel recording and print triggers (and matches if
// templates are given), to compare against tools/tap_locator_ref.py.
//   clang++ -std=c++11 -O2 tools/test_locator.cpp -o test_locator
//   ./test_locator recordings/piezo-XXXX.wav [templates.bin]
#include "../projects/tap-locator/locator.h"
#include <fstream>
#include <iterator>

static bool readWav(const char* path, std::vector<float>& ch0, std::vector<float>& ch1)
{
	std::ifstream f(path, std::ios::binary);
	std::vector<char> d((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
	if(d.size() < 12 || memcmp(&d[0], "RIFF", 4) || memcmp(&d[8], "WAVE", 4))
		return false;
	uint16_t fmt = 0, chans = 0, bits = 0;
	for(size_t p = 12; p + 8 <= d.size();) {
		uint32_t size;
		memcpy(&size, &d[p + 4], 4);
		if(!memcmp(&d[p], "fmt ", 4)) {
			memcpy(&fmt, &d[p + 8], 2);
			memcpy(&chans, &d[p + 10], 2);
			memcpy(&bits, &d[p + 22], 2);
		} else if(!memcmp(&d[p], "data", 4)) {
			if(fmt != 3 || bits != 32 || chans != 2)
				return false;
			size_t frames = size / 8;
			ch0.resize(frames);
			ch1.resize(frames);
			for(size_t i = 0; i < frames; i++) {
				memcpy(&ch0[i], &d[p + 8 + i * 8], 4);
				memcpy(&ch1[i], &d[p + 8 + i * 8 + 4], 4);
			}
			return true;
		}
		p += 8 + size + (size & 1);
	}
	return false;
}

int main(int argc, char** argv)
{
	if(argc < 2)
		return 1;
	std::vector<float> a, b;
	if(!readWav(argv[1], a, b)) {
		fprintf(stderr, "can't read %s (need 2-channel float WAV)\n", argv[1]);
		return 1;
	}
	locator::Templates tpl;
	bool haveTpl = argc > 2 && tpl.load(argv[2]);
	locator::Detector det;
	for(size_t i = 0; i < a.size(); i++) {
		if(det.process(a[i], b[i])) {
			printf("%.4f", det.triggerFrame() / locator::kRate);
			if(haveTpl) {
				locator::Match m = locator::match(det.window(), tpl);
				printf(" %.0f %.4f %.2f", m.mark, m.score, m.pos);
			}
			printf("\n");
		}
	}
	return 0;
}
