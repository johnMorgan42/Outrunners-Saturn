/* Sound effects: samples in sound memory, played by writing the sound chip's registers directly.
   The sound processor stays switched off. */
#include "types.h"

#define SRAM 0x25A00000
#define SLOT(s, r) R16(0x25B00000 + (s) * 0x20 + (r))
typedef struct { u32 start; u16 length, loop, pitch; u8 level, eight; } Snd;
#define SND ((const volatile Snd *)SRAM)
#define ONE_SHOTS 8                                 /* slots 8 to 15; loops use the slot with their own number */
#define NONE 0xFF

static int next_shot;
static FAR u8 loop_on[32];

static void smpc(int c)
{
    u32 guard = 2000000;
    while ((R8(0x20100063) & 1) && --guard) ;
    R8(0x20100063) = 1;
    R8(0x2010001F) = c;
    guard = 2000000;
    while ((R8(0x20100063) & 1) && --guard) ;
}

/* Sound memory may only be written after this. */
void sound_init(void)
{
    int s, r;
    smpc(0x07);                                     /* sound processor off */
#ifdef ECHO                                         /* test: leave the effect processor writing to memory, as after the console's start-up jingle */
    R16(0x25B00402) = 2 << 7 | 0x30000 >> 13;       /* 64 KB from 0x30000 */
    for (s = 0; s < 0x80; s += 2) { R16(0x25B00700 + s) = 0x7FF8; if (s < 0x40) R16(0x25B00780 + s) = 0; }
    for (s = 0; s < 128; s++) { R16(0x25B00C00 + s * 4) = 0; R16(0x25B00C02 + s * 4) = s & 4 ? 0x4000 : 0xC000; }
    for (s = 0; s < 128; s++) { R16(0x25B00800 + s * 8) = 0; R16(0x25B00802 + s * 8) = 1 << 13; R16(0x25B00804 + s * 8) = s == 5 ? 0x4002 : 2; R16(0x25B00806 + s * 8) = 0x8000; }
#endif
    R16(0x25B00400) = 0x020F;                       /* 512 KB memory, full volume */
#ifndef NO_ECHO_FIX
    /* The console's start-up jingle leaves the effect processor running: its echo goes on being written over 64 KB of sound memory. An empty program stops it. */
    for (s = 0; s < 0x400; s += 2) R16(0x25B00800 + s) = 0;
    for (s = 0; s < 0x80; s += 2) R16(0x25B00700 + s) = 0;
    R16(0x25B00402) = 0;
#endif
    for (s = 0; s < 32; s++) {
        for (r = 0; r < 0x18; r += 2) SLOT(s, r) = 0;
        SLOT(s, 0x0A) = 0x1F;
    }
    SLOT(0, 0) = 0x1000;                            /* let go of every slot */
    SLOT(16, 0x16) = 7 << 5 | 0x1F;                 /* disc audio, left and right */
    SLOT(17, 0x16) = 7 << 5 | 0x0F;
}

static u16 slot_start(int slot, int id, int loops)
{
    const volatile Snd *s = &SND[id];
    u32 at = s->start;
    SLOT(slot, 0x02) = at;
    SLOT(slot, 0x04) = loops ? s->loop : 0;
    SLOT(slot, 0x06) = s->length - 1;
    SLOT(slot, 0x08) = 0x1F;                        /* straight to full level and stay there */
    SLOT(slot, 0x0A) = 0x1F;
    SLOT(slot, 0x0C) = s->level;
    SLOT(slot, 0x0E) = 0;
    SLOT(slot, 0x10) = s->pitch;
    SLOT(slot, 0x12) = 0;
    SLOT(slot, 0x14) = 0;
    SLOT(slot, 0x16) = 7 << 13;
    return (loops ? 0x20 : 0) | (s->eight ? 0x10 : 0) | (at >> 16 & 15);
}

/* The crowd's cheer comes in, goes round for as long as the arcade's and fades: 390/60 s, then 26 dB a second, which the sound chip does by itself.
   Two can be heard at once, as there. A third only makes one of them last longer. */
#define CHEER 27                                    /* its two slots */
static int cheer[2];

