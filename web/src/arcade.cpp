// The sound board of the arcade OutRunners: a Z80 with its program, a YM3438 and a 315-5560 (MultiPCM). It is told what to play as the game does
// it, by a byte in the memory that it shares with the game's processor. The chips are those of MAME (ymfm, gew, multipcm), the Z80 is superzazu's.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include "ymfm/ymfm_opn.h"
#include "gew/emu.h"
#define private public
#define protected public
#include "gew/multipcm.h"
#undef private
#undef protected
extern "C" {
#include "z80.h"
}

static constexpr double CLOCK = 32215900 / 4;
static constexpr int YM_CLOCKS = 144, HZ = 44100;
static constexpr double PCM_RATE = 40000000 / 4 / 224., PCM_CLOCKS = CLOCK / PCM_RATE, LEAD = 14;       // seconds that pass in silence

struct Board : ymfm::ymfm_interface, sound_stream {
	const uint8_t *prog; uint8_t ram[0x2000] = {}, control[4] = {}, input = 0, dummy = 0; uint32_t bank = 0;
	z80 cpu; ymfm::ym3438 ym; multipcm_device pcm; int64_t now = 0, timer[2] = {-1, -1}, busy = 0; bool line = false;
	int64_t ym_n = 0, pcm_n = 0; std::vector<float> fm, wave; std::vector<write_stream_view> out{2}; std::vector<read_stream_view> in; bool both;

	Board(const uint8_t *program, const uint8_t *samples, bool both) : prog(program), ym(*this), pcm(machine_config(), "", nullptr, 10000000), both(both) {
		pcm.m_rom = samples; pcm.m_host = this; pcm.device_start(); pcm.device_reset(); ym.reset();
		z80_init(&cpu); cpu.userdata = this;
		cpu.read_byte = [](void *b, uint16_t a) { return ((Board *)b)->read(a); }; cpu.write_byte = [](void *b, uint16_t a, uint8_t v) { ((Board *)b)->write(a, v); };
		cpu.port_in = [](z80 *z, uint8_t a) { return ((Board *)z->userdata)->port_read(a); }; cpu.port_out = [](z80 *z, uint8_t a, uint8_t v) { ((Board *)z->userdata)->port_write(a, v); };
	}
	uint8_t read(uint16_t a) { return a < 0xa000 ? prog[a] : a < 0xc000 ? prog[(bank * 0x2000 + a - 0xa000) & 0x7ffff] : a < 0xe000 ? 0 : ram[a - 0xe000]; }
	void write(uint16_t a, uint8_t v) { if (a >= 0xe000) ram[a - 0xe000] = v; else if (a >= 0xc000) { update(); pcm.write(a & 0x1fff, v); } }
	uint8_t port_read(uint8_t a) { if ((a & 0xf0) == 0x80) { update(); return ym.read(a & 3); } return a == 0xf1 ? dummy : 0xff; }
	void port_write(uint8_t a, uint8_t v) {
		switch (a & 0xf0) {
			case 0x80: update(); ym.write(a & 3, v); break;
			case 0xa0: bank = (bank & ~0x3f) | (v & 0x3f); break;
			case 0xb0: update(); pcm.m_high = (v >> 3 & 7) * 0x80000; pcm.m_low = (v & 7) * 0x80000; break;
			case 0xc0: if (a & 1) { input &= v; irq(); } break;
			case 0xd0: if (!(a & 8)) { control[a & 3] = v; irq(); } break;
			case 0xf0: if (a == 0xf1) dummy = v; break;
		}
	}
	void irq() {
		uint8_t on = input & ~control[3] & 7; int v = 0; line = on;
		while (on && !(on & 1)) on >>= 1, v++;
		if (line) z80_gen_int(&cpu, 2 * v); else cpu.int_pending = 0;
	}
	void ymfm_update_irq(bool on) override { for (int i = 0; i < 3; i++) if (control[i] == 0) input = on ? input | 1 << i : input & ~(1 << i); irq(); }
	void ymfm_set_timer(uint32_t n, int32_t clocks) override { timer[n] = clocks < 0 ? -1 : now + clocks; }
	void ymfm_set_busy_end(uint32_t clocks) override { busy = now + clocks; }
	bool ymfm_is_busy() override { return now < busy; }

	void update() override {                                // both chips, up to now
		for (; (ym_n + 1) * YM_CLOCKS <= now; ym_n++) { ymfm::ym3438::output_data d; ym.generate(&d); fm.push_back((both ? (d.data[0] + d.data[1]) * .5f : d.data[1]) * (.4f / 32768)); }
		for (; (pcm_n + 1) * PCM_CLOCKS <= now; pcm_n++) { pcm.sound_stream_update(*this, in, out); wave.push_back((both ? (out[0].value + out[1].value) * .5f : out[1].value) / 32768.f); }
	}
	void run(double seconds) {
		for (int64_t end = seconds * CLOCK; now < end;) {
			cpu.cyc = 0; if (line) cpu.int_pending = 1; z80_step(&cpu); now += cpu.cyc;
			for (int n = 0; n < 2; n++) if (timer[n] >= 0 && now >= timer[n]) { update(); int64_t t = now; now = timer[n]; timer[n] = -1; m_engine->engine_timer_expired(n); now = t; }
			if ((now & 0xfff) < 24) update();
		}
		update();
	}
};

