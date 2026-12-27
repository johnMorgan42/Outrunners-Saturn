// Just enough of MAME's framework for gew.cpp and multipcm.cpp, which are used as they are
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <memory>
#include <vector>
using u8 = uint8_t; using s16 = int16_t; using offs_t = uint32_t; using device_type = int;
#define ALLOW_SAVE_TYPE(x)
#define BIT(x, n) ((x) >> (n) & 1)
#define save_pointer(...) ((void)0)
#define save_item(...) ((void)0)
#define DEFINE_DEVICE_TYPE(...)
#define DECLARE_DEVICE_TYPE(...)
enum { MULTIPCM, ENDIANNESS_BIG };
template <typename T> auto make_unique_clear(size_t n) { return std::make_unique<T>(n); }
struct machine_config {};
struct feature { static constexpr int SOUND = 0; };
struct sound_stream { virtual void update() = 0; void set_sample_rate(uint32_t) {} };
struct read_stream_view {};
struct write_stream_view {                                  // one sample
	int value = 0;
	int samples() const { return 1; }
	void put_int_clamp(int, int v, int) { value = v; }      // not clamped: what is too loud is dealt with later
};
struct device_t {
	using feature_type = int;
	uint32_t m_clock; sound_stream *m_host = nullptr;
	device_t(const machine_config &, device_type, const char *, device_t *, uint32_t clock) : m_clock(clock) {}
	uint32_t clock() const { return m_clock; }
	virtual void device_start() {} virtual void device_reset() {} virtual void device_clock_changed() {}
	sound_stream *stream_alloc(int, int, float) { return m_host; }
};
struct device_sound_interface {
	device_sound_interface(const machine_config &, device_t &) {}
	virtual void sound_stream_update(sound_stream &, std::vector<read_stream_view> const &, std::vector<write_stream_view> &) = 0;
};
template <int A, int B, int C, int D> struct device_rom_interface {
	const uint8_t *m_rom = nullptr; uint32_t m_low = 0, m_high = 0;       // the two banks behind the first megabyte
	device_rom_interface(const machine_config &, device_t &) {}
	uint8_t read_byte(uint32_t a) const { a &= 0x1fffff; return m_rom[a < 0x100000 ? a : a < 0x180000 ? m_low + a - 0x100000 : m_high + a - 0x180000]; }
	virtual void rom_bank_pre_change() {}
};