void cheer_step(int fields)                         /* 60 a second */
{
    int i;
    for (i = 0; i < 2; i++) if (cheer[i] && (cheer[i] -= fields) <= 0) { cheer[i] = 0; SLOT(CHEER + i, 0) = 0x1000 | (SLOT(CHEER + i, 0) & 0x7FF); }
}

static void cheer_start(void)
{
    int i = cheer[0] > cheer[1], slot = CHEER + i;  /* the one that ends first */
    volatile int spin = 60;
    u16 c;
    if (!cheer[i]) {
        SLOT(slot, 0x0A) = 0x1F; SLOT(slot, 0) = 0x1000 | (SLOT(slot, 0) & 0x7FF);
        while (spin--) ;
        c = slot_start(slot, S_CROWD, 1);
        SLOT(slot, 0x0A) = 15 << 10 | 11;
        SLOT(slot, 0) = 0x1800 | c;
    }
    cheer[i] = 390;
}

void sound_play(int id)
{
    int slot = ONE_SHOTS + next_shot;
    volatile int spin = 60;
    u16 c;
    if (id < 0) return;
    if (id == S_CROWD) { cheer_start(); return; }
    next_shot = (next_shot + 1) & 7;
    SLOT(slot, 0) = 0x1000 | (SLOT(slot, 0) & 0x7FF);   /* stop what it played before */
    while (spin--) ;
    c = slot_start(slot, id, 0);
    SLOT(slot, 0) = 0x1800 | c;
}

/* Which voices the looping sounds use from now on, and to which side they go. */
static int voice, side;
void sound_voices(int first, int pan) { voice = first; side = pan; }

/* Keep a looping sound going in one slot: STEP is its speed (1024 = as recorded), QUIET its attenuation (NONE = stop). */
static void keep_loop(int slot, int id, int step, int quiet)
{
    int oct = 0, tl;
    u16 p = SND[id].pitch;
    if (quiet >= NONE) {
        if (loop_on[slot]) { loop_on[slot] = 0; SLOT(slot, 0) = 0x1000 | (SLOT(slot, 0) & 0x7FF); }
        return;
    }
    if (!loop_on[slot]) {
        u16 c = slot_start(slot, id, 1);
        loop_on[slot] = 1; SLOT(slot, 0x0C) = NONE;
        SLOT(slot, 0x16) = 7 << 13 | side << 8; SLOT(slot, 0) = 0x1800 | c;
    }
    step = ((p & 0x3FF) + 1024) * step >> 10;
    oct = (s32)((u32)p << 17) >> 28;
    while (step >= 2048) { step >>= 1; oct++; }
    while (step < 1024) { step <<= 1; oct--; }
    SLOT(slot, 0x10) = (oct & 15) << 11 | (step & 0x3FF);
    tl = SND[id].level + quiet;
    SLOT(slot, 0x0C) = tl > 255 ? 255 : tl;
}

void sound_loop(int id, int step, int quiet) { keep_loop(voice + id, id, step, quiet); }

/* The engine of a computer's car, voice N of two: KIND is one of seven engines, PAN the side it is on. */
void sound_other(int n, int kind, int step, int quiet, int pan)
{
    static u8 playing[2];
    if (playing[n] != kind) { keep_loop(23 + n, 0, 1024, NONE); playing[n] = kind; }
    side = pan;
    keep_loop(23 + n, S_OTHERS + kind, step, quiet);
    if (quiet < NONE) SLOT(23 + n, 0x16) = 7 << 13 | pan << 8;
}

void sound_quiet(void)                              /* every looping sound off; a cheer fades */
{
    int i;
    for (i = 0; i < 5; i++) { voice = 0; sound_loop(i, 1024, NONE); voice = 18; sound_loop(i, 1024, NONE); }
    keep_loop(23, 0, 1024, NONE); keep_loop(24, 0, 1024, NONE);
    cheer_step(999);
    voice = 0;
}

/* Swap sounds 0 and 1, the engine: both heads, then the samples, which start behind the last head. */
void sound_engine(const void *file, u32 size)
{
    const u32 *s = file;
    volatile u32 *d = (volatile u32 *)SRAM;
    u32 at;
    sound_quiet();
    for (at = 0; at < 24; at += 4) *d++ = *s++;
    d = (volatile u32 *)(SRAM + SND[0].start);
    for (; at < size; at += 4) *d++ = *s++;
}