// from a chip's rate to 44100 Hz, added to OUT
static void resample(const std::vector<float> &x, double rate, std::vector<float> &out) {
	constexpr int HALF = 24, STEPS = 512; double cut = std::min(1., HZ / rate) * .96; static std::vector<float> table; table.assign((2 * HALF) * (STEPS + 1), 0);
	for (int s = 0; s <= STEPS; s++) for (int k = 0; k < 2 * HALF; k++) {
		double t = k - HALF + 1 - s / double(STEPS), w = std::abs(t) < HALF ? .42 + .5 * std::cos(M_PI * t / HALF) + .08 * std::cos(2 * M_PI * t / HALF) : 0;
		table[s * 2 * HALF + k] = w * (t == 0 ? cut : std::sin(M_PI * cut * t) / (M_PI * t));
	}
	for (size_t i = 0; i < out.size(); i++) {
		double p = i * rate / HZ; int64_t at = p; const float *h = &table[int((p - at) * STEPS + .5) * 2 * HALF]; float y = 0;
		if (at < HALF) continue;
		if (at + HALF >= (int64_t)x.size()) break;
		for (int k = 0; k < 2 * HALF; k++) y += h[k] * x[at - HALF + 1 + k];
		out[i] += y;
	}
}

// MODE 0: codes, GAP fields from one to the next, each second one a second before the end of its time. 1: the same, and on for 55 seconds.
// 2: the engine; CODES are steps of 150 fields that set registers. BOTH: the middle of left and right instead of left. The sound is at half level.
extern "C" float *record(const uint8_t *program, const uint8_t *samples, const char *codes, int gap, int mode, int engine, int both, int *length) {
	Board b(program, samples, both); auto send = [&](int c) { b.ram[0x700] = c; }; double t0 = 1;           // second 14 of the recording
	b.run(.18); send(0x1f); b.ram[0x710] = 0; b.ram[0x712] = 0x20; b.run(.6); send(0); b.run(t0);
	std::vector<std::string> list; for (const char *p = codes; *p;) { while (*p == ' ') p++; const char *q = p; while (*q && *q != ' ') q++; if (q > p) list.emplace_back(p, q); p = q; }
	std::map<int, int> regs; double end = 0; b.fm.clear(); b.wave.clear(); double from = b.now / CLOCK;
	double fm0 = b.ym_n * double(YM_CLOCKS) / CLOCK, pcm0 = b.pcm_n / PCM_RATE; (void)fm0; (void)pcm0;
	if (mode == 2) {
		b.run(from + 2 / 3.); b.ram[0x713] = engine; b.ram[0x714] = 0x10; b.ram[0x710] = 1; b.ram[0x712] = 0xa0; b.run(from + 1);
		for (size_t i = 0; i < list.size(); i++) {
			for (const char *p = list[i].c_str(); *p;) { char *q; int k = strtol(p, &q, 16), v = strtol(q + 1, &q, 16); regs[k] = v; p = *q ? q + 1 : q; }
			for (int f = 0; f < 150; f++) { for (auto &r : regs) b.ram[0x700 + r.first] = r.second; b.run(from + 1 + (i * 150 + f + 1) / 60.); }
		}
		end = 1 + list.size() * 2.5;
	} else {
		for (size_t i = 0; i < list.size(); i++) { b.run(from + 1 + ((i / 2 + i % 2) * gap - (i % 2) * 60) / 60. + .0172); send(strtol(list[i].c_str(), 0, 16)); }
		end = 1 + (mode ? 3300 / 60. + 1 : (list.size() + 1) / 2 * gap / 60.); b.run(from + end);
	}
	size_t lead = LEAD * HZ, n = end * HZ; std::vector<float> y(n); resample(b.fm, CLOCK / YM_CLOCKS, y); resample(b.wave, PCM_RATE, y);
	float *out = (float *)calloc(lead + n, 4); for (size_t i = 0; i < n; i++) out[lead + i] = y[i] * .5f;
	*length = lead + n; return out;
}

#ifndef __EMSCRIPTEN__
int main(int c, char **v) {                                 // epr-15550 the two sample ROMs in one file, then as above, OUT.f32
	auto file = [](const char *n) { FILE *f = fopen(n, "rb"); fseek(f, 0, 2); std::vector<uint8_t> b(ftell(f)); rewind(f); if (fread(b.data(), 1, b.size(), f)) {} fclose(f); return b; };
	auto p = file(v[1]), s = file(v[2]); int n; float *y = record(p.data(), s.data(), v[3], atoi(v[4]), atoi(v[5]), atoi(v[6]), atoi(v[7]), &n);
	FILE *f = fopen(v[8], "wb"); fwrite(y, 4, n, f); fclose(f);
}
#endif