/* A song: a ring in sound memory that one voice plays round and round, in front of which more is written. */
#define RING 0x78000                                /* the last 32 KB */
#define SAMPLES 16384
#define VOICE 25
#define SECTOR 1984
static int ring_at, ring_on, ring_quiet, ring_room;    /* ring_room: how much there was, which only grows until more is written */

void stream_stop(void)
{
    SLOT(VOICE, 0) = 0x1000 | (SLOT(VOICE, 0) & 0x7FF);
    ring_at = ring_on = ring_room = 0;
}

void stream_quiet(int q) { ring_quiet = q; SLOT(VOICE, 0x0C) = q; }     /* 0: loud, each step 3/8 dB less */

int stream_room(void)                               /* for another sector? */
{
    int room = SAMPLES - ring_at;
    if (ring_on) {
        R16(0x25B00408) = VOICE << 11;              /* which quarter it is playing; the one it is in may not be touched */
        room = ((R16(0x25B00408) >> 7 & 15) * 4096 - ring_at) & (SAMPLES - 1);
        if (room > 12288 + 2048 || room < ring_room) { stream_stop(); room = SAMPLES; }     /* nearly caught up, or already past: silence until there is more */
        else ring_room = room;
    }
    return room >= SECTOR + 16;
}

__attribute__((optimize("Os"))) static void stream_go(void)
{
    SLOT(VOICE, 0x02) = RING & 0xFFFF; SLOT(VOICE, 0x04) = 0; SLOT(VOICE, 0x06) = SAMPLES - 1;
    SLOT(VOICE, 0x08) = SLOT(VOICE, 0x0A) = 0x1F;
    SLOT(VOICE, 0x0C) = ring_quiet;
    SLOT(VOICE, 0x0E) = SLOT(VOICE, 0x10) = SLOT(VOICE, 0x12) = SLOT(VOICE, 0x14) = 0;
    SLOT(VOICE, 0x16) = 7 << 13;
    SLOT(VOICE, 0) = 0x1820 | RING >> 16;
    R16(0x25B00408) = VOICE << 11;                  /* stream_room() asks where it is */
    ring_on = 1;
}

/* The song stands still and carries on from there. What is waiting in the ring is turned so that the quarter being played comes first. */
__attribute__((optimize("Os"))) void stream_pause(int go)
{
    static int held;
    int q, i, j;
    if (go) { if (held) stream_go(); held = 0; return; }
    if (!(held = ring_on)) return;
    R16(0x25B00408) = VOICE << 11; q = R16(0x25B00408) >> 7 & 3;
    i = ring_at; stream_stop(); ring_at = (i - q * 4096) & (SAMPLES - 1);
    for (i = 0; i < 2048; i++) {
        volatile u32 *d = (volatile u32 *)(SRAM + RING) + i;
        u32 v[4];
        for (j = 0; j < 4; j++) v[j] = d[((q + j) & 3) * 2048];
        for (j = 0; j < 4; j++) d[j * 2048] = v[j];
    }
}

void stream_sector(volatile u32 *from)
{
    u8 shift[64];
    int i, j;
    for (i = 0; i < 16; i++) ((u32 *)(void *)shift)[i] = *from;
    for (i = 0; i < 31; i++) {
        int up = 1 << shift[i];
        volatile u32 *d;
        for (j = 0; j < 16; j++, ring_at = (ring_at + 4) & (SAMPLES - 1)) {
            u32 v = *from;
            d = (volatile u32 *)(SRAM + RING + ring_at * 2);
            d[0] = ((s8)(v >> 24) * up) << 16 | ((s8)(v >> 16) * up & 0xFFFF);
            d[1] = ((s8)(v >> 8) * up) << 16 | ((s8)v * up & 0xFFFF);
        }
    }
    if (ring_on) ring_room -= SECTOR;
    else if (ring_at >= 4 * SECTOR) stream_go();
}

/* The announcer: 4 bits a sample, unpacked a little ahead of the voice that plays a small ring (convert_voices.py). */
#define SAY_RING 0x76800                            /* between the effects and the songs' ring */
#define SAY_SAMPLES 3070                            /* and the first two once more behind them: the voice blends into them as it goes round */
#define SAY_BEHIND 700                              /* stays clear of what is being played: the timer only tells about where that is */
#define SAY_VOICE 26
static FAR struct { const u8 *from; int left, wrote, sample, step, on, next; u32 played, part; const u32 *bank; u16 last; } say;

static void say_more(int most)
{
    static const u16 size[89] = { 7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130,
        143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878,
        2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500,
        20350, 22385, 24623, 27086, 29794, 32767 };
    int room = (int)say.played + SAY_SAMPLES - SAY_BEHIND - say.wrote, i;
    if (room > most) room = most;
    for (; room >= 2; room -= 2, say.wrote += 2) {
        u32 pair = 0;
        for (i = 4; i >= 0; i -= 4) {
            int c = 0, st, q;
            if (say.left > 0) {
                c = *say.from >> i & 15; say.left--;
                st = size[say.step]; q = st >> 3;
                if (c & 4) q += st;
                if (c & 2) q += st >> 1;
                if (c & 1) q += st >> 2;
                say.sample += c & 8 ? -q : q;
                if (say.sample > 32767) say.sample = 32767;
                if (say.sample < -32768) say.sample = -32768;
                say.step += c & 4 ? ((c & 3) + 1) * 2 : -1;
                if (say.step < 0) say.step = 0;
                if (say.step > 88) say.step = 88;
            } else say.sample = 0;
            pair = pair << 16 | (say.sample & 0xFFFF);
        }
        say.from++;
        i = say.wrote % SAY_SAMPLES;
        R32(SRAM + SAY_RING + i * 2) = pair;
        if (!i) R32(SRAM + SAY_RING + SAY_SAMPLES * 2) = pair;
    }
}

void say_stop(void)
{
    SLOT(SAY_VOICE, 0) = 0x1000 | (SLOT(SAY_VOICE, 0) & 0x7FF);
    say.on = 0; say.next = -1;
}

/* Say line N of a file in memory: {count, {place, samples, level} per line}. NOW: the timer */
void say_line(const void *bank, int n, u16 now)
{
    const u32 *line = (const u32 *)bank + 1 + 3 * n;
    say_stop();
    say.bank = bank; say.from = (const u8 *)bank + line[0]; say.left = line[1];
    say.wrote = say.sample = say.step = say.played = say.part = 0;
    say_more(1600);
    SLOT(SAY_VOICE, 0x02) = SAY_RING & 0xFFFF; SLOT(SAY_VOICE, 0x04) = 0; SLOT(SAY_VOICE, 0x06) = SAY_SAMPLES;
    SLOT(SAY_VOICE, 0x08) = SLOT(SAY_VOICE, 0x0A) = 0x1F;
    SLOT(SAY_VOICE, 0x0C) = line[2]; SLOT(SAY_VOICE, 0x0E) = 0;
    SLOT(SAY_VOICE, 0x10) = 13 << 11 | 462;         /* 8000 Hz */
    SLOT(SAY_VOICE, 0x12) = SLOT(SAY_VOICE, 0x14) = 0; SLOT(SAY_VOICE, 0x16) = 7 << 13;
    SLOT(SAY_VOICE, 0) = 0x1820 | SAY_RING >> 16;
    say.on = 1; say.last = now;
}

void say_then(int n) { say.next = n; }              /* and that one after it */

/* Once per frame. Returns 0 when nobody speaks. */
int say_step(u16 now)
{
    if (!say.on) return 0;
    say.part += (u16)(now - say.last) * (R16(0x25F80004) & 1 ? 2515 : 2497);     /* 8000 Hz against the timer's 209955, or 208496 at 50 Hz, in 1/65536 */
    say.last = now; say.played += say.part >> 16; say.part &= 0xFFFF;
    say_more(800);
    if (say.left <= 0) {
        if (say.on == 1) { say.on = say.wrote + 2; }                /* the ring is silent from here on */
        if ((int)say.played >= say.on) { int n = say.next; const void *bank = say.bank; say_stop(); if (n >= 0) say_line(bank, n, now); }
    }
    return say.on;
}
