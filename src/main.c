/* OutRunners Saturn test: the whole course, 31 stages, six to a race.
 * Road, projection and scenery scaling follow the arcade program; see NOTES.md
 * for the V60 addresses. Bare metal: no SDK, no interrupts, no BIOS calls. */
#include "types.h"
#include "best.h"
#include "cable.h"

#define VDP1_VRAM 0x25C00000
#define VDP1(r)   R16(0x25D00000 + (r))
#define VDP2_VRAM 0x25E00000
#define VDP2_CRAM 0x25F00000
#define VDP2(r)   R16(0x25F80000 + (r))

typedef struct { s32 x, y, z; u16 yaw, half; u16 vyaw; s16 vpitch; } Road;
typedef struct { u16 seg; u8 model, flags; s8 side; u8 dbl; s16 off, height; u8 mip, box; } Obj;
typedef struct { u32 addr, lut; u16 w, h; } Tex;
typedef struct { u16 seg, tex; u32 dst, src, size; } Load;
typedef struct { u16 tex; u8 kind, flip; s16 dx, dy, heading, y, half, base; } Mark;   /* landmark on the horizon */
typedef struct { u16 kind, start, stop, period, phases, phase, at, pad, colour[16]; } Effect;     /* 0 end, 1 fade, 2 cycle */
typedef struct { u16 count, period, half, pad; u32 map[][512]; } Moving;        /* background pages shown in turn */
typedef struct { u16 seg, page[4]; } Swap;     /* background pages from this segment on: upper left and right, lower left and right */
typedef struct { s16 seg, start; u8 model, model2, flags, dbl; s8 side; u8 kind; s16 x, y, dx, dy, dz, lead, leady; } Mover;
typedef struct { s16 z0, z1, x0, x1; } Box;                     /* solid part; 128 units = 1 segment */
typedef struct { u16 tex; u8 flip; s8 x, y; u8 ticks; } VView;        /* ticks: how long it stays, for those that run */
typedef struct { s8 count; u8 snd; s16 weight; Box box; u8 colours, small; u16 first[4]; } VType;     /* first view for each slope */
typedef struct { s16 trigger, seg; u8 type; s8 side; s16 off, speed, brake; } Spawn;
/* the player's car, CARn.BIN: header, then sections */
typedef struct { u32 tex_bytes, info, normal, count, anims, rows, cram, gears, views, others, crew, tex; } CarHead;
typedef struct { u8 tex, flip; s8 x, y; } CarView;
/* HILLn.BIN and HALFn.BIN: the car from six heights, packed (hills.py). They take the place of the pictures in CARn.BIN once those are in picture memory */
typedef struct { u16 at; u8 w, h; s8 x, y; } Rider;
typedef struct { u32 body, crew[2]; u16 w, h; s8 x, y, wheel[2][4], seat[2][4]; u8 size[2]; Rider rider[2][4][2]; } Pose;
typedef struct { u32 bytes, slot; Pose pose[33]; } Hills;
typedef struct { u16 count, spin, grip, slip, ratio[8], pull[8][256]; } Gears;     /* 0 = automatic, 1 and up = manual */
typedef struct { u16 count, spin, grip, slip, ratio, pull[256]; } Other;
typedef struct { s16 anim, slow, side, up, traffic, pad; } CrashRow;

/* Not called often: small, and in 1.BIN, which main() loads to the free memory behind the sprite lists. */
#define SMALL __attribute__((optimize("Os"), noinline, section(".high")))
#define HIGH_DATA __attribute__((section(".high.data,\"a\",@progbits!")))      /* constants that go with it */
#define COLD __attribute__((optimize("Os"), noinline))
extern const s16 sin_data[];

/* A stage is two files: STAGEnn.BIN (this header, then its sections) and STAGEnn.TEX. */
typedef struct {
    u32 nseg, nobj, nspawn, nload, end, char_bytes;     /* end: checkpoint banner */
    u32 road, segset, objs, objidx, models, mips, texinfo, loads, maps, chars, cram,    /* offsets */
        boxes, vtypes, spawns, marks, fades, swaps, effects, moving, movers, cycles, sprays, sky, tour;
} StageHead;
#define STAGE_MEM 0x06018000
#define TEX_MEM   0x00200000
#define PARTY_MEM 0x002CE800                            /* after the largest TEX file of a last stage */
#define SHOW_MEM(n) (PARTY_MEM + (n) * 0x18000)          /* split screen: two, with small pictures */
#define THROW_MEM 0x002F5000                            /* after the largest TEX file */
#define KEPT (0x060C2000 - throw->bytes)                /* the pictures that those of the thrown crew cover, before LINK_MEM */
#define CAR_MEM   0x06094000
#define DUO_MEM(n) (CAR_MEM + (n) * 0x10000)           /* split screen: two small car files */
static u32 car_mem = CAR_MEM, CAR_VRAM;                 /* CAR_VRAM: its pictures, at the top of VDP1 memory */
#define car ((const CarHead *)car_mem)
#define CAR(f) ((const void *)(car_mem + car->f))
#define head ((const StageHead *)STAGE_MEM)
#define SECT(f) ((const void *)(STAGE_MEM + head->f))

static const Road *road_data;
static const u8 *segset;                /* which road kind (edges, lanes) each segment uses */
static const Obj *obj_data;
static const u16 *obj_index, (*model_tex)[5];
static const u8 (*mip_table)[128];
static const Tex *tex_info;
static const Load *load_data;
static const Mark *marks;
static const Swap *swaps;               /* the first one is what the stage starts with */
static const u32 (*swap_page)[512];
static int swap_count, swap_now;
static const u16 *fades;                /* key count, colour count, colour numbers, key positions, colours of each key */
static const Box *box_data;
static const VType *vtypes;
static const VView *vviews;
static const Spawn *spawns;
static const Other *others;
static const CarView (*other_view)[3];               /* straight, turning, turning hard */
static int road_end, road_len;          /* segment of the checkpoint or goal, and how far the road goes */
static u32 load_done;                   /* bytes of the next picture copied so far */
static FAR u32 tex_at[512];                 /* where each texture sits in VDP1 memory, 0 = not loaded */

#define SIN(a) sin_data[(a) & 4095]
#define COS(a) sin_data[((a) & 4095) + 1024]

/* ------------------------------------------------------------ screen setup */
#define VIEW_SEGS 96
#define MAPS      0x40000               /* VDP2 VRAM: chars, then maps, then HUD */
#define HUD_MAP   0x60000
#define HUD_CHR   0x64000
#define LINETAB   0x68000
#define INK_CHR   0x70000                           /* coloured letters: 234 tiles, then E_CHR and CLOCK_CHR */
#define E_CHR     (INK_CHR + 234 * 32)              /* the E of FINAL STAGE with the clock's left edge: 2 tiles for each tens digit, 2 without */
#define CLOCK_CHR (E_CHR + 22 * 32)                 /* the clock: 9 tiles for each digit, tens then ones */

/* The compiler calls these two by name. */
SMALL void *memcpy(void *to, const void *from, u32 n) { u8 *a = to; const u8 *b = from; while (n--) *a++ = *b++; return to; }
SMALL void *memset(void *to, int v, u32 n) { u8 *a = to; while (n--) *a++ = v; return to; }

static void copy32(u32 dst, const void *src, u32 bytes)
{
    volatile u32 *d = (volatile u32 *)dst;
    const u32 *s = src;
    for (bytes = (bytes + 3) / 4; bytes; bytes--) *d++ = *s++;
}

static void fill32(u32 dst, u32 v, u32 bytes)
{
    volatile u32 *d = (volatile u32 *)dst;
    for (bytes /= 4; bytes; bytes--) *d++ = v;
}

static void hud_colours(void);
static FAR struct { u8 shown, turn; } dial[2][2] __attribute__((aligned(4)));       /* two clocks, tens and ones: the digit + 1, 0: none */
/* The game counts in 1/300 s, so that it is as fast on a console with 50 fields a second as on one with 60: a field is 6 of them there, not 5,
   and a step of the game (1/30 s) is 10. The timer runs a little slower there, too. */
#define STEP 10
static int pal, field = 3500, room = 380;           /* 50 fields? The timer's ticks in one, and how many of its blanking (519, or 1187) can be used */
#define UNITS (5 + pal)
SMALL static void video_init(void)
{
    int i;
    R32(dial) = R32(&dial[1]) = 0;      /* no digits on the clocks */
    pal = VDP2(0x04) & 1;
    if (pal) { field = 4170; room = 1048; }
    VDP2(0x00) = 0;                                 /* display off while loading */
    for (i = 0x0E; i < 0x120; i += 2) VDP2(i) = 0;
    VDP2(0x0E) = 0x1300;                            /* 4 banks, 2048 colours */
    /* Who may read the video memory in each of the eight steps of a cycle: E the processor, F nobody. A real console, unlike the
       emulators, needs a step for the processor to be one in both halves of A or of B, and the step before its first one to be
       free in both (VDP2 manual, 3.3). Otherwise the other half reads rubbish: stripes in the text and a torn background. */
    VDP2(0x10) = 0xEEEE; VDP2(0x12) = 0x45FE;       /* A0, A1: road and background tiles */
    VDP2(0x14) = 0xEEEE; VDP2(0x16) = 0x45FE;
    VDP2(0x18) = 0x01FE; VDP2(0x1A) = 0xFFEE;       /* B0: their maps */
    VDP2(0x1C) = 0x2FFE; VDP2(0x1E) = 0x6FEE;       /* B1: HUD */
    fill32(VDP2_VRAM + HUD_MAP, 0x006F0000 | HUD_CHR / 32, 0x4000);
    fill32(VDP2_VRAM + LINETAB, 0, 0x800);
    hud_colours();
    R16(VDP2_VRAM + 0x7FFFE) = 0;                   /* black backdrop */
    VDP2(0xAC) = 3; VDP2(0xAE) = 0xFFFF;

    VDP2(0x28) = 0x0101;                            /* NBG0/1: 16x16 tiles, 16 colours */
    VDP2(0x3A) = 0x0005;                            /* 1024x512 planes: near road kind over far one */
    VDP2(0x3C) = 0x0011;                            /* maps start at 0x40000 */
    VDP2(0x44) = 0x1C1C; VDP2(0x46) = 0x1C1C;       /* background */
    VDP2(0x48) = 0x1818; VDP2(0x4A) = 0x1818;       /* HUD */
    VDP2(0x78) = 1; VDP2(0x7C) = 1; VDP2(0x88) = 1; VDP2(0x8C) = 1;     /* zoom 1.0 */
    VDP2(0x9A) = 0x0006;                            /* road: scroll and row picked per line */
    VDP2(0xA0) = LINETAB >> 17; VDP2(0xA2) = (LINETAB >> 1) & 0xFFFF;
    VDP2(0xE0) = 0x0020;                            /* sprites: direct colour + palette */
    VDP2(0xE2) = 0x0003;                            /* sprite shadows darken road, background */
    VDP2(0xF0) = 0x0206;                            /* sprites 6, or 2 to go behind the road */
    VDP2(0xF2) = VDP2(0xF4) = VDP2(0xF6) = 0x0606;
    VDP2(0xF8) = 0x0103; VDP2(0xFA) = 0x0007;
    VDP2(0x110) = 0x0043;                           /* fades: road, background, sprites */
    VDP2(0x20) = 0x0004;                            /* only text until a stage is ready */
    VDP2(0x114) = VDP2(0x116) = VDP2(0x118) = 0x101;       /* faded out: the sprite picture holds rubbish at power-on */
    VDP2(0x00) = 0x8000;                            /* on, or the blanking flag never clears */

    VDP1(0x0C) = 0;                                 /* stop drawing */
    VDP1(0x00) = 0; VDP1(0x02) = 3; VDP1(0x04) = 0;
    VDP1(0x06) = 0; VDP1(0x08) = 0; VDP1(0x0A) = 0x50DF;
    R16(VDP1_VRAM) = 0x8000;
}

#define hud_mem ((u32 *)0x06092000)                 /* HUD.BIN without its tiles, up to 4 KB, between the stage and the colours */
#define hud_head ((const u16 *)hud_mem)             /* tiles, pictures, cells */
#define HUD_BANKS 7
enum { H_READY, H_GO, H_STAGE, H_LAP, H_REVS, H_SPEED = 21, H_KMH = 31, H_AUTO, H_GEARS };   /* pictures in it */

SMALL static void hud_colours(void)                       /* a stage's colours have overwritten them */
{
    const u16 *p = hud_head + 4;
    int b, i;
    for (b = 0; b < HUD_BANKS; b++, p += 16) for (i = 1; i < 16; i++) R16(VDP2_CRAM + (p[0] * 16 + i) * 2) = p[i];
}

SMALL static void hud_load(void)
{
    const u16 *f = (const u16 *)TEX_MEM;
    u32 size;
    while (!cd_load("HUD.BIN", (void *)TEX_MEM, 0)) ;
    size = (8 + HUD_BANKS * 32 + f[1] * 8 + f[2] * 2 + 3) & ~3;
    copy32((u32)hud_mem, f, size);
    copy32(VDP2_VRAM + HUD_CHR, (const u8 *)f + size, f[0] * 32);
    copy32(VDP2_VRAM + INK_CHR, (const u8 *)f + size + f[0] * 32, f[3] * 32);
    hud_colours();
}

/* Picture N into a table of cells that is WIDE across. */
static void hud_pic(volatile u32 *d, int wide, int n)
{
    const u16 *banks = hud_head + 4, *t = banks + HUD_BANKS * 16 + n * 4, *c = banks + HUD_BANKS * 16 + hud_head[1] * 4 + t[2];
    int x, y;
    for (y = 0; y < t[1]; y++, d += wide) for (x = 0; x < t[0]; x++, c++) d[x] = (u32)banks[(*c >> 12) * 16] << 16 | (HUD_CHR / 32 + (*c & 0xFFF));
}
#define HUD_AT(x, y) ((volatile u32 *)(VDP2_VRAM + HUD_MAP) + (y) * 64 + (x))
#define HUD_BLANK (0x006F0000 | HUD_CHR / 32)

static void hud_print(int x, int y, const char *s)
{
    volatile u32 *d = (volatile u32 *)(VDP2_VRAM + HUD_MAP) + y * 64 + x;
    for (; *s; s++) *d++ = 0x006F0000 | (HUD_CHR / 32 + ((*s - 32) & 63));
}

/* The arcade's coloured letters; only those in the set, and spaces. The first four colours stand 6 lines below row y, level with
   the STAGE and LAP signs. */
enum { INK_WHITE, INK_YELLOW, INK_RED, INK_ORANGE, INK_FLAT };       /* the last: yellow, in line with the other text */
SMALL static void ink(int x, int y, int colour, const char *s)
{
    static const char set[] = "0123456789'\"OFPRE-STAGINLM";
    volatile u32 *d = HUD_AT(x, y);
    int k, part, flat = colour == INK_FLAT, bank = (hud_head + 4)[colour == INK_ORANGE ? 16 * 3 : 0];
    for (; *s; s++, d++) {
        for (k = 0; set[k] && set[k] != *s; k++) ;
        for (part = 0; part < 2 - flat; part++)
            d[part * 64] = set[k] ? (u32)bank << 16 | (INK_CHR / 32 + colour * 52 + (flat ? k : 2 * k + part)) : HUD_BLANK;
    }
}

static char *put_num(char *p, u32 v, int digits, char pad)
{
    int i;
    for (i = digits - 1; i >= 0; i--) { p[i] = (v || i == digits - 1) ? '0' + v % 10 : pad; v /= 10; }
    return p + digits;
}

/* ------------------------------------------------------------ pad and time */
enum { P_RIGHT = 0x8000, P_LEFT = 0x4000, P_DOWN = 0x2000, P_UP = 0x1000, P_START = 0x800,
       P_A = 0x400, P_C = 0x200, P_B = 0x100, P_R = 0x80, P_X = 0x40, P_Y = 0x20, P_Z = 0x10, P_L = 8 };

static u16 pads[2];

/* Analog controllers, as described in Sega's STN-38 and STN-43. The Arcade Racer wheel has one axis (0 left, 127 middle, 255 right), its paddles
   are Up (left) and Down (right), and it has no L or R. The 3D Control Pad, with its switch at the circle, has a stick (128 in the middle) and
   triggers (0 to 255), which also press L and R when they are far enough down. With the switch at the cross it is an ordinary pad. */
enum { K_PAD = 0, K_WHEEL = 0x13, K_3D = 0x16 };
static u8 swapped[2];                               /* a choice in the options, for an ordinary pad: gears on L and R, songs on Y and Z */
static FAR struct { u8 kind, x, gas, brake; u16 raw; } analog[2];       /* raw: the buttons alone, without the stick */

static u8 reset_asked;                              /* A, B, C and Start went down together on one pad, whatever else is held */
#define RESET (P_A | P_B | P_C | P_START)

static int pads_asked;
COLD static void pad_ask(void)                      /* the answer takes 2.3 ms */
{
    pads_asked = 1;
    R8(0x20100063) = 1;                             /* SF: busy */
    R8(0x20100001) = 0x00;                          /* no status, pads only */
    R8(0x20100003) = 0x0A;                          /* read the pads now, not as late in the frame as possible */
    R8(0x20100005) = 0xF0;
    R8(0x2010001F) = 0x10;                          /* INTBACK */
}

/* A stick as two buttons: down when half way, up again when nearer to the middle, so that it does not flutter. */
COLD static u16 stick(u16 old, int at, u16 less, u16 more)
{
    return at < (old & less ? 88 : 64) ? less : at > (old & more ? 168 : 192) ? more : 0;
}

COLD static u16 pad_take(void)                           /* first pad; both are left in pads[] */
{
    u32 guard = 200000, at = 0x20100021, i;
    u16 old[2] = { pads[0], pads[1] };
    pads[0] = pads[1] = 0; pads_asked = 0; analog[0].kind = analog[1].kind = K_PAD;
    while ((R8(0x20100063) & 1) && --guard) ;
    if (!guard) return 0;
    for (i = 0; i < 2; i++) {                       /* a socket's state, then for its one pad: kind and length, data */
        u32 n = R8(at) & 0x0F, id;
        at += 2;
        if (n != 1) { for (; n && at < 0x2010005F; n--) at += 2 + 2 * (R8(at) & 0x0F); continue; }
        id = R8(at);
        if ((id & 0x0F) >= 2 && (id & 0xF0) <= 0x10) pads[i] = (u16)~(R8(at + 2) << 8 | R8(at + 4) | 7);
        if (id == K_WHEEL || id == K_3D) { analog[i].kind = id; analog[i].x = R8(at + 6); analog[i].raw = pads[i]; }
        if (id == K_3D) {                           /* in the menus the stick is a cross, and the right trigger is A */
            pads[i] = (pads[i] & ~(P_L | P_R)) | stick(old[i], R8(at + 6), P_LEFT, P_RIGHT) | stick(old[i], R8(at + 8), P_UP, P_DOWN);
            if (analog[i].raw & P_R) pads[i] |= P_A;    /* "foot the accelerator" */
            analog[i].gas = R8(at + 10); analog[i].brake = R8(at + 12);
        }
        if ((pads[i] & RESET) == RESET && (old[i] & RESET) != RESET) reset_asked = 1;
        at += 2 + 2 * (id & 0x0F);
    }
    return pads[0];
}

static u16 pad_read(void) { pad_ask(); return pad_take(); }

#define SIXTIETH 3500                               /* timer ticks in 1/60 s */

/* ------------------------------------------------------------ sprite list */
typedef struct { u16 ctrl, link, pmod, colr, srca, size; s16 xa, ya, xb, yb, xc, yc, xd, yd; u16 grda, pad; } Cmd;
#define MAXCMD 376                                   /* behind them in VDP1 memory: the arrow after a fork, lap times, song names, lap cars */
#define ARROW 0x2F00
#define cmds ((Cmd *)0x060D4000)
static int ncmd, cmd_spare;                         /* cmd_spare: room behind the list for the word BEHIND */
/* At 60 pictures a second the next list is copied to one half of its place in VDP1 memory while the other half is being drawn. The command at
   0 jumps to the half that counts. So nothing needs to be copied when the buffers swap, and that can wait until late in the blanking. */
#define HALF 187                                    /* commands in one half */
#define LIST(n) (32 + (n) * HALF * 32)
static int fast, list_at, table_at;                 /* fast: 60 pictures a second. list_at: the newest half, table_at: the newest table for the lines */
static u16 timer(void)
{
    u16 h = R8(0xFFFFFE12);
    return h << 8 | R8(0xFFFFFE13);
}
/* everything VDP2 needs for one frame; two, as sprites reach the screen a frame later */
static u8 lock30;                                    /* a choice in the options: 30 pictures a second, never more */
static int two;                                      /* split screen: each view has half the lines, drawn at half scale */
#define VH (two ? 112 : 224)
typedef struct { u32 line[224][2], back[224][2]; int bg_x, bg_y, near, far; } View;
#ifndef IDLE
#define IDLE 900                                    /* 1/60 s the title waits */
#endif
static int demo_on;                                 /* nobody plays */
static FAR struct { int page, hand, said, by; s32 t; u8 keep[7]; } demo
#ifdef DEMO_FIRST
    = { .by = DEMO_FIRST }
#endif
    ;
static FAR int titled;                              /* "Congratulations!": 1 = there, 2 = gone again */
static int braking;                                 /* player 1 with one player, otherwise whoever is being drawn */
static int rolling(void);
static u32 party_mem = PARTY_MEM;                   /* where it is: each player has one in split screen */
static u32 party_done;                              /* the scene at the party: bytes copied so far */
static const u16 *party_heard;                      /* and the last step whose sound was played */
static FAR struct { int on, t; u32 done; } act;         /* THROWn.BIN: A_GESTURE, A_CRASH, A_BACK (its room is given back), bytes copied */
enum { A_NO, A_GESTURE, A_CRASH, A_BACK };
static int oy, clip_now, who;                       /* first line of the view being drawn, clip line in force, player at hand */
#define frame_tab ((View *)0x060D0000)                  /* behind the linking road */

static Cmd *cmd_new(int ctrl)
{
    Cmd *c = &cmds[ncmd];
    if (ncmd < (fast ? HALF - 1 : MAXCMD) - cmd_spare) ncmd++;
    c->ctrl = ctrl; c->link = 0; c->pmod = 0; c->colr = 0; c->grda = 0; c->pad = 0;
    return c;
}

#define CLEARED 160                                 /* lines that the blanking has time for */
static void clear_off(void) { if (fast && !(VDP2(0x04) & 8)) VDP1(0x00) = 0; }      /* or the next blanking clears the picture again, even if it has to stay */
static void clear_end(void) { if (fast) { while (VDP2(0x04) & 8) ; VDP1(0x00) = 0; } }      /* the same before something that takes long */
static void list_begin(void)
{
    Cmd *c;
    ncmd = 0;
    c = cmd_new(9); c->xc = 319; c->yc = 223;       /* system clip */
    c = cmd_new(10); c->xa = 0; c->ya = 0;          /* origin */
    c = cmd_new(4);                                 /* clear the whole frame */
    if (fast) {                                     /* or only the lines that the blanking has no time for: swap_fast() leads to the one or the other */
        c[-1].ctrl = 0x100A; c->ctrl = 0x1004;
        c->link = (LIST(list_at ^ 1) + 4 * 32) >> 3;
        c[1] = *c; c++; ncmd++;
        c->ctrl = 4; c->xa = c->xd = 0; c->xb = c->xc = 319; c->ya = c->yb = CLEARED; c->yc = c->yd = 223; c->pmod = 0x00C0; c--;
    }
    c->pmod = 0x00C0; c->colr = 0;
    c->xa = 0; c->ya = 0; c->xb = 319; c->yb = 0; c->xc = 319; c->yc = 223; c->xd = 0; c->yd = 223;
    c = cmd_new(8); c->xa = 0; c->ya = 0; c->xc = 319; c->yc = 223;
}

/* ------------------------------------------------------------ game state */
static s32 car_pos, car_x, speed, steer, tick, state_time;   /* car_pos: segment << 15; tick: the race clock, stops at the goal */
#ifdef PATCHED                                      /* test: stage, place at the goal and how far off the middle, written into the program after building */
volatile const s16 test_at[8] = { 0x5E57, 0x0A7A, PATCHED, 1, 0, 0, 0, 0 };
#endif
static u32 beat;                                    /* goes on after the goal: for everything that moves in pictures */
/* after, at: the drive through all courses, east first, and the place in it.
   The course: which stage is to the left and right of each fork, and the arcade's extra time on entering a stage. */
static const struct { s8 left, right, depth, after; const char *name; s16 extra; u8 at; } course[31] = {
    { 2, 1, 0, 1, "OPENING STAGE", 0, 1 },
    { 4, 3, 1, 3, "GRAND CANYON", 960, 2 },
    { 6, 5, 1, 5, "SAN FRANCISCO", 960, 17 },
    { 8, 7, 2, 4, "SOUTH AMERICA", 1020, 3 },
    { 9, 8, 2, 7, "NIAGARA FALLS", 1020, 4 },
    { 11, 10, 2, 6, "HAWAII", 1020, 18 },
    { 12, 11, 2, 10, "OCEAN BRIDGE", 1020, 19 },
    { 14, 13, 3, 8, "SPAIN", 930, 5 },
    { 15, 14, 3, 9, "OCEAN TUNNEL", 930, 6 },
    { 16, 15, 3, 13, "SWITZERLAND", 930, 7 },
    { 18, 17, 3, 11, "CHINA", 930, 20 },
    { 19, 18, 3, 12, "JAPAN", 930, 21 },
    { 20, 19, 3, 17, "HONG KONG", 930, 22 },
    { 22, 21, 4, 14, "EGYPT", 1200, 8 },
    { 23, 22, 4, 15, "MEDITERRANEAN", 1200, 9 },
    { 24, 23, 4, 16, "FRANCE", 1200, 10 },
    { 25, 24, 4, 21, "GERMANY", 1200, 11 },
    { 27, 26, 4, 18, "GERMANY", 1200, 23 },
    { 28, 27, 4, 19, "FRANCE", 1200, 24 },
    { 29, 28, 4, 20, "MEDITERRANEAN", 1200, 25 },
    { 30, 29, 4, 26, "EGYPT", 1200, 26 },
    { 0, 0, 5, 22, "AUSTRALIA", 1200, 12 },
    { 0, 0, 5, 23, "HONG KONG", 1200, 13 },
    { 0, 0, 5, 24, "JAPAN", 1200, 14 },
    { 0, 0, 5, 25, "CHINA", 1200, 15 },
    { 0, 0, 5, 2, "RUSSIA", 1200, 16 },
    { 0, 0, 5, 27, "NORTH EUROPE", 1200, 27 },
    { 0, 0, 5, 28, "SWITZERLAND", 1200, 28 },
    { 0, 0, 5, 29, "OCEAN TUNNEL", 1200, 29 },
    { 0, 0, 5, 30, "SPAIN", 1200, 30 },
    { 0, 0, 5, 0, "KENYA", 1200, 31 },
};
static u8 tour;                                     /* all 31 courses in one drive */
#define TOUR (tour > demo_on)
#define ENDS(n) (TOUR ? (n) == 30 : !course[n].left)
#define LAST ENDS(stage)
#ifndef HELPED_OK                                   /* test: times count although the car drove itself */
#define HELPED_OK 0
#endif
#define FORKS (course[stage].left)                  /* the last stages have no fork, and in the long drive their road goes on */
#ifndef ROUTE
#define ROUTE 0
#endif
static int autodrive, load_next, finished, stage, route = ROUTE,          /* route: auto-drive goes right at fork n if bit n is set */
    fade;
static int extended, easy, rest, manual, manual2, gear, rpm, spin, time_left, time_up;  /* manual: what each player chose; in a race gear is 0 for automatic. time in 1/30 s; easy: 0 arcade, 1 easy, 2 medium, as in the save file */
#ifndef START_TIME
#define START_TIME 1200
#endif
#define START_WAIT 148                              /* ticks before GO, as in the arcade: 80 to fly up to the car, READY for the last 30 */
#define FLIGHT (go_wait - (START_WAIT - 80))
#define FLIGHT10 (STEP * FLIGHT - (go_wait - go_was) * behind)    /* in tenths of a tick, for the picture being drawn */
static FAR struct { s32 f, x, y, half, clip; } pt[VIEW_SEGS];

#define MAXVEH 32                                   /* as in the arcade (0x13840): China's cyclists need them */
#define VEHS (two ? 16 : MAXVEH)                    /* split screen draws them twice, and has no time for more */
typedef struct { s16 on, seg, frac, type, side, off, speed, brake, wobble; u8 passed, seen; } Vehicle;    /* frac: 128 = 1 segment */
static FAR Vehicle veh[MAXVEH];
static int next_spawn;
/* With the easy and the medium clock nobody is hit by a car that is not on their screen. With the arcade's clock traffic from behind can do it,
   as in the arcade (0x1262A): then all count as seen. Over the cable both are spared if either has one of the kinder clocks. For each player
   Vehicle.seen has two bits. DRAWN: it was in the last picture. MET: it has been so since it was clear of the player's car. One that comes from
   behind through the place where the car stands is harmless until it is past. shown: DRAWN for the rivals (bits 0 to 6) and the other player
   (bit 7), who keep off by themselves. */
#define DRAWN (1 << who)
#define MET (4 << who)
static FAR u8 shown[2], all_seen;                   /* all_seen: 255 with the arcade's clock, else 0; keep_places() */
#define FOE_SHOWN 128

/* Crash in progress. As in the arcade, a row of a table picked by the force of the hit gives the
 * animation and three speeds that then fade out: lost forward speed, sideways and upwards. */
static FAR struct { int on, frame, mirror, safe, big, hit2; const CrashRow *row; s32 slow, side, up, height; int sign, loud, bump; } crash;

static int place, smoke;                            /* smoke: the tyres do, 2: from sliding */
static FAR int swung;                               /* how far the car is drawn off the middle */
static FAR int sway;                                /* pulling away with spinning wheels: how long, in ticks */
static int squat, puff;                             /* how far the car leans back, and the step of the cloud below it */
/* Split screen: everything about the player who is not at hand. trade() changes places. */
static u16 shift_old;
static int spinning;
static const Gears *gears;
static const CarView (*car_anim)[40];
static FAR u8 height[2];                            /* how far up each player's car is seen from, height_of() */
static const u16 *car_count;
static const CrashRow *crash_rows;
static FAR struct Other_player {
    s32 car_pos, car_x, speed, steer, state_time, gear, rpm, spin, finished, autodrive, last_speed, spinning, place, titled, smoke, braking, pull, squat, puff, sway;
    u32 party_mem, party_done; const u16 *party_heard;
    u32 car_mem, vram; u16 shift_old;
    const Gears *gears; const CarView (*anim)[40]; const u16 *count; const CrashRow *rows;
    __typeof__(crash) crash; __typeof__(act) act;
} foe;
static s32 lead_pos, trail_pos;                     /* car_pos of whoever is in front, and of the other */
static int last_speed, winner;
static int pull;                                    /* 0 to PULL: how far the view is pulled back around a fork */
static int pull_was, foe_pull_was, go_was;          /* before the last step */
static int behind;                                  /* how long before the newest step of the game the picture being drawn is: 0 to 9 tenths of a step */
#define PULL10 (STEP * pull - (pull - pull_was) * behind)
static int halving;                                 /* the picture being drawn shows the time between two steps of the game */

#define SWAP(a, b) do { __typeof__(a) t_ = a; a = b; b = t_; } while (0)
SMALL static void trade(void)
{
    SWAP(car_pos, foe.car_pos); SWAP(car_x, foe.car_x); SWAP(speed, foe.speed); SWAP(steer, foe.steer); SWAP(state_time, foe.state_time);
    SWAP(gear, foe.gear); SWAP(rpm, foe.rpm); SWAP(spin, foe.spin); SWAP(finished, foe.finished); SWAP(autodrive, foe.autodrive);
    SWAP(last_speed, foe.last_speed); SWAP(spinning, foe.spinning); SWAP(place, foe.place); SWAP(titled, foe.titled); SWAP(smoke, foe.smoke); SWAP(braking, foe.braking); SWAP(pull, foe.pull); SWAP(pull_was, foe_pull_was); SWAP(squat, foe.squat); SWAP(puff, foe.puff); SWAP(sway, foe.sway); SWAP(party_mem, foe.party_mem); SWAP(party_done, foe.party_done);
    SWAP(party_heard, foe.party_heard); SWAP(car_mem, foe.car_mem); SWAP(CAR_VRAM, foe.vram);
    SWAP(shift_old, foe.shift_old); SWAP(gears, foe.gears); SWAP(car_anim, foe.anim);
    SWAP(car_count, foe.count); SWAP(crash_rows, foe.rows); SWAP(crash, foe.crash); SWAP(act, foe.act);
    who ^= 1;
}

static void find_lead(void)
{
    lead_pos = two && foe.car_pos > car_pos ? foe.car_pos : car_pos;
    trail_pos = two && foe.car_pos < car_pos ? foe.car_pos : car_pos;
}

static s32 lerp(s32 a, s32 b, s32 q) { return a + (s32)(((s64)(b - a) * q) >> 15); }

/* ------------------------------------------------------------ rivals: the arcade's seven other cars */
#define RIVALS 7
typedef struct { s32 pos, x, speed; int lane, spin, turn, bumped, brake; } Rival;      /* pos: segment << 15, may be behind the start */
static FAR Rival rival[RIVALS];
#ifdef DEBUG
#define TEST 1
#else
#define TEST 0
#endif
static FAR int want_rivals;                         /* the arcade has none when one plays */
#define RADIO 11                                    /* a choice of music: the Mega Radio Station */
#define CHOICES 20                                  /* behind it eight songs of the Mega Drive version, SONG30 to SONG37 */
static int song_file(int n, int st);
static void radio_tune(void), radio_talk(int greet);
static int music;
static void ticker_start(int n);
static int go_wait, go_shown, go_said;                /* ticks until the lights change to go, and how long GO stays; the tyres smoke */
#define CARS_ALL 9                                  /* the ninth is Virtua Formula */
#define RING_STEPS (CARS_ALL * 16)
static int chosen, chosen2;                         /* the players' cars */
/* The link cable: the other console's player takes the place of the rival with that car. The rest of net is below. */
static int mate = -1;                               /* which rival; -1 = not linked */
#define linked (mate >= 0)
#define AWAY (-1000 << 15)
extern const struct { u16 colours[CARS_ALL][16]; u32 dot[2][200]; } flag_data;       /* convert_number.py */
static FAR struct {
    Packet in, out;
    int guest, running, quiet, heard, said;         /* running: the other one is in the race too; quiet: ticks since a packet came */
    int pauses, picks, sides, goal, mine;           /* as in the packets; goal: the other's time, mine: ours */
    s32 back;                                       /* segments << 15 the road was made longer by */
    int talk, joined, tell;                         /* our announcer still speaks in the menus; joined: both go through the menus together; tell: F_PICKED, F_READY of ours */
    int look;                                       /* net_mate() */
    int still, result;                              /* still: our time is up and the car stands, or it is at the goal; result: both are, 1 = won, 2 = lost */
    const char *say; int alone;                     /* a race begun over the cable stays without rivals */
} net;
static FAR struct { u16 at[2][8]; int n[2], first; } cross;  /* when each player passed the checkpoints, how many, and who was first at the last one. Over the cable 0 is ours */
#define CROSSED(p) cross.at[p][(cross.n[p] - 1) & 7]
#define END_WAIT 45                                 /* ticks from the end of the race to WINNER or LOSER */
#define NET_GUEST (net.joined && net.guest)          /* player 1's clock counts for both */
#define NET_X (net.guest ? 70 : -70)
#define other_cars (want_rivals && !two && !net.alone)
/* The automatic driver, for testing: X, Y and Z held together. Test builds: X alone */
#if defined PICK || defined DEBUG
#define DRIVE P_X
#else
#define DRIVE (P_X | P_Y | P_Z)
#endif
#ifdef SLOWER                                       /* test: the second player never gets faster than this */
#define SLOW2 do { autodrive = 1; if (speed > SLOWER) speed = SLOWER; } while (0)
#else
#define SLOW2
#endif
#define DRIVES(now, old) (((now) & DRIVE) == DRIVE && ((old) & DRIVE) != DRIVE)
#define cars_shown (other_cars || linked)

COLD static void rivals_reset(void)
{
    static const s8 row[RIVALS] = { 0, 0, 3, 3, 3, 3, 6 }, lane[RIVALS] = { -60, 60, -90, -30, 30, 90, 0 };
    int i;
    for (i = 0; i < RIVALS; i++) {
        Rival *r = &rival[i];
        if (linked) { r->pos = AWAY; r->speed = r->spin = r->bumped = r->brake = 0; continue; }
        if (stage) { r->pos += (16 << 15) - car_pos; continue; }        /* keep the gaps from the last stage */
        r->pos = (14 + row[i]) << 15; r->speed = 0; r->spin = r->turn = r->bumped = r->brake = 0;
        r->lane = lane[i]; r->x = lane[i] * road_data[14].half / 128;
    }
    if (!stage) place = linked ? 1 + net.guest : other_cars ? RIVALS + 1 : 1;
}

SMALL static void game_reset(void)
{
    int i;
    rivals_reset();
    foe.car_pos = car_pos = 16 << 15;
    car_x = two ? -70 : linked ? NET_X : 0; foe.car_x = 70; steer = foe.steer = 0;
    finished = 0; state_time = 0; party_done = 0; party_heard = 0; titled = 0; foe.party_done = 0; foe.party_heard = 0; foe.titled = 0; foe.finished = 0; foe.state_time = 0; foe.spin = 0; foe.crash.on = foe.crash.safe = 0; foe.crash.height = 0;
    if (stage == 0) { foe.speed = 0; foe.gear = manual2; winner = 0; }
    go_wait = stage ? 0 : START_WAIT; go_said = 0; go_shown = smoke = foe.smoke = 0;
    if (stage == 0) { speed = tick = 0; time_left = START_TIME; time_up = 0; gear = manual; }
    spin = 0; net.back = 0; pull = foe.pull = 0; squat = foe.squat = puff = foe.puff = 0; sway = foe.sway = 0;
    net.picks = net.sides = net.goal = net.mine = net.running = net.still = net.result = 0; rest = easy;
    next_spawn = 0;
    crash.on = crash.safe = crash.bump = 0; crash.height = 0;
    for (i = 0; i < MAXVEH; i++) veh[i].on = 0;
    load_next = load_done = 0; for (i = 0; i < 512 && !two; i++) tex_at[i] = 0;
    find_lead();
}

/* ------------------------------------------------------------ the road between two stages */
/* After the checkpoint the arcade closes one half of the road, and then a bend each way leads to the next stage. It is
 * always the same road, so it is made here, in memory of its own. The next stage loads from the disc on the way. */
#define LINK_MEM  (two ? 0x060B4000 : 0x060C2000)   /* for two players the whole stage is copied: one may be far behind */
#define LINK_MAX  (two ? 3500 : 1000)
#define PARTY_WAIT 90                               /* the arcade's pause after the car has stopped */
#define PARTY (road_end + 399)          /* where the car stops after the goal */
#define link_road ((Road *)LINK_MEM)
#define link_kind ((u8 *)(LINK_MEM + LINK_MAX * sizeof(Road)))
#define link_none ((u16 *)(LINK_MEM + LINK_MAX * sizeof(Road) + LINK_MAX))
#define FORK (road_end + 88)            /* the arcade counts from here: 64 straight, 68 bend, 82 straight, 68 bend */
#define GATE (FORK + 64)
#define LINK_STRAIGHT (FORK + 282)
#define BEHIND 48                                   /* split screen: so far apart at most when a new stage begins, under two seconds */
#define NEARLY 40
enum { L_NO, L_CHOSEN, L_STAGE, L_READY };              /* choice made, reading .TEX; reading .BIN; all here, the next road lies ahead */
static FAR struct { int state, right, next, base, tex_read, wait, join, old; } link;     /* join: the segment where the next stage begins */
static FAR u16 old_sky[64];
static FAR struct { int t, off, done, key; u32 at; } turn;       /* the background and the colours changing over, see below */

SMALL static void link_start(int right, int next)
{
    static const s16 run[5][2] = { { 64, 0 }, { 68, -10 }, { 82, 0 }, { 68, 10 }, { 300, 0 } };
    int base = two ? 0 : road_end - 8, n = 0, i, j, k, yaw;
    s32 x, z;
    const Road *from = road_data + base;
    link.state = L_CHOSEN; link.right = right; link.next = next; link.base = base; link.tex_read = link.wait = link.join = 0;
    copy32((u32)old_sky, (const u16 *)SECT(sky) + 64, sizeof old_sky);
    n = FORK - base;
    copy32((u32)link_road, from, n * sizeof(Road));
    for (i = 0; i < n; i++) link_kind[i] = segset[base + i];
    yaw = link_road[n - 1].yaw; x = link_road[n - 1].x << 8; z = link_road[n - 1].z << 8;
    for (i = 0; i < 5; i++)
        for (j = 0; j < run[i][0]; j++, n++) {
            yaw = (yaw + (right ? -run[i][1] : run[i][1])) & 0xFFF;
            x += SIN(yaw) << 1; z += COS(yaw) << 1;
            link_road[n] = link_road[n - 1]; link_kind[n] = link_kind[n - 1];
            link_road[n].x = x >> 8; link_road[n].z = z >> 8; link_road[n].yaw = yaw;
        }
    for (i = FORK - base - 13; i < n; i++) {        /* view direction: along the next 12 segments */
        s32 sum = 0;
        k = i + 12 < n ? i + 12 : n - 1;
        if (link_road[i].yaw != link_road[k].yaw) for (j = 1; j <= 12; j++) { k = i + j < n ? i + j : n - 1; sum += (s16)((link_road[k].yaw - link_road[i].yaw) << 4); }
        link_road[i].vyaw = (link_road[i].yaw << 4) + sum / 12; link_road[i].vpitch = 0;
    }
    if (two) {                                      /* whoever is behind still needs the scenery of the old stage; none after its end */
        for (i = 0; i <= n; i++) link_none[i] = obj_index[i < (int)head->nseg ? i : (int)head->nseg];
        obj_index = link_none;
    } else for (i = 0; i <= n; i++) link_none[i] = 0;
    road_data = link_road - base; segset = link_kind - base; road_len = base + n;
}

/* Still loading at the end of the bends: the straight goes on until the stage is here. */
static void places_moved(int by);
static void link_longer(void)
{
    int i;
    if (!link.state) return;
    if (link.join) {
        if (two && lead_pos >> 15 > link.join + 120 && trail_pos >> 15 < link.join + 3) {       /* too far behind: brought up */
            if (car_pos == trail_pos) { car_pos = (link.join + 3) << 15; crash.safe = 30; } else { foe.car_pos = (link.join + 3) << 15; foe.crash.safe = 30; }
        }
        return;
    }
    if (two) {                                      /* or until the other player is here; whoever is on the bends stays there */
        s32 *p = foe.car_pos > car_pos ? &foe.car_pos : &car_pos, *q = p == &car_pos ? &foe.car_pos : &car_pos;
        if (*p >> 15 < LINK_STRAIGHT + 160) return;
        if (*q >> 15 >= LINK_STRAIGHT + 64) *q -= 64 << 15;
        *p -= 64 << 15;
        return;
    }
    if (car_pos >> 15 < LINK_STRAIGHT + 96) return;
    car_pos -= 64 << 15; net.back += 64 << 15;
    for (i = 0; i < RIVALS; i++) rival[i].pos -= 64 << 15;
    places_moved(64);
}

/* All is here: lay the beginning of the next stage at the end of the straight, further away than one can see. */
SMALL static void link_join(void)
{
    const Road *from = SECT(road);
    const u8 *kind = SECT(segset);
    const u16 *objs = SECT(objidx);
    int at = lead_pos >> 15, i, j, n;
    Road *to;
    at += VIEW_SEGS + 60; if (at < LINK_STRAIGHT + 2) at = LINK_STRAIGHT + 2;
    link.join = at; at -= link.base; to = link_road + at;
    n = LINK_MAX - 1 - at; if (n > (int)head->nseg) n = head->nseg;
    {
        s32 x = to->x - from->x, y = to->y - from->y, z = to->z - from->z;
        for (i = 0; i < n; i++) { to[i] = from[i]; to[i].x += x; to[i].y += y; to[i].z += z; link_kind[at + i] = kind[i]; link_none[at + i] = objs[i]; }
        link_none[at + n] = objs[n];
    }
    for (i = 1; i <= 12; i++) {                     /* the view turns towards it */
        s32 sum = 0;
        for (j = 1; j <= 12; j++) sum += (s16)((to[j - i].yaw - to[-i].yaw) << 4);
        to[-i].vyaw = (to[-i].yaw << 4) + sum / 12; to[-i].vpitch = to->vpitch * (13 - i) / 13;
    }
    road_len = link.join + n;
}

static FAR struct { u32 ticks; u8 by, goal; } entry[2];  /* times of the last race, waiting for their names; 0 = none */

/* At the end of the long drive: no table and no map for it, only the best time. */
COLD static void tour_done(void)
{
    if (!save.tour.ticks || entry[who].ticks < save.tour.ticks) { save.tour.ticks = entry[who].ticks; save.tour.by = entry[who].by; }
    entry[who].ticks = 0;
}

/* ------------------------------------------------------------ the link cable (cable.c) */
/* Each console runs a race of its own and tells the other where its car is. */
static void net_end(const char *why)
{
    if (!linked) return;
    mate = -1; net.running = 0; cable_close();
    net.say = why; net.said = 120;
    if (!finished) place = net.goal ? 2 : 1;
}

/* The other player takes the place of the first rival, see mate_pictures(). */
COLD static void net_mate(int by)
{
    net.look = by < CARS_ALL ? by : 0; mate = 0;
}

#ifdef LINK_TEST                                    /* the test disc shows what goes over the cable, in the lobby and in the race */
COLD static void link_show(int y, int all)
{
    static const char hex[] = "0123456789ABCDEF";
    char b[28], *p;
    u8 last[8];
    int i;
    p = put_num(b, cable.sent, 5, ' '); *p = 0; hud_print(3, y, "OUT "); hud_print(7, y, b);           /* a television may hide the edges */
    p = put_num(b, cable.came, 5, ' '); *p = 0; hud_print(12, y, " IN "); hud_print(16, y, b);
    p = put_num(b, cable.good, 4, ' '); *p = 0; hud_print(21, y, " OK "); hud_print(25, y, b);
    p = put_num(b, cable.late, 2, ' '); *p++ = '/'; p = put_num(p, cable.bad, 2, ' '); *p = 0; hud_print(29, y, " E "); hud_print(32, y, b);
    if (!all) return;
    cable_last(last, 8);
    for (i = 0, p = b; i < 8; i++) { *p++ = hex[last[i] >> 4]; *p++ = hex[last[i] & 15]; *p++ = ' '; }
    *p = 0; hud_print(3, y + 1, "LAST"); hud_print(8, y + 1, b);
}
#endif

/* Forks: whoever comes first decides, and tells. Both at once: the host's word counts. */
COLD static void net_picks(void)
{
    const Packet *in = &net.in;
    int d = course[stage].depth, was = net.sides;
    if (in->picks < net.picks || (in->picks == net.picks && (!net.guest || in->sides == net.sides))) return;
    {   /* it was at a checkpoint first: more time for both. We may be further back than one stage */
        int s = stage, i;
        for (i = d; i < in->picks; i++) {
            s = in->sides >> i & 1 ? course[s].right : course[s].left;
            if (i >= net.picks) { time_left += course[s].extra; extended = 90; }
        }
    }
    net.picks = in->picks; net.sides = in->sides;
    route = (route & ~((1 << in->picks) - 1)) | in->sides;           /* for the automatic driver */
    if (link.state == L_CHOSEN && !link.tex_read && (was ^ net.sides) >> d & 1) {
        int right = net.sides >> d & 1;
        link_start(right, right ? course[stage].right : course[stage].left);
    }
}
#define NET_AGREED (!linked || (net.in.picks >= net.picks && !((net.in.sides ^ net.sides) & ((1 << net.picks) - 1))))

/* Where the other one is on our road, counted from where the next stage begins. */
#define STAGE_END ((link.join ? link.join : LINK_STRAIGHT + 2) + (net.back >> 15))
COLD static s32 net_place(void)
{
    const Packet *in = &net.in;
    int ahead = in->depth - course[stage].depth;
    if (!ahead) return in->at - net.back + ((STAGE_END - in->end) << 15);
    if (ahead == 1) return (STAGE_END << 15) + in->at - net.back;
    if (ahead == -1) return in->at - (in->end << 15);
    return ahead > 0 ? -2 * AWAY : AWAY;
}

/* Once per frame: listen. steps: the ticks since the last one */
SMALL static void net_listen(int steps)
{
    Rival *r = &rival[mate];
    if (!linked) return;
    r->pos += r->speed * steps;
#ifdef LINK_TEST
    link_show(8, 0);
#endif
    if (!cable_poll(&net.in)) {
        net.quiet += steps;
        if (net.quiet > (net.running ? 90 : 1800)) net_end(net.result ? "" : "THE LINK IS LOST");
        return;
    }
    net.quiet = 0;
    if ((s8)(net.in.pauses - net.pauses) > 0) net.pauses = net.in.pauses;
    if (net.in.goal) net.goal = net.in.goal;
    if (net.in.mode == C_BYE) { net_end(net.goal || net.result ? "" : "THE OTHER PLAYER HAS LEFT"); return; }
    if (net.in.mode != C_RACE) return;
    if (!net.running) {
        if (net.in.go && net.in.go < START_WAIT) go_wait = net.in.go - 1;      /* it has begun to count */
        net.running = 1;
        if (net.guest) rest = net.in.kind;           /* the host's clock counts for both */
        r->pos = AWAY;
    }
    net_picks();
    if (net.guest && !finished && !net.goal && !net.result && net.in.picks == net.picks && (net.in.clock - time_left > 3 || time_left - net.in.clock > 3)) time_left = net.in.clock;
    {
        s32 to = net_place() + net.in.speed * 1, off = to - r->pos;      /* it was sent a frame ago */
        r->pos = off > 6 << 15 || off < -(6 << 15) ? to : r->pos + off / 4;
        r->x += r->x - net.in.x > 200 || r->x - net.in.x < -200 ? net.in.x - r->x : (net.in.x - r->x) / 2;
        r->speed = net.in.speed; r->turn = net.in.turn; r->brake = net.in.flags & F_BRAKE;
    }
}

SMALL static void net_tell(int mode)
{
    Packet *out = &net.out;
    if (!linked && mode == C_RACE) return;
    out->mode = mode; out->at = car_pos + net.back; out->x = car_x; out->speed = speed; out->end = STAGE_END; out->turn = steer * 9 / 30; out->depth = course[stage].depth;
    out->goal = net.mine; out->by = chosen; out->flags = (net.heard ? F_HEARD : 0) | (braking ? F_BRAKE : 0) | (net.talk ? F_TALK : 0) | (link.state ? F_ROAD : 0) | (net.still ? F_STILL : 0) | net.tell;
    out->go = go_wait; out->pauses = net.pauses; out->picks = net.picks; out->sides = net.sides;
    out->clock = time_left; out->cross = CROSSED(0); out->kind = easy;
    cable_send(out);
}

/* The menus. The cable comes first, then both pick their cars while they are joined, each on their own screen. */
COLD static void net_join(u32 seed)
{
    net.heard = net.pauses = net.running = net.mine = net.quiet = net.joined = net.tell = 0; net.in.flags = 0;
    net.out.dice = (net.out.dice + 1) * 1103515245 + seed;
    cable_open();
}

#define NET_TAKES (net.joined && net.in.flags & F_PICKED)       /* the other one has taken a car */
/* Once per field: listen and tell. The top line says what the other player does. */
static const char *const car_name[9];
COLD static void net_menu(void)
{
    char b[40], *p = b;
    const char *parts[3];
    int i;
    if (cable_poll(&net.in)) { net.quiet = 0; if (net.in.mode == C_CALL) net.heard = 1; }
    else if (++net.quiet > 60) net.heard = net.in.flags = net.quiet = 0;     /* it went back */
    net.guest = net.in.dice > net.out.dice;
    net_tell(C_CALL);
    if (!net.joined) return;
    parts[0] = net.guest ? "PLAYER 1  " : "PLAYER 2  ";
    parts[1] = car_name[net.in.by < 9 ? net.in.by : 0];
    parts[2] = net.in.flags & F_READY ? "  READY" : net.in.flags & F_PICKED ? "  PICKED" : "  ?";
    for (i = 0; i < 3; i++) { const char *s = parts[i]; while (*s) *p++ = *s++; }
    while (p < b + 34) *p++ = ' ';
    *p = 0; hud_print(3, 1, b);
}

SMALL static void net_leave(void)
{
    int i;
    if (!linked) return;
    for (i = 0; i < 8; i++) {
        net_tell(C_BYE);
        while (VDP2(0x04) & 8) ;
        while (!(VDP2(0x04) & 8)) ;
    }
    net_end(""); net.said = 0;
}

/* ------------------------------------------------------------ traffic */
static s32 veh_x(const Vehicle *v) { return v->side * road_data[v->seg].half + v->off; }

static int pass_sound(int code)                     /* the arcade's sound number to ours */
{
    return code == 0x52 ? S_CABLE : code == 0x35 ? S_TANKER : code == 0x36 ? S_TAXI : code == 0x37 ? S_PICKUP : code == 0x39 ? S_BLUE : -1;
}

static void traffic_step(int seg)
{
    int i, last = trail_pos >> 15;
    while (link.state != L_STAGE && next_spawn < (int)head->nspawn && spawns[next_spawn].trigger + link.join <= seg + VIEW_SEGS - 3) {
        const Spawn *s = &spawns[next_spawn++];
        for (i = 0; i < VEHS && veh[i].on; i++) ;
        if (i == VEHS) break;
        veh[i] = (Vehicle){ 1, s->seg + link.join, 0, s->type, s->side, s->off, s->speed, s->brake, 0, 0 };
    }
    for (i = 0; i < MAXVEH; i++) {
        Vehicle *v = &veh[i];
        if (!v->on) continue;
        v->frac += v->speed;
        while (v->frac >= 128) {
            v->frac -= 128; v->seg++;
            /* some stop before the fork */
            if (v->brake > 1) v->brake--; else if (v->brake == 1 && v->speed > 0) v->speed--;
        }
        if (v->wobble && ++v->wobble == 21) v->wobble = 0;
        if (v->wobble == 15 && vtypes[v->type].snd) sound_play(vtypes[v->type].snd == 0x35 ? S_HORN2 : S_HORN);
        if (v->passed != (v->seg < seg)) { v->passed = v->seg < seg; sound_play(pass_sound(vtypes[v->type].snd)); }
        if (v->seg < last - 8 || v->seg > seg + 120 || v->seg > road_len - 100) v->on = 0;
    }
}

/* ------------------------------------------------------------ crashes */
#define HERE(o) (!((o)->flags & 0x30) || (((o)->flags & 0x30) == 0x30 ? TOUR : link.state && !((o)->flags & 0x20) == !link.right))    /* some stand on one side of the fork only, some only in Saturn Mode */
COLD static void crash_start(int force, s32 slow, s32 side, int mirror)
{
    crash.row = &crash_rows[force > 31 ? 31 : force];
    crash.on = 1; crash.frame = 0; crash.mirror = mirror; crash.big = crash.row->up != 0;
    crash.slow = slow; crash.side = side; crash.up = crash.row->up; crash.height = 0;
    crash.sign = 30; crash.loud = force >= 13;             /* OUCH! or CRASH, as in the arcade (byte 5 of the row) */
    crash.hit2 = force >= 18 ? S_TUMBLE : force >= 12 ? S_SPIN : -1;
    sound_play(force >= 18 ? S_BIG : force >= 12 ? S_HIT2 : force >= 8 ? S_HIT1 : S_HIT0);
}

#define SOFT 1                                      /* the box that convert.py gives to what the arcade only bumps over */
COLD static void crash_check(int from)                   /* from: car position before this step, in 1/128 segment */
{
    int seg = car_pos >> 15, at = car_pos >> 8, s, i, busy = crash.on || crash.safe || finished;
    for (i = 0; i < MAXVEH; i++) {
        Vehicle *v = &veh[i];
        const Box *b = &vtypes[v->type].box;
        s32 z, x;
        if (!v->on) continue;
        if (!(v->seen & DRAWN)) { v->seen &= ~MET; continue; }
        z = (v->seg << 7) + v->frac; x = veh_x(v);
        if (z + b->z0 >= at + 160 || z + b->z1 <= from - 160 || x + b->x1 <= car_x - 40 || x + b->x0 >= car_x + 40) { v->seen |= MET; continue; }     /* from - 160: seen only while the view is pulled back */
        if (busy || !(v->seen & MET) || z + b->z1 <= from) continue;
        {
            s32 d = v->speed * 256 - speed, f = d < 0 ? -2 * d : d, w = vtypes[v->type].weight;
            const CrashRow *r;
            f = ((((f >> 8) * w) / 272) + 96) >> 4;
            r = &crash_rows[f > 31 ? 31 : f];
            crash_start(f, ((d * r->traffic) >> 8) * w >> 8, ((((2 * (car_x - x)) * 192) >> 7) * w) / 272, car_x > x);
            v->wobble = 1;
        }
        return;
    }
    if (busy) return;
    for (s = seg - 2 < 0 ? 0 : seg - 2; s < seg + 3; s++)
        for (i = obj_index[s]; i < obj_index[s + 1]; i++) {
            const Obj *o = &obj_data[i];
            const Box *b = &box_data[o->box];
            s32 z = s << 7, x = o->side * road_data[s].half + o->off, f;
            if (!o->box || !HERE(o) || z + b->z1 <= from || z + b->z0 >= at + 160 || x + b->x1 <= car_x - 40 || x + b->x0 >= car_x + 40) continue;
            if (o->box == SOFT) { crash.bump = 8; continue; }      /* road dividers and red arrows: driven over, 15 fields of rough ground (0x7D38) */
            f = ((speed >> 7) + 96) >> 4;
            if (f > 31) f = 31;
            /* thrown back towards the middle of the road */
            crash_start(f, -((speed * crash_rows[f].slow) >> 8), car_x < 0 ? -crash_rows[f].side : crash_rows[f].side, car_x < 0);
            return;
        }
}

COLD static void crash_step(void)
{
    s32 h;
    if (crash.safe) crash.safe--;
    if (crash.bump) crash.bump--;
    if (crash.sign) crash.sign--;
    if (!crash.on) return;
    if (crash.frame == 5) sound_play(crash.hit2);           /* 10 fields after the first */
    crash.side = crash.side * 156 / 256;
    crash.slow = crash.slow * 144 / 256;
    h = crash.height + crash.up - 4;
    crash.up -= 4;
    if (h <= 0) { if (crash.height > 0) sound_play(S_HIT1); h = 0; crash.up = (crash.up + 4) * -224 / 256; if (crash.up < 6) crash.up = 0; }
    crash.height = h;
    speed += crash.slow;
    if (speed < 0) speed = 0;
    car_x += crash.side;
    if (++crash.frame >= car_count[crash.row->anim]) { crash.on = 0; crash.safe = 15; crash.height = 0; steer = 0; }
}

/* Z changes up, Y changes down. */
static void shift(u16 pad)
{
    u16 now = pad & ~shift_old;
    int to = gear, top;
    shift_old = pad;
    if (!gear || crash.on) return;
    if ((now & P_Z) && gear < gears->count - 1) to = gear + 1;
    if ((now & P_Y) && gear > 1) to = gear - 1;
    if (to == gear) return;
    top = gears->ratio[to] << 8;
    if ((to > gear && rpm > 0xF000) || speed > top) spin = 12;       /* tyres squeal */
    gear = to;
}

/* Wheel and pedals as the arcade has them. Its program looks each one up in a table: 0xA0A0 copies them, 0xA1A3 and 0xA216 use them, and the
   lists are per car at 0xADCC. How far the car turns, for every 8 steps of the wheel from the middle: */
HIGH_DATA static const u8 wheel_turn[8][16] = {
    { 0, 5, 11, 13, 15, 17, 19, 20, 21, 22, 24, 26, 26, 26, 26, 26 },
    { 0, 4, 8, 11, 14, 16, 18, 19, 20, 22, 24, 26, 26, 26, 26, 26 },
    { 0, 3, 7, 9, 12, 15, 18, 21, 23, 26, 28, 30, 30, 30, 30, 30 },
    { 0, 4, 9, 12, 15, 17, 19, 21, 23, 24, 26, 30, 30, 30, 30, 30 },
    { 0, 5, 9, 11, 14, 16, 17, 18, 20, 22, 23, 25, 25, 25, 25, 25 },
    { 0, 4, 8, 11, 13, 15, 17, 18, 19, 21, 23, 25, 25, 25, 25, 25 },
    { 0, 5, 8, 10, 12, 14, 16, 18, 20, 22, 23, 24, 26, 28, 30, 31 },
    { 0, 5, 8, 10, 12, 14, 16, 18, 20, 21, 22, 23, 24, 26, 28, 30 } };
HIGH_DATA static const u16 wheel_brake[8] = { 400, 400, 500, 500, 990, 200, 700, 400 };       /* a tick, pedal down */
HIGH_DATA static const u16 wheel_slide[8] = { 300, 312, 286, 286, 240, 260, 182, 189 };       /* speed times turn, in 4096ths: the tyres slide */
#define CAR_KIND ((who ? chosen2 : chosen) & 7)     /* the ninth car is like the yellow one */

SMALL static int wheel_want(void)                         /* -31 to 31 */
{
    int at = analog[who].x * 2 - 255, far = (at < 0 ? -at : at) >> 1, k = (far - 4) >> 3, turn;
    const u8 *row = wheel_turn[CAR_KIND];
    if (far < (analog[who].kind == K_3D ? 11 : 8)) return 0;       /* the arcade's play is 8; a worn stick rests further off */
    turn = k >= 15 ? row[15] : (row[k] * 8 + (row[k + 1] - row[k]) * ((far - 4) & 7) + 4) >> 3;       /* between its steps: evenly */
    return at < 0 ? -turn : turn;
}

/* A pedal: -32 (the engine holds the car back) to 127, 0 at a quarter of the way (0xABCB). The brake (0xACCB) is the same without the part below 0. */
SMALL static int pedal(int down)
{
    HIGH_DATA static const s16 at[] = { 0, 16, 32, 40, 46, 64, 168, 201, 216, 240, 256 };
    HIGH_DATA static const s16 to[] = { -32, -30, -26, -23, -18, 0, 104, 121, 124, 127, 127 };
    int i = 0;
    while (down >= at[i + 1]) i++;
    return to[i] + (to[i + 1] - to[i]) * (down - at[i]) / (at[i + 1] - at[i]);
}

SMALL static int sliding(void)
{
    int st = steer < 0 ? -steer : steer;
    if (!analog[who].kind || autodrive || finished) return speed > 36000 && st > 27;
    return speed > 0x6000 && (st * 20 >> 4) * (speed >> 4) * (speed < 0xA000 ? (speed + 0x6000) >> 8 : 256) >> 16 > wheel_slide[CAR_KIND];
}

/* In a race the analog controllers have buttons of their own. Here they become those of the pad; how far the pedals are down stays in analog[].
   3D pad: right trigger, A or C accelerate, left trigger or B brake, up and down of the cross change the song.
   Wheel: as in Sega Rally: B or C accelerate, Z brakes, Y brakes gently, right paddle a gear up, left paddle a gear down, A and X the song before
   and after.
   Ordinary pad: as it is, or with L, R and Y, Z changing places. While X is held Y and Z stay, for X, Y and Z together. */
SMALL static u16 pad_race(void)
{
    int i;
    for (i = 0; i < 2; i++) {
        u16 raw = analog[i].raw, out = pads[i] & (P_LEFT | P_RIGHT | P_START);
        if (!analog[i].kind) {
            out = pads[i];
            if (!swapped[i]) continue;
            out &= ~(P_L | P_R | P_Y | P_Z);
            if (pads[i] & P_L) out |= P_Y;
            if (pads[i] & P_R) out |= P_Z;
            if (pads[i] & P_X) out |= pads[i] & (P_Y | P_Z);
            else { if (pads[i] & P_Y) out |= P_L; if (pads[i] & P_Z) out |= P_R; }
            pads[i] = out; continue;
        }
        if (analog[i].kind == K_3D) {
            out |= raw & (P_X | P_Y | P_Z);
            if (raw & P_UP) out |= P_R;
            if (raw & P_DOWN) out |= P_L;
            if (raw & (P_A | P_C)) analog[i].gas = 255;
            if (raw & P_B) analog[i].brake = 255;
            if (raw & (P_LEFT | P_RIGHT)) analog[i].x = raw & P_LEFT ? 0 : 255;
        } else {
            analog[i].gas = raw & (P_B | P_C) ? 255 : 0;
            analog[i].brake = raw & P_Z ? 255 : raw & P_Y ? 128 : 0;
            if ((raw & DRIVE) == DRIVE) out |= DRIVE;
            if (raw & P_DOWN) out |= P_Z;
            if (raw & P_UP) out |= P_Y;
            if (raw & P_A) out |= P_L;
            if ((raw & DRIVE) == P_X) out |= P_R;
        }
        if (analog[i].gas > 64) out |= P_A;
        if (analog[i].brake > 64) out |= P_B;
        pads[i] = out;
    }
    return pads[0];
}

/* What a car is pushed by, less drag, helped or hindered by the slope: the arcade's own sum (0xA163 to 0xA863). Half of it, and gain(),
   goes on the speed each tick. pull: the engine's, times the pedal (-32 to 127) / 64 */
static s32 net_force(s32 pull, s32 v, int seg)
{
    const Road *r = road_data + (seg > 2 ? seg : 2);        /* the road under the car: vpitch looks 12 segments ahead */
    return (pull + (r[-2].y - r[2].y) * 16 - (s32)((u32)v * v >> 16) - 6144) >> 6;
}
static s32 gain(s32 a) { return a / 2 + (a > 0) - (a < 0); }

/* When the speed grows fast without spinning wheels, the car leans back and a cloud comes from under it, one picture a tick and always
   all five. When it is braked hard the car dips (0x7938 in the arcade program). */
static void squat_step(s32 gain, int brake)
{
    int to = crash.on ? 0 : gain > 160 && spin != 2 ? -gain / 5 : brake && gain < -288 ? (-gain - 288) / 5 : 0, d = to - squat;
    if (puff || (to < 0 && !finished)) puff = puff == 5 ? 0 : puff + 1;
    if (d) { d >>= 3; if (!d) d = 1; }
    squat += d < -32 ? -32 : d > 6 ? 6 : d;
    if (squat > 24) squat = 24;
    if (squat < -80) squat = -80;
}

/* When it starts from a standstill the car swings from side to side for as long as its wheels spin, each car in its own way (measured
   in the arcade, see sway() in convert_car.py). It is over as soon as the accelerator is let go. 0: it does not */
static const u8 *swaying(void)
{
    const u8 *p = (const u8 *)(crash_rows + 32) + (sway - 1) / 2 * 2;
    return sway && sway <= 120 && *p != 255 ? p : 0;
}

#define PAD_BRAKE 128                               /* the button: stronger than the arcade's pedal */
SMALL static s32 drive_force(int gas, int brake, int seg)       /* gas: -32 to 127; brake: 0 to 127 or PAD_BRAKE */
{
    s32 top = gears->ratio[gear] * 0xFFFF >> 8, a, to;
    int locked = spin == 2;
    a = net_force(gears->pull[gear][speed >> 8] * gas >> 6, speed, seg);
    if (gas > 0) {
        if (a >= gears->spin * 2 && spin < 2) spin = 2;                        /* too much for the tyres */
        else if (a < gears->grip * 2 && spin == 2) spin = 0;
        if (spin == 2) a = gears->slip * 2;
    } else if (spin == 2) spin = 0;
    if (spin > 2 && --spin == 2) spin = 0;
    a = speed + a > top ? (top - speed) / 30 + (speed < top) - (speed > top) : gain(a);
    if (brake) {                                    /* hard: the wheels lock, and go on slipping when the accelerator takes over. A gentle pedal does not (0xA87A, 0xA9D3) */
        a = brake == PAD_BRAKE ? -900 : a - wheel_brake[CAR_KIND] * brake / 128;
        if (speed && spin < 2 && a <= (locked ? -576 : -448)) spin = 2;
    }
    to = speed == 0 && gas > 0 ? gas * 0xFF00 / 127 : (speed << 8) / gears->ratio[gear];
    if (to > 0xFFFF) to = 0xFFFF;
    rpm += (to - rpm) / (spin == 2 ? 10 : 3);       /* 0xA9B2, 0xAA9B */
    return a;
}

/* The arcade only has other cars when cabinets are linked, with a person in each, so how these drive is ours:
   the arcade's engine for each car, a lane, room given to whatever is ahead, and a little help to stay together. */
static void rivals_step(void)
{
    static u32 dice = 1;
    int i, j, ahead = 1;
    if (!cars_shown || !tick) return;
    for (i = 0; i < RIVALS; i++) {
        Rival *r = &rival[i];
        const Other *o = &others[i];
        int seg = r->pos >> 15, gap = (r->pos - car_pos) >> 15, near = 22, half, help = 240 - i * 4;
        s32 to, a, top = o->ratio * 0xFFFF >> 8, dz, dx, slow = -1;
        if (linked) { if (i != mate) continue; goto touch; }
        if (seg < 0) seg = 0;
        half = road_data[seg].half;
        dice = dice * 1103515245 + 12345;
        if ((dice >> 16 & 127) == 0) r->lane = (int)(dice >> 24 & 127) - 64;
        to = r->lane * half / 96;
        for (j = -1; j < MAXVEH + RIVALS; j++) {                        /* the player, traffic, the other rivals */
            s32 ox, os, d;
            if (j < 0) { d = car_pos - r->pos; ox = car_x; os = speed; }
            else if (j < MAXVEH) {
                if (!veh[j].on) continue;
                d = (veh[j].seg << 15) + (veh[j].frac << 8) - r->pos; ox = veh_x(&veh[j]); os = veh[j].speed * 256;
            } else {
                if (j - MAXVEH == i) continue;
                d = rival[j - MAXVEH].pos - r->pos; ox = rival[j - MAXVEH].x; os = rival[j - MAXVEH].speed;
            }
            if (d <= 0 || d >> 15 >= near || os > r->speed + 500 || ox - r->x > 100 || ox - r->x < -100) continue;
            near = d >> 15;
            to = ox > 0 ? ox - 130 : ox + 130;
            if (d < 3 << 15 && ox - r->x < 84 && ox - r->x > -84) slow = os;
        }
        if (link.state && seg < GATE + 2) { to = link.right ? half / 2 : -half / 2; }     /* one half is closed */
        if (to > half - 50) to = half - 50;
        if (to < 50 - half) to = 50 - half;
        dx = (to - r->x) / 8;
        if (dx > 9) dx = 9;
        if (dx < -9) dx = -9;
        if (r->speed < 0x4000) dx = dx * r->speed / 0x4000;
        r->x += dx; r->turn = dx;
        if (gap > 40) help -= gap > 160 ? 60 : (gap - 40) / 2;
        if (gap < -40) help += gap < -100 ? 30 : (-gap - 40) / 2;
        a = net_force((o->pull[r->speed >> 8] * help >> 8) * 127 >> 6, r->speed, seg);
        if (a >= o->spin * 2) r->spin = 1; else if (a < o->grip * 2) r->spin = 0;
        r->speed += gain(r->spin ? o->slip * 2 : a);
        if (r->brake) r->brake--;
        if (slow >= 0 && r->speed > slow) { r->speed = slow; r->brake = 8; }
        if (r->speed > top) r->speed = top;
        if (r->speed < 0) r->speed = 0;
        r->pos += r->speed;
        if (r->pos > (road_len - 120) << 15) r->pos = (road_len - 120) << 15;

        /* touching the player: both cars are 160 long and 80 wide */
touch:
        if (r->bumped) r->bumped--;
        dz = (r->pos >> 8) - (car_pos >> 8); dx = r->x - car_x;
        if (dz < 160 && dz > -160 && dx < 80 && dx > -80 && !crash.on && !crash.safe && !finished) {
            s32 closing = speed - r->speed;
            int felt = shown[0] >> i & 1;                               /* or only the other one gives way */
            if (!felt || dx > 56 || dx < -56 || closing < 0 || dz < 0) {         /* side by side, or hit from behind */
                int push = dx > 0 ? 8 : -8;
                r->x += push; if (felt) car_x -= push;
                if (dz < -100 && r->speed > speed) { s32 v = speed; if (felt) speed += (r->speed - v) / 4; r->speed = v - 1500 < 0 ? 0 : v - 1500; }
                if (!r->bumped && felt) sound_play(S_HIT0);
            } else if (closing < 12000) {                               /* a nudge from behind */
                speed = r->speed > 1500 ? r->speed - 1500 : 0; r->speed += closing / 2;
                if (!r->bumped) sound_play(S_HIT0);
            } else {
                int f = (((2 * closing >> 8) * 240 / 272) + 96) >> 4, w = f > 31 ? 31 : f;
                crash_start(f, -(closing * crash_rows[w].traffic >> 8), -dx * 2, dx < 0);
                r->speed += closing / 3;
            }
            if (felt) r->bumped = 12;
        }
        if (r->pos > car_pos) ahead++;
    }
#ifdef GOAL
    ahead = GOAL;
#endif
    if (!finished) place = ahead;
}

/* Two players have one clock, also over the cable, as in the arcade: it goes on until it is at 0 and both cars stand, or are at the goal. */
SMALL static void clock_step(void)
{
    int road = linked && rival[mate].pos > car_pos ? net.in.flags & F_ROAD : link.state;        /* the first car counts */
    if (!finished || (two && !foe.finished)) {
        tick++;
        if (time_left > 0 && !(road && (rest == 1 || (rest && tick & 1)))) time_left--;     /* between stages the easy clock rests, and the medium one runs at half speed */
#ifdef DEBUG
        if (autodrive && time_left < 300) time_left = 900;
#endif
    }
    net.still = finished || (time_left == 0 && speed == 0 && !crash.on);
    if (time_left || !net.still || (finished && (!two || foe.finished)) || (two && !foe.finished && (foe.speed || foe.crash.on))) return;
    if (linked && !net.result) {
        s32 other = net_place();
        if (!(net.in.flags & F_STILL)) return;
        net.result = 1 + (net.goal || other > car_pos || (other == car_pos && net.guest));
    }
    time_up++;
}

/* One arcade logic step (1/30 s). */
static void game_step(u16 pad)
{
    int seg = car_pos >> 15, want = 0, gas, brake, wheel = analog[who].kind && !autodrive, half = road_data[seg].half, from = car_pos >> 8;
    s32 old = road_data[seg].yaw, turn, max, side, a, was;
    int i;
    gas = pad & (P_A | P_C | P_UP) ? 127 : -32; brake = pad & (P_B | P_DOWN) ? PAD_BRAKE : 0;
    if (wheel) { gas = pedal(analog[who].gas); brake = pedal(analog[who].brake); if (brake < 0) brake = 0; if (brake) gas = -32; }
    if (go_wait) {                                  /* the lights: only the engine answers */
        shift(pad);
        if (linked && !net.running) go_wait = START_WAIT;  /* the other console is still loading */
        rpm += ((gas > 0 ? 0x1000 + gas * 0xEF00 / 127 : 0x1000) - rpm) / 6;
        if (!who && !--go_wait) { if (!demo_on) { music_play(song_file(music, stage)); ticker_start(music); radio_tune(); if (music == RADIO) radio_talk(1); } go_shown = 30; sound_play(S_GO); sound_play(S_CROWD); }
        if (go_wait) return;                        /* the car moves off in the same step as GO appears, for both players */
    }
    if (!who && go_shown) go_shown--;
    if (pad & P_LEFT) want = -30;
    if (pad & P_RIGHT) want = 30;
    if (wheel) want = wheel_want();
    if (autodrive) {
        /* aim for the road centre, leading the bend */
        s32 t = (s16)((road_data[seg + 4].yaw - road_data[seg].yaw) << 4) >> 4;
        int to = linked ? NET_X : !two ? 0 : who ? 70 : -70, left = road_end - seg;
        if (FORKS && left < 130 && left > -158) to = (route >> course[stage].depth & 1) ? half / 2 : -half / 2;       /* pick a side of the fork */
        {   /* go round whatever is ahead */
            int i, best = 30;
            for (i = 0; i < MAXVEH + (other_cars ? RIVALS : 0); i++) {
                const Rival *r = &rival[i - MAXVEH];
                int d = i < MAXVEH ? veh[i].seg - seg : (r->pos >> 15) - seg;
                s32 x;
                if (i < MAXVEH ? !veh[i].on : r->speed > speed + 2000) continue;
                if (d < 0 || d >= best || (i >= MAXVEH && left < 50 && left > -158)) continue;   /* the fork matters more */
                x = i < MAXVEH ? veh_x(&veh[i]) : r->x;
#ifdef HITRIVAL
                if (i < MAXVEH) continue;
#endif
#ifndef HITTEST
                if (x - to > 110 || x - to < -110) continue;
#endif
                best = d;
#ifdef HITTEST
                to = x;                             /* test build: aim for them */
#else
                to = x > 0 ? x - 140 : x + 140;
#endif
            }
        }
#ifdef FORKBOTH
        if (linked && net.guest && speed > 45000) speed = 45000;        /* so the host is first */
#endif
#ifdef NETHIT                                       /* test: the guest is faster and drives into the other one */
        if (linked && net.guest && tick > 90) { s32 d = rival[mate].pos - car_pos; if (d > 0 && d < 40 << 15) to = rival[mate].x; if (d > 0 && speed < 60000) speed += 300; if (d < -(10 << 15)) speed -= 800; }
#endif
        want = t * speed / 90000 - (car_x - to) / 4;
        if (want > 30) want = 30;
        if (want < -30) want = -30;
        gas = 127; brake = 0;
    }
    if (time_left == 0 && gas > -32) gas = -32;                  /* out of time: roll to a stop */
    if (crash.on) { gas = -32; brake = want = 0; }
    braking = brake;

    i = wheel ? 15 : 5;                             /* the arcade's wheel acts at once; this only softens a stick that is let go */
    steer += steer < want ? (want - steer > i ? i : want - steer) : (steer - want > i ? -i : want - steer);
    if (autodrive && gear) {
        if (rpm > 0xF400 && gear < gears->count - 1) pad |= P_Z;
        if (rpm < 0x7000 && gear > 1) pad |= P_Y;
    }
    shift(pad);
    a = drive_force(gas, brake, seg);
    sway = crash.on || finished || gas <= 0 ? 0 : sway ? sway + (sway < 121) : speed == 0;
    smoke = crash.on ? 0 : finished ? braking && speed : (spin == 2 && speed) || swaying() || (brake && speed > 24000) ? 1 : sliding() ? 2 : 0;
    was = speed;
    side = car_x < 0 ? -car_x : car_x;
    if (side > half - 24 && speed > 20000) a = -1100;                    /* on the dirt */
    else if (crash.bump && speed > 25000) a = -(speed - 25000) / 26;      /* measured in the arcade between 28000 and 55000 */
    if (!finished) speed += a;
    if (speed < 0) speed = 0;
    if (speed > 62000) speed = 62000;
#ifdef TOPSPEED                                      /* test: a slow car */
    if (speed > TOPSPEED) speed = TOPSPEED;
#endif

    if (finished && !crash.on) {                    /* past the goal the car drives itself to the party and stops with a slide */
        int left = (PARTY << 15) + ((who ? chosen2 : chosen) == 3 ? -0x8000 : 0x4000) - car_pos;       /* the silver car stops a little sooner */
        braking = left < 30 << 15 && state_time < PARTY_WAIT;
        speed = left < 30 << 15 ? speed - 1044 : speed > 44544 + 600 ? speed - 600 : speed < 44544 - 300 ? speed + 300 : 44544;
        if (speed < 0 || left <= 0) speed = 0;
        steer = left < 30 << 15 ? -30 : 0;
        a = car_x - (linked ? NET_X : !two ? 0 : who ? 70 : -70);
        car_x -= a > 8 ? 8 : a < -8 ? -8 : a;
    }
    squat_step(speed - was, brake);
    car_pos += speed;                               /* 256 units = 1, 128 units = 1 segment */
    if (finished) car_pos += rolling();
    if (car_pos > (road_len - 100) << 15) car_pos = (road_len - 100) << 15;
    turn = (s16)((road_data[car_pos >> 15].yaw - old) << 4) >> 4;
    a = steer * 20 / 16;
    a = speed < 0x2000 ? a * speed / 0x4000 : speed < 0xA000 ? a * (speed + 0x6000) / 0x10000 : a;
    if (crash.on || finished) a = turn = 0;
    car_x += a - 2 * turn;                          /* bends push the car outwards */
    find_lead();
    if (!who) { link_longer(); find_lead(); }
    crash_step();
    if (!who) traffic_step(lead_pos >> 15);
#ifdef HITFORK                                      /* test: over the dividers, through the gate on the right (2: left), then over the red arrows into the barrier */
    {
        static const s16 arrow[9] = { 352, 320, 288, 256, 224, 192, 128, 64, 0 };
        int s = car_pos >> 15, d = s - road_end, k = (d - 84) / 8, sign = HITFORK == 1 ? 1 : -1, x;
        if (d > -160 && d < 170 && !crash.on) {
            x = d < -40 ? 0 : d < 20 ? sign * 150 : -sign * arrow[k < 0 ? 0 : k > 8 ? 8 : k];
            if (d >= 154) x = -sign * 100;
            car_x += x - car_x > 60 ? 60 : x - car_x < -60 ? -60 : x - car_x;
        }
    }
#endif
    crash_check(from);
    if (!who) rivals_step();
    if (two && !finished) place = car_pos >= foe.car_pos ? 1 : 2;
    max = road_data[car_pos >> 15].half + 96;
    if (car_x > max) car_x = max;
    if (car_x < -max) car_x = -max;
    if (who) return;
    beat++;
    clock_step();
}

/* Two players side by side push each other away; one who runs into the back of the other is slowed and gives a shove. Each feels only what
   is in their own half of the screen. */
COLD static void players_touch(void)
{
    static int quiet;
    s32 dz = (foe.car_pos >> 8) - (car_pos >> 8), dx = foe.car_x - car_x, push = dx > 0 ? 8 : -8;
    if (quiet) quiet--;
    if (dz >= 160 || dz <= -160 || dx >= 80 || dx <= -80 || crash.on || foe.crash.on || finished || foe.finished) return;
    if (!((shown[0] | shown[1]) & FOE_SHOWN)) return;
    if (shown[0] & FOE_SHOWN) car_x -= push;
    if (shown[1] & FOE_SHOWN) foe.car_x += push;
    if (dx < 56 && dx > -56) {
        s32 *back = dz > 0 ? &speed : &foe.speed, *front = dz > 0 ? &foe.speed : &speed, d = *back - *front;
        if (d > 0) {
            if (shown[dz < 0] & FOE_SHOWN) *back = *front > 1500 ? *front - 1500 : 0;
            if (shown[dz > 0] & FOE_SHOWN) { *front += d / 3; if (*front > 62000) *front = 62000; }
        }
    }
    if (!quiet) sound_play(S_HIT0);
    quiet = 12;
}

/* ------------------------------------------------------------ drawing */
/* Where something is on the screen that is AT (128 = 1 segment) along the road and OFF from its middle. Returns its size, 4096: life size,
   0: too close. Far away it is between road points K and K + 1. Near the view one of them may be out of sight, and the size between them
   is quite another. */
static FAR struct { s32 x, y, z, sy, cy, sp, cp; } cam;
static __attribute__((noinline)) s32 spot(int k, int at, s32 off, s32 *x, s32 *y)
{
    const Road *r = &road_data[at >> 7];
    int a = at & 127;
    if (pt[k].f && pt[k].f < 0x300 >> two && k + 1 < VIEW_SEGS && pt[k + 1].f) {
        s32 f = (pt[k].f * (128 - a) + pt[k + 1].f * a) >> 7;
        *x = 160 + ((pt[k].x * (128 - a) + pt[k + 1].x * a) >> 7) + ((off * f) >> 12); *y = (pt[k].y * (128 - a) + pt[k + 1].y * a) >> 7;
        return f;
    }
    {
    s32 dx = (r->x << 4) + ((r[1].x - r->x) * a >> 3) - cam.x, dy = (r->y << 4) + ((r[1].y - r->y) * a >> 3) - cam.y, dz = (r->z << 4) + ((r[1].z - r->z) * a >> 3) - cam.z;
    s32 d = ((s64)dx * cam.sy + (s64)dz * cam.cy) >> 14, z = ((s64)d * cam.cp - (s64)dy * cam.sp) >> 14, f;
    if (z < 100 << 4) return 0;
    f = (786432 << (4 - two)) / z;
    *x = 160 + (((s32)(((s64)dx * cam.cy - (s64)dz * cam.sy) >> 14) * f) >> 16) + ((off * f) >> 12);
    *y = (222 >> two) - ((s32)(((s64)dy * cam.cp + (s64)d * cam.sp) >> 14) * f >> 16);
    return f;
    }
}

static void draw_sprite(s32 x, s32 y, s32 w, s32 h, s32 clip, int flip, u32 at, const Tex *t)
{
    Cmd *c;
    if (x > 319 || x + w <= 0 || y > clip || y + h <= 0 || x + w > 1020 || y + h > 1020 || x < -1020) return;
    if (two) {
        if (y + h - 1 <= clip) clip = 111;
        if (clip != clip_now) { clip_now = clip; c = cmd_new(8); c->xa = 0; c->ya = oy; c->xc = 319; c->yc = oy + clip; }
        y += oy; clip = 0;
    } else if (y + h - 1 > clip) {                  /* foot hidden behind a crest */
        c = cmd_new(8); c->xa = 0; c->ya = 0; c->xc = 319; c->yc = clip;
    } else clip = 1000;
    c = cmd_new(1 | flip);
    c->pmod = clip == 1000 ? 0x0088 : 0x0488;
    c->colr = (at + (t->lut == 0xFFFFFFFF ? 0 : t->lut)) >> 3; c->srca = (at + t->addr) >> 3; c->size = (t->w >> 3 & 63) << 8 | t->h;
    c->xa = x; c->ya = y; c->xc = x + w - 1; c->yc = y + h - 1;
}

static void draw_object(const Obj *o, int k)
{
    s32 f = pt[k].f, x, y, s, w, h, clip = pt[k].clip;
    int m, i;
    u32 at;
    const Tex *t;
    x = 160 + pt[k].x + (((o->side * pt[k].half + o->off) * f) >> 12);
    y = pt[k].y + ((o->height * f) >> 12);
    if (x < -900 || x > 1000 || y < -200 || y > 700) return;
    s = f << o->dbl;
    i = (s > 0xFFF ? 0xFFF : s) >> 5;
    m = mip_table[o->mip & 7][i];
    s >>= m >> 4;
    i = model_tex[o->model + (o->mip > 7 ? beat / ((o->mip >> 6) + 1) % ((o->mip >> 3 & 7) + 1) : 0)][m & 15];     /* crowds that wave */
    if (!(at = tex_at[i])) return;
    t = &tex_info[i];
    s <<= t->w >> 12;                               /* stored at half its size to save memory */
    w = (s * (t->w & 0xFFF)) >> 8; h = (s * t->h) >> 8;
    if (w < 1 || h < 1) return;
    if ((o->flags & 3) == 1) x -= w - 1; else if ((o->flags & 3) != 2) x -= w >> 1;
    if ((o->flags & 12) == 4) y -= h - 1; else if ((o->flags & 12) != 8) y -= h >> 1;
    i = ncmd;
    draw_sprite(x, y, w, h, clip, (o->flags & 0xC0) >> 2, at, t);
    if (ncmd > i) { Cmd *c = &cmds[ncmd - 1]; c->pad = 0x200 | who << 10 | (x + (w >> 1) > 160 + pt[k].x) << 8 | o->model; c->grda = o->seg; }     /* for thin_out() */
}

/* ------------------------------------------------------------ birds, animals, planes and balloons */
#define MAXMOVE 48
enum { WAITS = 1, RISES = 2, KEEPS_UP = 4, PACES = 8 };        /* stands there until its time comes; balloon; as fast as the player */
static FAR struct { s32 pos, x, y; int t, right, at; } mv[MAXMOVE];   /* pos: 128 = 1 segment. t: 0 waiting, -1 gone, else ticks + 1 */
static const Mover *movers;
static int nmovers;

SMALL static void movers_reset(void)
{
    int i;
    movers = SECT(movers);
    for (i = 0; movers[i].seg != 0x7FFF; i++) { mv[i].pos = (movers[i].seg + link.join) << 7; mv[i].x = movers[i].x; mv[i].y = movers[i].y; mv[i].t = 0; mv[i].right = movers[i].dx > 0; mv[i].at = 0; if (movers[i].kind & PACES) mv[i].pos += 127; }     /* just in front of the crowd there */
    nmovers = i;
}

COLD static void movers_step(void)
{
    int i, seg = lead_pos >> 15, last = trail_pos >> 15;
    for (i = 0; i < nmovers; i++) {
        const Mover *m = &movers[i];
        if (mv[i].t < 0) continue;
        if (mv[i].t == 0 && ((m->kind & RISES) ? tick < 2 : seg < m->start + link.join + (m->kind & PACES ? 28 : 0))) continue;
        mv[i].t++;
        if (m->kind & PACES) {                      /* across the screen and back; "at" is where it was drawn */
            int far = m->dx > 0 ? 32 : -32;         /* each goes farther on the way back than on the way it came */
            if (mv[i].at < -208 - far) mv[i].right = 1; else if (mv[i].at > 208 - far) mv[i].right = 0;
            mv[i].x += mv[i].right ? 22 : -22;
        } else if (m->kind & RISES) { mv[i].x += m->dx; mv[i].y -= mv[i].t >> 1; }
        else if (mv[i].t <= m->lead) mv[i].y += m->leady;
        else { mv[i].x += m->dx; mv[i].y += m->dy; }
        mv[i].pos += m->dz + ((m->kind & KEEPS_UP) ? speed >> 9 : 0);
        if (mv[i].pos < (last - 3) << 7 || mv[i].pos > (seg + VIEW_SEGS) << 7 || mv[i].y < -12288) mv[i].t = -1;
    }
}

static void draw_mover(int i, int k)
{
    const Mover *m = &movers[i];
    const Tex *t;
    s32 f, x, y, w, h;
    int n;
    u32 at;
    if (!mv[i].t && !(m->kind & WAITS)) return;
    f = spot(k, mv[i].pos, m->side * pt[k].half + mv[i].x, &x, &y);
    if (!f || f > 0x1200 >> two) return;
    y += (mv[i].y * f) >> 12;
    mv[i].at = x - 160;
    if (m->kind & PACES) { w = (m->leady * f) >> 12 << (m->dbl & 3); x += mv[i].right ? -w : w; }     /* one part of a figure: the sleigh, the reindeer */
    if (x < -300 || x > 620 || y < -300 || y > 500) return;
    n = model_tex[mv[i].t ? m->model2 + mv[i].t / (m->dbl >> 5) % ((m->dbl >> 2 & 7) + 1) : m->model][0];   /* wings, legs, rotors */
    if (!(at = tex_at[n])) return;
    t = &tex_info[n];
    f = (f << (m->dbl & 3) >> 4) << (t->w >> 12);
    w = (f * (t->w & 0xFFF)) >> 8; h = (f * t->h) >> 8;
    if (w < 1 || h < 1) return;
    if ((m->flags & 3) == 1) x -= w - 1; else if ((m->flags & 3) != 2) x -= w >> 1;
    if ((m->flags & 12) == 4) y -= h - 1; else if ((m->flags & 12) != 8) y -= h >> 1;
    draw_sprite(x, y, w, h, pt[k].clip, ((m->flags & 0xC0) ^ ((m->kind & PACES) && mv[i].right ? 0x40 : 0)) >> 2, at, t);
}

/* How far the view looks down behind each car, 4096 to the circle (0x208018 in the arcade) */
static const u16 car_tilt[CARS_ALL] = { 232, 240, 272, 272, 272, 256, 400, 320, 232 };
#define CAR_TILT car_tilt[who ? chosen2 : chosen]

static void draw_vehicle(Vehicle *v, int k)
{
    static const s8 shake[21] = { 0, -1, -2, -3, -4, -3, -2, -1, 0, 1, 2, 3, 2, 1, 0, -1, -2, -1, 0, 1, 0 };
    const VType *ty = &vtypes[v->type];
    const VView *view;
    const Tex *t;
    Tex lit;
    int row;
    s32 x, y, s, w, h, f = spot(k, (v->seg << 7) + v->frac, veh_x(v), &x, &y);
    int fr, flip, n = ncmd;
    u32 at;
    if (!f || f > 0x1800 >> two) return;
    x -= 160;
    if (ty->count < 32) fr = beat / vviews[ty->first[0]].ticks % ty->count;         /* running */
    else {                                          /* seen from the left or right */
        fr = ((s16)((road_data[car_pos >> 15].yaw - road_data[v->seg].yaw) << 4) >> 6) + (x >> 2) + 16 + shake[v->wobble];
        fr = fr < 4 ? 4 : fr > 27 ? 27 : fr;
    }
    /* seen from below, level or above: the slopes here and there, and the camera's own tilt */
    row = car_pos >> 15; row = (road_data[row].y - road_data[row + 1].y - road_data[v->seg].y + road_data[v->seg + 1].y) * 5;
    row = (row + (road_data[car_pos >> 15].vpitch / 16 + CAR_TILT) / 4) >> 6;
    view = &vviews[ty->first[row < 0 ? 0 : row > 3 ? 3 : row] + fr];
    if (!(at = tex_at[view->tex])) return;
    lit = tex_info[view->tex]; lit.lut += ty->colours * 32; t = &lit;
    flip = view->flip >> 2;
    s = f >> (3 + ty->small);
    w = ((s << (t->w >> 12)) * (t->w & 0xFFF)) >> 8; h = ((s << (t->w >> 12)) * t->h) >> 8;
    if (w < 1 || h < 1) return;
    draw_sprite(160 + x + ((view->x * s) >> 8) - (w >> 1), y + ((view->y * s) >> 8) - h + 1, w, h, pt[k].clip, flip, at, t);
    if (ncmd > n) v->seen |= DRAWN;
}

/* How far up a car is seen from, 0 to 5, as in the arcade (0x78D3): how much more steeply the view looks down than the road under the car goes, in steps of 48
   (4096 to the circle). The road's own slope is worked out from the heights of its points; the last term makes an angle of the sine. */
COLD static int height_of(int seg, s32 view)
{
    const Road *r = &road_data[seg < 4 ? 2 : seg - 2];         /* two segments nearer than the car: closest to the arcade on San Francisco's crests */
    s32 up = (r[-2].y - r[2].y) * 163 >> 7;
    up += up * (up * up >> 10) / 2490;
    view = (view - 176 - up) / 48;
    return view < 0 ? 0 : view > 5 ? 5 : view;
}

COLD static void draw_rival(int i, int k)
{
    const Rival *r = &rival[i];
    const CarView *cv;
    const Tex *t;
    Tex lit;
    s32 x, y, w, h, off, f = spot(k, r->pos >> 8, r->x, &x, &y);
    int turn, flip, n = ncmd;
    if (!f || f > 0x1800) return;
    x -= 160;
    /* seen from the left or right, or steering */
    turn = ((s16)((road_data[car_pos >> 15].yaw - road_data[r->pos >> 15].yaw) << 4) >> 6) + (x >> 3) - r->turn / 2;
    flip = turn < 0; if (flip) turn = -turn;
    if (linked) i = height_of(r->pos >> 15, road_data[r->pos >> 15].vpitch / 16 + car_tilt[net.look]);     /* the other player's car, see mate_pictures() */
    cv = &other_view[i][turn < 3 ? 0 : turn < 9 || act.done ? 1 : 2];
    t = (const Tex *)CAR(info) + cv->tex;
    w = (f * t->w) >> 12; h = (f * t->h) >> 12;
    if (w < 1 || h < 1) return;
    off = ((flip ? -cv->x : cv->x) * f) >> 12;
    lit = *t; if (r->brake) lit.lut += 32;                     /* the colours with brake lights on follow the others */
    draw_sprite(160 + x + off - (w >> 1), y + ((cv->y * f) >> 12) - h + 1, w, h, pt[k].clip, flip << 4, CAR_VRAM, &lit);
    if (ncmd > n) shown[who] |= 1 << (r - rival);
}

/* Split screen: the colours after those of the picture. 1: wheels turned a little, 2: brake lights */
static u32 look_of(s32 v, int brakes) { return (v && beat & 2 ? 32 : 0) + (brakes ? 64 : 0); }

/* which picture of the two in the car (hills.py) */
static int moment(s32 v) { return v <= 2000 ? 0 : two ? beat >> 1 & 1 : 1 + beat % 3; }

/* Undoes squeeze() in hills.py */
static void unpack(u8 *to, const u8 *s, const u8 *end)
{
    u32 flags = 1;
    while (to < end) {
        if (flags == 1) flags = 0x100 | *s++;
        if (flags & 1) {
            u32 n = (s[0] >> 4) + 3;
            const u8 *from = to - ((s[0] & 15) << 8 | s[1]) - 1;
            s += 2; if (n == 18) n += *s++;
            do *to++ = *from++; while (--n);
        } else *to++ = *s++;
        flags >>= 1;
    }
}

/* Picture K of a car (hard turn to straight for each height, then three for the start), and the two in it, turned to one side: unpacked behind the packed ones
   and copied to picture memory, unless it is there from before. There is room for two of them, as the last one may still be on the way to the screen.
   n: 0, 1 a player's own car, 2, 3 that car in the other half. */
static FAR struct { u16 of, at, next; } seen_as[4];
#define LATER 64                                    /* K + this: at 60 pictures a second the car itself is unpacked in one picture, the crew in the next, and until then the last one stays */
COLD static const Pose *hill(int n, u32 mem, u32 vram, int k, int *flip, u32 *at)
{
    const Hills *l = (const Hills *)(mem + ((const CarHead *)mem)->tex);
    const Pose *p;
    int want = 1 + 2 * (k & 63) + *flip, body = 1, crew = 1;
    if (k >= LATER && fast && seen_as[n].of) {
        if (seen_as[n].next) { want = seen_as[n].next; body = 0; }
        else if (want != seen_as[n].of) { seen_as[n].next = want; crew = 0; }
    }
    if (crew) seen_as[n].next = 0;
    if (want != seen_as[n].of) {
        u8 *to = (u8 *)l + l->bytes, *end;
        u32 slot = VDP1_VRAM + vram + l->slot * ((seen_as[n].at ^ 1) + (n & 2));
        p = &l->pose[(want - 1) >> 1];
        end = to + ((two ? 159 + p->w * p->h / 2 : 31 + p->w * p->h) & ~31);
        if (body) { unpack(to, (const u8 *)l + p->body, end); copy32(slot, to, end - to); }
        if (crew) {
            int side = (want - 1) & 1;
            unpack(end, (const u8 *)l + p->crew[side], end + p->size[side] * 32); copy32(slot + (end - to), end, p->size[side] * 32);
            seen_as[n].of = want; seen_as[n].at ^= 1;
        }
    }
    *flip = (seen_as[n].of - 1) & 1;
    *at = vram + l->slot * (seen_as[n].at + (n & 2));
    return &l->pose[(seen_as[n].of - 1) >> 1];
}

/* The other player, with the pictures of their own car file. */
COLD static void draw_foe(int k)
{
    const CarView *cv;
    const Pose *p = 0;
    const Rider *r;
    Tex lit;
    u32 at;
    int k0, dx, dy;
    s32 x, y, w, h, off, f = spot(k, foe.car_pos >> 8, foe.car_x, &x, &y);
    int turn, flip, n = ncmd;
    if (!f || f > 0x1800 >> 1) return;
    x -= 160;
    turn = ((s16)((road_data[car_pos >> 15].yaw - road_data[foe.car_pos >> 15].yaw) << 4) >> 6) + (x >> 2) - foe.steer / 3;
    flip = turn < 0; if (flip) turn = -turn;
    k0 = height[!who] * 5 + (turn < 3 ? 4 : turn < 6 ? 3 : turn < 10 ? 2 : turn < 17 ? 1 : 0);
    if (foe.crash.on) { cv = &foe.anim[foe.crash.row->anim][foe.crash.frame]; flip = foe.crash.mirror ^ cv->flip; y -= foe.crash.height * f >> 12; k0 = cv->tex; }
    if (!foe.crash.on || k0 < 5) {
        p = hill(3 - who, foe.car_mem, foe.vram, k0, &flip, &at);
        lit.addr = 128; lit.lut = look_of(foe.speed, foe.braking); lit.w = p->w; lit.h = p->h; dx = p->x; dy = p->y;
    } else {
        lit = ((const Tex *)(foe.car_mem + ((const CarHead *)foe.car_mem)->info))[k0]; at = foe.vram; dx = cv->x; dy = cv->y;
    }
    w = (f * (lit.w & 0xFFF)) >> 11; h = (f * lit.h) >> 11;
    if (w < 1 || h < 1) return;
    off = ((flip ? -dx : dx) * f) >> 12;
    draw_sprite(160 + x + off - (w >> 1), y + ((dy * f) >> 12) - h + 1, w, h, pt[k].clip, flip << 4, at, &lit);
    if (ncmd > n) shown[who] |= FOE_SHOWN;
    if (!p || (foe.crash.on && foe.crash.big)) return;
    for (r = p->rider[flip][moment(foe.speed)], n = 0; n < 2; n++, r++) {
        lit.addr = r->at * 8; lit.lut = lit.addr - 32; lit.w = r->w; lit.h = r->h;
        w = (f * r->w) >> 11; h = (f * r->h) >> 11;
        if (w > 1 && h > 1) draw_sprite(160 + x + (r->x * f >> 11), y + (r->y * f >> 11) + 1, w, h, pt[k].clip, 0, at, &lit);
    }
}

/* The arcade's routines at 0x17D70, 0x17E1B, 0x17EF2 and 0x180CB. top: highest line of the road */
static void draw_marks(int heading, int bg_y, int top)
{
    const Mark *m;
    for (m = marks; m->tex != 0xFFFF; m++) {
        const Tex *t = &tex_info[m->tex];
        if (!tex_at[m->tex]) continue;
        int d = (heading - m->heading) & 1023, x, y = 255 + m->y - bg_y, f = 4096, wd, h, n, big = t->w >> 12 & 1, first;
        x = (m->kind & 15) ? 800 - d - (d >> 2) : 672 - d;
        if (x < -m->half || x > 320 + m->half) continue;
        if ((m->kind & 15) && y > top - m->y) y = top - m->y;
        if (m->kind == 2) {
            n = ((car_pos >> 15) - (link.state == L_READY ? link.join : 0) + m->base) >> 1;     /* seen from the road before the stage, too */
            f = SIN(n > 1024 ? 1024 : n < 0 ? 0 : n) >> 2;
        }
        wd = ((t->w & 0xFFF) << big) * f >> 12; h = (t->h << big) * f >> 12;
        first = ncmd;
        draw_sprite(x + (m->dx * f >> 12), y + (m->dy * f >> 12), wd, h, VH - 1, m->flip << 4, tex_at[m->tex], t);
        if (ncmd == first) continue;
        first = ncmd - 1;
        if (m->kind & 0x10) cmds[first].pmod |= 0x100;
        if (t->w & 0x2000) { cmds[first].pmod = two ? 0x0498 : 0x0098; cmds[first].colr = 0x4600; }    /* 128 colours, behind the road */
    }
}

static int car_view(void)                           /* turning hard to straight */
{
    int a = steer < 0 ? -steer : steer;
    return a > 17 ? 0 : a > 6 ? 1 : a > 3 ? 2 : a > 0 ? 3 : 4;
}

static void clip_half(void)                         /* nothing goes over into the other player's half */
{
    Cmd *c = cmd_new(8);
    clip_now = 111; c->xa = 0; c->ya = oy; c->xc = 319; c->yc = oy + 111;
}

/* What the tyres throw up beside the road, as in the arcade at 0xB52F (convert.py). right: 1 for the right wheel */
typedef struct { u16 left, sign; struct { u16 tex; u8 n, turned; s16 at[5][2]; } kind[16]; struct { s16 end, from, second; u8 kind[2]; } edge[]; } Sprays;
SMALL static int spray_kind(int right)
{
    const Sprays *s = SECT(sprays);
    int seg = car_pos >> 15, half = road_data[seg].half, i, d, side, found = 0;
    for (side = 0; side < 2; side++) {              /* the right edge of the road, then the left one */
        d = (side ? -car_x : car_x) + (side == right ? -36 : 36) - half;
        for (i = side ? s->left : 0; s->edge[i].end < seg; i++) ;
        if (d > s->edge[i].from) found = s->edge[i].kind[d > s->edge[i].second];
    }
    return s->kind[found].n ? found : 0;
}

/* wheel: where each wheel is, x and y. The pictures are for the left one. Returns 0 if there is nothing for one of them */
/* The cloud from below the car (model 68), first is the first of its pictures: only what can be seen of it on the screen is stored.
   Split screen has no room for them, and shows the wheels' smoke at the same places. */
COLD static void draw_puff(const CarView *first)
{
    static const s8 at[4][2] = { { -9, -3 }, { -18, -2 }, { -22, 3 }, { -28, 8 } };                 /* split screen: middle and top */
    const CarView *p = first + puff - 1;
    const Tex *t;
    int n;
    if (!puff || puff > 4) return;                  /* the fifth is out of sight */
    t = (const Tex *)CAR(info) + p->tex;
    for (n = 0; n < 2; n++) {
        Cmd *c = cmd_new(n << 4);
        int x = two ? at[puff - 1][0] - t->w / 2 : p->x;
        c->pmod = two ? 0x0488 : 0x0088; c->colr = (CAR_VRAM + t->lut) >> 3;
        c->srca = (CAR_VRAM + t->addr) >> 3; c->size = (t->w >> 3 & 63) << 8 | t->h;
        c->xa = 160 + (n ? -x - t->w : x); c->ya = two ? oy + 111 + at[puff - 1][1] : 222 + p->y;
    }
}

/* Smoke at a wheel. A slide has a cloud of its own (model 60): the same pictures at three quarters of the size. */
COLD static void draw_smoke(const CarView *p, const s8 *wheel, int y)
{
    static const s8 at[5][2] = { { 0, 0 }, { -10, 1 }, { -17, 2 }, { -32, 2 }, { -34, 3 } };        /* the middle of the foot */
    const Tex *t;
    int n;
    p += beat % 5; t = (const Tex *)CAR(info) + p->tex;
    for (n = 0; n < 2; n++, wheel += 2) {
        int slide = smoke == 2, x = p->x, w = t->w, up = p->y, h = t->h;
        Cmd *c = cmd_new(n << 4 | slide);
        if (slide) {
            w = w * 3 >> 2; h = h * 3 >> 2;
            x = (at[beat % 5][0] >> two) - w / 2; up = (at[beat % 5][1] >> two) - h + 1;
        }
        c->pmod = two ? 0x0488 : 0x0088; c->colr = (CAR_VRAM + t->lut) >> 3;
        c->srca = (CAR_VRAM + t->addr) >> 3; c->size = (t->w >> 3 & 63) << 8 | t->h;
        c->xa = 160 + (swung >> two) + wheel[0] + (n ? -x - w : x); c->ya = y + wheel[1] + up;
        if (slide) { c->xc = c->xa + w - 1; c->yc = c->ya + h - 1; }
    }
}

SMALL static int draw_spray(const s8 *wheel, int low)
{
    const Sprays *s = SECT(sprays);
    int n, any = 0;
    if (speed < 2000 || link.state) return 0;       /* on a linking road the next stage is already being read over the lists */
    for (n = 0; n < 2; n++, wheel += 2) {
        int k = spray_kind(n), f = beat % (s->kind[k].n | !k), i = s->kind[k].tex + f, x = s->kind[k].at[f][0], y = s->kind[k].at[f][1], w, h, twice;
        const Tex *t = &tex_info[i];
        Cmd *c;
        if (!k || !tex_at[i]) continue;
        any = 1; w = t->w & 0xFFF; h = t->h; twice = t->w >> 12 & 1;
        if (two) { x >>= 1; y >>= 1; if (!twice) { w >>= 1; h >>= 1; } } else { w <<= twice; h <<= twice; }
        c = cmd_new(1 | (n ^ s->kind[k].turned) << 4); c->pmod = two ? 0x0488 : 0x0088; c->colr = (tex_at[i] + t->lut) >> 3;
        c->srca = (tex_at[i] + t->addr) >> 3; c->size = (t->w >> 3 & 63) << 8 | t->h;
        c->xa = 160 + wheel[0] + (n ? -x - w : x); c->ya = (two ? oy + 113 : 225) + low + wheel[1] + y;    /* measured in the arcade */
        c->xc = c->xa + w - 1; c->yc = c->ya + h - 1;
    }
    return any;
}

/* The opening stage's sign for west and east: comes up, stays until the fork and goes down again */
SMALL static void draw_sign(void)
{
    static FAR int up[2];
    const Sprays *s;
    int seg = car_pos >> 15, h;
    const Tex *t;
    Cmd *c;
    if (stage || seg < 454 || link.state >= L_STAGE) { up[who] = 0; return; }
    s = SECT(sprays); t = &tex_info[s->sign];
    for (h = fast ? 1 : 2; h; h--) if (seg <= 592) up[who] += up[who] < 60; else up[who] -= up[who] > 0;     /* a line every 1/60 s */
    if (!up[who] || !tex_at[s->sign]) return;
    h = up[who] - 2 < 57 ? up[who] - 2 : 57;
    if (h < 1) return;
    c = cmd_new(1); c->pmod = two ? 0x0488 : 0x0088; c->colr = (tex_at[s->sign] + t->lut) >> 3;
    c->srca = (tex_at[s->sign] + t->addr) >> 3; c->size = (t->w >> 3 & 63) << 8 | t->h;
    c->xa = 160 - (104 >> two); c->ya = oy + ((222 - up[who]) >> two) + 2;
    c->xc = c->xa + (208 >> two) - 1; c->yc = c->ya + (57 >> two) - 1;
}

/* The player's car: always at the pivot, 160,222, but for some scenes at the party. seated: bit 0 driver, bit 1 the other */
SMALL static void draw_car(int mx, int my, int seated)
{
    int flip = steer > 0, x, y, w, h, big = 0, low = (who ? chosen2 : chosen) == 5 ? 7 : 0, k = height[who] * 5 + car_view(), n;       /* the pink car stands lower than the rest */
    int dy = crash.on ? -crash.height : speed > 8000 && !two ? beat & 1 : 0;
    const CarView *cv = 0;
    const Tex *t = 0;
    const Pose *p = 0;
    const Rider *r;
    const u8 *s = swaying();
    u32 at;
    Cmd *c;
    if (crash.on) { cv = &car_anim[crash.row->anim][crash.frame]; flip = crash.mirror ^ cv->flip; k = cv->tex; }
    else if (s) { flip = *s >> 7; k = *s & 127; k += k < 5 ? 5 * ((CAR_TILT - 176) / 48) : 25; }        /* the start is always level */
    if (!crash.on || k < 5) {
        p = hill(who, car_mem, CAR_VRAM, crash.on || s ? k : k + LATER, &flip, &at);
        x = p->x; y = p->y; w = p->w; h = p->h; big = two;
        if (s && !crash.on) mx += (s8)s[1] - (flip ? -x : x);
    } else {
        t = (const Tex *)CAR(info) + k;
        x = cv->x; y = cv->y; w = t->w & 0xFFF; h = t->h; at = CAR_VRAM + t->addr;
        big = t->w >> 12 & 1;                       /* kept at half size, drawn twice as large */
    }
    swung = mx;
    if (two && clip_now != 111) clip_half();
    c = cmd_new((flip ? 0x10 : 0) | big | two);
    c->pmod = two ? 0x0488 : 0x0088;
    if (p && two) { c->colr = (at + look_of(speed, braking)) >> 3; at += 128; }
    else if (p || t->lut == 0xFFFFFFFF) { c->pmod = 0x00A0; c->colr = 0x0700; }
    else c->colr = (CAR_VRAM + t->lut) >> 3;
    c->srca = at >> 3; c->size = w >> 3 << 8 | h;
    w <<= big; h <<= big;
    c->xa = 160 - w / 2 + (flip ? -x : x) + mx;
    c->ya = 223 + my + y - h + dy;
    c->xc = c->xa + w - 1; c->yc = c->ya + h - 1;
    if (two) {
        c->xa = 160 + (c->xa - 160) / 2; c->xc = 160 + (c->xc - 160) / 2;
        c->ya = oy + VH + (c->ya - 224) / 2; c->yc = oy + VH + (c->yc - 224) / 2;
        at -= 128;
    }
    if (!p) return;
    if (!(crash.on && crash.big)) for (r = p->rider[flip][moment(speed)], n = 0; n < 2; n++, r++) {       /* the two in the car, their hair in the wind. The driver is the second */
        if (!(seated >> (1 - n) & 1)) continue;
        c = cmd_new(0); c->pmod = two ? 0x0488 : 0x0088; c->srca = (at >> 3) + r->at; c->colr = c->srca - 4;
        c->size = r->w >> 3 << 8 | r->h;
        c->xa = 160 + (mx >> two) + r->x; c->ya = (two ? oy + 111 : 222 + my) + r->y + (dy >> two);
    }
    if (crash.on) return;
    if (!draw_spray(p->wheel[flip], low >> two) && smoke) draw_smoke(CAR(crew), p->wheel[flip], (two ? oy + 113 : 225) + (low >> two));
    draw_puff((const CarView *)CAR(crew) + (two ? 0 : 7));
}

/* What the crew do at the party: PARTYn.BIN has a list of pictures for every 30th of a second (convert_party.py). They are
   copied over those of tumbling and of the rivals, which are out of sight by then. */
typedef struct { u32 bytes, to, tex, steps, count[2], title, first; Tex info[]; } Party;      /* first: bytes of the parked car, or of the gesture */
#define TITLE_BYTES (32 + 288 * 46 / 2)
typedef struct { u8 pic, flags; s16 x, y; u16 w, h; } Figure;
#define party ((const Party *)party_mem)
#define throw (two ? (const Party *)CAR(others) : (const Party *)THROW_MEM)             /* the same for the crew beside the car in a crash, and their gesture */
static const u16 *party_step(void)                  /* where the list is, and a sound; 0: not there yet */
{
    int t = state_time - PARTY_WAIT, lost = place > 1;
    if (!finished || t < 0 || party_done < party->bytes) return 0;
    if (t >= (int)party->count[lost]) t = party->count[lost] - 1;
    return (const u16 *)(party_mem + party->steps) + 2 * (t + (lost ? party->count[0] : 0));
}

COLD static int rolling(void)                       /* the scene of one car goes on down the road, half a segment at a time */
{
    const u16 *step = party_step();
    return step && step[1] & 255 ? 16384 : 0;
}

COLD static const u16 *parked(void)                      /* the same, or before the scene the car as it stops, turned, with both of them in it */
{
    const u16 *step = party_step();
    if (step || !finished || crash.on || speed > 9000 || party_done < party->first) return step;
    return (const u16 *)(party_mem + party->steps) + 2 * (party->count[0] + party->count[1]);
}

static int party_over(void) { return finished && state_time > PARTY_WAIT + (int)party->count[place > 1]; }

COLD static int out_of_time(void)                    /* the clock has stopped a player; one who has reached the goal still has their whole scene */
{
    int wait = finished && !party_over();
    if (time_up <= (net.result ? END_WAIT + 160 : 120) || (!two && finished)) return 0;
    if (two) { trade(); wait |= finished && !party_over(); trade(); }
    return !wait;
}

static int all_over(void)                            /* for both players */
{
    int over = party_over();
    if (two) { trade(); over = over && party_over(); trade(); }
    return over;
}

SMALL static void party_frame(void)                       /* copies the pictures, a little per frame, and plays the sounds */
{
    u32 n = party->bytes - party_done;
    const u16 *step = party_step();
    if (step && !party_heard) party_heard = step - 2;
    while (party_heard < step) { party_heard += 2; if (party_heard[1] >> 8 != 255) sound_play(party_heard[1] >> 8); }
    if (!finished || crash.on || act.on || !n) return;
    if (!party_done) {                              /* the parked car at once, and after it the title */
        n = party->first;
        if (!two) { copy32(VDP1_VRAM + CAR_VRAM + party->to + n, (const u8 *)party + party->title, TITLE_BYTES); titled = 1; }
    } else {
        if (state_time < 19) return;
        if (titled == 1 || state_time < 24) { titled = 2; return; }     /* its place is needed now, but it is still on the screen */
        titled = 2;
        if (n > 6144) n = 6144;
    }
    copy32(VDP1_VRAM + CAR_VRAM + party->to + party_done, (const u8 *)party + party->tex + party_done, n);
    party_done += n;
}

/* seat: where the driver and the other one sit, for figures that are meant from there */
COLD static void draw_figures(const Party *p, const u16 *step, u32 done, const s8 *seat)
{
    const u16 *l = (const u16 *)((u32)p + step[0] * 2);
    const Figure *f = (const Figure *)(l + 1);
    int n;
    if (two && clip_now != 111) clip_half();
    for (n = *l; n; n--, f++) {
        const Tex *t = &p->info[f->pic];
        u32 at = CAR_VRAM + p->to;
        const s8 *o = seat + (f->flags & 2);
        Cmd *c;
        if (f->pic == 255) { draw_car(f->x, f->y, f->flags); continue; }
        if (t->addr + (((t->w & 0xFFF) * t->h) >> !(t->w & 0x2000)) > done) continue;         /* still to be copied */
        c = cmd_new(1 | (f->flags & 0x10)); c->pmod = 0x0088; c->colr = (at + t->lut) >> 3;
        if (t->w & 0x2000) { c->pmod = 0x00A0; c->colr = 0x0700; }      /* the car: a byte for each pixel */
        c->srca = (at + t->addr) >> 3; c->size = (t->w >> 3 & 63) << 8 | t->h;
        c->xa = f->x; c->ya = f->y;
        if (seat) { c->xa += 160 + o[0]; c->ya += (two ? 111 : 222) + o[1]; }
        if (two) { c->ya += oy; c->pmod |= 0x400; }
        c->xc = c->xa + f->w - 1; c->yc = c->ya + f->h - 1;
    }
}

/* In a big crash the crew run beside the car, and when they gain a place they turn round. The pictures take the room of the spins
   and of the rivals turning hard, and those are put back afterwards. */
static void act_back(u32 most)
{
    u32 n = act.done < most ? act.done : most;
    act.done -= n;
    copy32(VDP1_VRAM + CAR_VRAM + throw->to + act.done, (const u8 *)KEPT + act.done, n);
    if (!act.done) act.on = A_NO;
}

SMALL static void act_frame(int steps)
{
    static int before;
    u32 n = act.on == A_CRASH ? throw->bytes : throw->first;
    if (crash.on && crash.big && crash.frame < 8) { if (act.on != A_CRASH) act.t = 0; act.on = A_CRASH; n = throw->bytes; }
    else if (crash.on && !crash.big && act.on) { act_back(1 << 20); act.on = A_NO; }
    else if (place < before && !act.on && !crash.on && !finished && tick > 60 && !swaying() && !link.state) { act.on = A_GESTURE; act.t = 0; }
    before = place;
    if (act.on == A_BACK) act_back(6144);
    else if (act.on) {
        if (act.done < n) {
            n -= act.done; if (n > 12288) n = 12288;
            copy32(VDP1_VRAM + CAR_VRAM + throw->to + act.done, (const u8 *)throw + throw->tex + act.done, n); act.done += n;
        }
        act.t += steps;
        if (act.t >= (int)throw->count[act.on == A_GESTURE]) act.on = A_BACK;
    }
}

/* The arcade's 0x1322D and 0x13288: birds in the jungle now and then on five pieces of the road, and a call where the last stage of all starts */
SMALL static void wild_step(int steps)
{
    static const s16 from[] = { 208, 464, 720, 1104, 1328 }, to[] = { 336, 592, 976, 1232, 1408 };
    static int wait, called;
    int i, seg = lead_pos >> 15;
    if (stage != 30) called = 0; else if (!called && !link.state && seg > 16) { called = 1; sound_play(S_ELEPHANTS); }
    if (stage != 3 || link.state) return;
    for (i = 0; i < 5; i++) if (seg >= from[i] && seg < to[i] && (wait -= steps) <= 0) { sound_play(S_JUNGLE); wait = 15 + (car_pos >> 5 & 63); }
}

/* In split screen the pictures are always there. */
static FAR int place_t[2];                              /* since they changed places, up to 31 */
SMALL static void act_half(int steps)
{
    static FAR int before[2];
    if (tick < 2) { place_t[who] = 31; before[who] = place; }
    else if (place != before[who]) place_t[who] = 0; else if (place_t[who] < 31) place_t[who] += steps;
    if (crash.on && crash.big && crash.frame < 8) { if (act.on != A_CRASH) act.t = 0; act.on = A_CRASH; }
    else if (crash.on && !crash.big) act.on = A_NO;
    else if (place < before[who] && !act.on && !crash.on && !finished && tick > 60 && !swaying() && !link.state) { act.on = A_GESTURE; act.t = 0; }
    before[who] = place;
    if (act.on && (act.t += steps) >= (int)throw->count[act.on == A_GESTURE]) act.on = A_NO;
    act.done = throw->bytes;
}

SMALL static void draw_act(void)
{
    int i = act.t + (act.on == A_GESTURE ? throw->count[0] : 0);
    draw_figures(throw, (const u16 *)((u32)throw + throw->steps) + 2 * i, act.done, act.on == A_CRASH ? 0 : ((const Hills *)CAR(tex))->pose[height[who] * 5 + car_view()].seat[steer > 0]);
}

/* The name of the song slides in at the bottom, waits two seconds and slides out, as in the arcade (0x19322). Another one chases it away. */
extern const struct { u16 colours[8][16]; u32 letter[64][8]; struct { s16 x; char text[26]; } line[CHOICES + 1]; } ticker_data;
#define TICKER 0x3700
static FAR struct { int phase, x, v, wait, wide, home; } ticker[2];
static FAR int ticker_on, ticker_tone, sign_here;       /* sign_here: which of the two signs is in the ticker's place, from 1 */

SMALL static void ticker_start(int n)
{
    const char *s = ticker_data.line[n].text;
    volatile u32 *d;
    int i, k;
    if (ticker[ticker_on].phase) ticker[ticker_on].phase = 4;
    ticker_on ^= 1; sign_here = 0;
    for (n = ticker_data.line[n].x, i = 0; s[i]; i++) ;
    ticker[ticker_on].phase = 1; ticker[ticker_on].x = 253; ticker[ticker_on].v = 22; ticker[ticker_on].wait = 60;
    ticker[ticker_on].home = n; ticker[ticker_on].wide = i;
    d = (volatile u32 *)(VDP1_VRAM + TICKER + ticker_on * 0x380 + 32);
    for (k = 0; k < 8; k++) for (i = 0; s[i]; i++) *d++ = s[i] < 64 ? 0 : ticker_data.letter[s[i] - 64][k];
}

SMALL static void ticker_step(int steps)            /* 30 a second */
{
    int i;
    for (; steps > 0; steps--, ticker_tone++) for (i = 0; i < 2; i++) switch (ticker[i].phase) {
        case 1: ticker[i].x -= ticker[i].v--; if (ticker[i].x <= 0) { ticker[i].phase = 2; ticker[i].v = 0; } break;
        case 2: if (--ticker[i].wait <= 0) ticker[i].phase = 3; break;
        case 3: ticker[i].x -= ++ticker[i].v; if (ticker[i].x < -210) ticker[i].phase = 0; break;
        case 4: ticker[i].x -= 40; if (ticker[i].x < -260) ticker[i].phase = 0;
    }
}

/* After a hit that does not throw the crew out, OUCH! or CRASH stands below the car for a second, larger and smaller (0x9AAD).
   The picture shares the room of the song names. */
extern const struct { u16 colours[16]; u32 dot[400]; } sign_data[2];
SMALL static void draw_sign_word(void)
{
    static const u8 half[4] = { 64, 52, 40, 28 };
    int w = half[(30 - crash.sign) >> 1 & 3], foot = 223 - pull;
    Cmd *c;
    if (!crash.sign || crash.big || act.on == A_CRASH || ticker[0].phase || ticker[1].phase) { if (!crash.sign && !foe.crash.sign) sign_here = 0; return; }
    if (sign_here != 1 + crash.loud && (!sign_here || !foe.crash.sign)) { sign_here = 1 + crash.loud; copy32(VDP1_VRAM + TICKER, &sign_data[crash.loud], sizeof sign_data[0]); }
    c = cmd_new(1); c->pmod = two ? 0x0488 : 0x0088; c->colr = TICKER >> 3; c->srca = (TICKER + 32) >> 3; c->size = 10 << 8 | 40;
    if (two) { w >>= 1; foot = 111 - pull / 2; }
    c->xa = 160 - w; c->xc = 160 + w - 1; c->ya = oy + foot - w; c->yc = oy + foot;
}

SMALL static void ticker_draw(void)
{
    int i;
    for (i = 0; i < 2; i++) if (ticker[i].phase) {
        u32 at = TICKER + i * 0x380;
        Cmd *c;
        copy32(VDP1_VRAM + at, ticker_data.colours[ticker_tone >> 1 & 7], 32);
        c = cmd_new(0); c->pmod = 0x0088; c->colr = at >> 3; c->srca = (at + 32) >> 3; c->size = ticker[i].wide << 8 | 8;
        c->xa = ticker[i].home + ticker[i].x; c->ya = two ? 100 : 200;
    }
}

/* While the view flies up to the car before the start, a flag with its number stands on it, always of the same size (0x33A32 in the arcade
   program has its colours). It shares the room of the song names too. */
#define FLAG(n) (TICKER + 0x380 * (n))
SMALL static void flag_load(void)
{
    int n;
    sign_here = 0;
    for (n = 0; n < 2; n++) {
        copy32(VDP1_VRAM + FLAG(n), flag_data.colours[n ? chosen2 : chosen], 32);
        copy32(VDP1_VRAM + FLAG(n) + 32, flag_data.dot[n || (linked && net.guest)], 800);
    }
}
SMALL static void draw_flag(int x, int y, s32 f)    /* the foot of the car, and its size there: 4096 = life size */
{
    Cmd *c = cmd_new(1);
    int size = two ? 26 : 40;
    y -= ((((who ? chosen2 : chosen) == 5 ? 68 : 57) >> two) * f) >> 12;    /* the pink one is taller */
    c->pmod = two ? 0x0488 : 0x0088; c->colr = FLAG(who) >> 3; c->srca = (FLAG(who) + 32) >> 3; c->size = 5 << 8 | 40;
    c->xa = x - 1; c->xc = x + size - 2; c->ya = y - size + 1; c->yc = y;
}

/* Before the start the view flies up to the car from behind: how far it still has to go, measured in the arcade.
   It is also pulled back, and up, from well before every fork until some way behind it. And when the car leans back it stays behind,
   so that the car gets smaller, and comes nearer when it is braked hard (0xA667). */
#define PULL 42                                     /* ticks */
static s32 view_back(void)
{
    int m = FLIGHT10;
    return m > 0 ? m * 448 : (PULL10 * 19 << 8) / PULL - squat * 256;
}
static s32 view_tilt(void)                          /* and how much steeper it looks down, 4096 to the circle: at first from high above */
{
    int m = FLIGHT10;
    return m <= 0 ? PULL10 * 124 / (5 * PULL) + squat : m < 140 ? m * 9 / 20 : 23 + m * 17 / 60;
}

COLD static void pull_step(void)                   /* once per tick and player */
{
    int seg = car_pos >> 15;
    if (!FORKS || demo_on || go_wait || finished) pull = 0;
    else if (link.state ? seg < road_end + 62 : seg > road_end - 165) pull += pull < PULL;
    else pull -= pull > 0;
}

/* The car was drawn as from close by, from command I on: make it as small as it is where it stands. */
COLD static void draw_shrunk(int i)
{
    s32 x0, y0, f = spot(0, car_pos >> 8, car_x, &x0, &y0) << two, foot = two ? oy + 111 : 222;
    y0 += oy;
    for (; i < ncmd; i++) {
        Cmd *c = &cmds[i];
        if ((c->ctrl & 15) > 1) continue;
        if (!(c->ctrl & 15)) { c->ctrl |= 1; c->xc = c->xa + (c->size >> 8) * 8 - 1; c->yc = c->ya + (c->size & 255) - 1; }
        c->xa = x0 + (((c->xa - 160) * f) >> 12); c->xc = x0 + (((c->xc - 160) * f) >> 12);
        c->ya = y0 + (((c->ya - foot) * f) >> 12); c->yc = y0 + (((c->yc - foot) * f) >> 12);
    }
    if (FLIGHT10 > 0) draw_flag(x0, y0, f);
}

/* After the fork an arrow below the car shows which way was taken; it slides out as the view comes back. */
extern const u16 arrow_data[];                      /* 72 x 40 pixels, three tables of 16 colours */
SMALL static void draw_arrow(void)
{
    static const u8 light[8] = { 0, 1, 1, 0, 2, 0, 1, 2 };
    int foot = 209 + 3 * (PULL - pull);
    Cmd *c;
    if (!link.state || !pull || foot > 262) return;
    if (pull < PULL && car_pos >> 15 < road_end + 62) foot = 209;
    c = cmd_new(link.right ? 1 : 0x11); c->pmod = two ? 0x0488 : 0x0088;
    c->colr = (ARROW + 1440 + 32 * light[beat >> 1 & 7]) >> 3; c->srca = ARROW >> 3; c->size = 9 << 8 | 40;
    c->xa = 160 - (36 >> two); c->xc = c->xa + (72 >> two) - 1;
    c->ya = oy + ((foot - 39) >> two); c->yc = c->ya + (40 >> two) - 1;
}

/* After a checkpoint a little car carries the lap time through the sky, as in the arcade: it comes from the right, stands and
   flashes for nine seconds, and goes on to the left. The lap clock stands for six seconds, then it shows the new lap.
   With two players both cars come, the first one above with its time and the other one below with how far BEHIND it was. Each player sees them
   from when they pass, so the first one sees the other's when that comes, and all go together after four seconds, or four and a half. */
extern const struct { struct { u16 colours[16]; u32 dot[60]; } of[CARS_ALL]; u32 number[2][12]; u16 red[16]; u32 letter[12][8]; u16 white[16]; u32 behind[84]; } lap_data;
#define BEHIND_AT 0x2D80                            /* the sprite list ends before it with two players, see cmd_new() */
#define LAP_TIME(n) (0x3500 + 224 * (n))
#define LAP_RED 0x36C0
#define LAP_CAR(n) (0x3E00 + 240 * (n))
#define LAP_PAINT(n) ((n) ? 0x3FE0 : 0x36E0)
static FAR struct { int t, from, time, stage; } lap[2];     /* t: 30 a second since the checkpoint, 0: none */

SMALL static void lap_load(void)                    /* before a race */
{
    int n, i;
    fill32((u32)&cross, 0, sizeof cross);
    for (n = 0; n < 2; n++) {
        int kind = !n ? chosen : linked ? net.look : chosen2;
        volatile u32 *d = (volatile u32 *)(VDP1_VRAM + LAP_CAR(n));
        lap[n].t = lap[n].from = 0; lap[n].stage = -1;
        copy32(VDP1_VRAM + LAP_PAINT(n), lap_data.of[kind].colours, 32);
        for (i = 0; i < 60; i++) {
            u32 v = lap_data.of[kind].dot[i], m = 0, w = i % 5 == 2 ? lap_data.number[n ^ (linked && net.guest)][i / 5] : 0;
            int k;
            for (k = 0; k < 32; k += 4) if (w >> k & 15) m |= 15u << k;
            *d++ = (v & ~m) | w;
        }
    }
    copy32(VDP1_VRAM + LAP_RED, lap_data.red, 32);
    if (cmd_spare) copy32(VDP1_VRAM + BEHIND_AT, lap_data.white, 32 + 336);
}

COLD static void put_time(char *p, u32 ticks);
SMALL static void lap_write(int row, u32 ticks)
{
    volatile u32 *d = (volatile u32 *)(VDP1_VRAM + LAP_TIME(row));
    char b[12];
    int i, k;
    put_time(b, ticks);
    if (row && b[0] == '0') { b[0] = b[1] = ' '; if (b[2] == '0') b[2] = ' '; }
    for (k = 0; k < 8; k++) for (i = 0; i < 7; i++) *d++ = b[i] == ' ' ? 0 : lap_data.letter[b[i] == '\'' ? 10 : b[i] == '"' ? 11 : b[i] - '0'][k];
}

SMALL static void lap_passed(int p, int at)
{
    int k = cross.n[p]++ & 7, other = cross.n[p ^ 1] >= cross.n[p], gap;
    cross.at[p][k] = at;
    if (!other) cross.first = p;
    else {
        gap = at - cross.at[p ^ 1][k];
        if (gap < 0 || (!gap && linked && p != net.guest)) { cross.first = p; gap = -gap; }      /* the cable was slower than both cars */
        lap_write(1, gap);
    }
    p = cross.first; lap_write(0, cross.at[p][k] - (cross.n[p] > 1 ? cross.at[p][(k - 1) & 7] : 0));
}

SMALL static void lap_step(int steps)
{
    int n;
    for (n = 0; n <= two; n++) {
        s32 at = n ? foe.car_pos : car_pos;
        if (lap[n].t && (lap[n].t += steps) > 304) lap[n].t = 0;
        if (!LAST && lap[n].stage != stage && at >> 15 >= road_end + 2 && link.state) {
            lap[n].stage = stage; lap[n].time = tick - lap[n].from; lap[n].from = tick; lap[n].t = 1;
            lap_passed(n, tick);
        }
    }
    if (linked && net.running && net.in.cross != CROSSED(1)) lap_passed(1, net.in.cross);
}

SMALL static void lap_draw(void)
{
    int t = lap[who].t, both = two || linked, me = linked ? 0 : who, late = both && cross.first != me, stay = !both ? 288 : late ? 138 : 122, row, at = LAP_RED;
    Cmd *c;
    if (!t || (t > 15 && t < stay && t % 12 > 8)) return;
    for (row = 0; row <= both; row++, at = BEHIND_AT) {
        int p = cross.first ^ row, x = 336 - 16 * (p == me ? t : row ? tick - CROSSED(p) : 99), y = (two ? oy + 31 : 60) + 16 * row;
        if (row && cross.n[p] != cross.n[p ^ 1]) return;        /* it is not here yet */
        if (x < 96) x = 96;
        if (t >= stay) x -= 16 * (t - stay);
        if (x < -90) return;
        c = cmd_new(0); c->pmod = 0x0088; c->colr = LAP_PAINT(p) >> 3; c->srca = LAP_CAR(p) >> 3; c->size = 5 << 8 | 12;
        c->xa = x - 20; c->ya = y;
        c = cmd_new(0); c->pmod = 0x0088; c->colr = at >> 3; c->srca = LAP_TIME(row) >> 3; c->size = 7 << 8 | 8;
        c->xa = x + 96; c->ya = y + 4 - (two && 1);
        if (row) { c = cmd_new(0); c->pmod = 0x0088; c->colr = at >> 3; c->srca = (at + 32) >> 3; c->size = 7 << 8 | 12; c->xa = x + 153; c->ya = y + 1; }
    }
}

/* 1st or 2nd at the bottom left of each half. When the lead changes it comes twice as large, three times, and then shrinks (0.2 s apart,
   as recorded in the arcade). Its pictures come with every PAIRnn.BIN. */
#define PLACES 1600
#define PLACES_AT ((CAR_VRAM < foe.vram ? CAR_VRAM : foe.vram) - PLACES)
COLD static void draw_place(void)
{
    int n, w = 40, at = PLACES_AT;
    if (go_wait || finished) return;
    n = place_t[who];
    if (n < 24) w = n & 4 ? 0 : 80; else if (n < 31) w = 75 - 5 * (n - 24);
    for (n = 0; n < 2; n++) if (n || w) {           /* the number, then the stroke and the other 2 */
        int from = at + (n ? 1152 : place == 1 ? 0 : 576), x = n ? 26 : 28 - 20 + (w - 40) * 2 / 5 - (w - 40) / 2, h = n ? 26 : w * 27 / 40;
        Cmd *c = cmd_new(1);
        c->pmod = 0x0488; c->colr = from >> 3; c->srca = (from + 32) >> 3; c->size = n ? 4 << 8 | 26 : 5 << 8 | 27;
        c->xa = x; c->xc = x + (n ? 32 : w) - 1; c->yc = oy + 107; c->ya = c->yc - h + 1;
    }
}

COLD static void draw_lights(void);
static int again;                                   /* this step of the game has been drawn before, half a step earlier */
static void draw_frame(View *v)
{
    s32 eye = car_pos - view_back();
    u32 (*tab)[2] = v->line;
    const u16 *step;
    int seg = eye >> 15, q = eye & 0x7FFF, k, vh = VH, top = vh, i;
    const Road *r = &road_data[seg];
    s32 yaw = lerp(r[0].yaw, r[0].yaw + ((s16)((r[1].yaw - r[0].yaw) << 4) >> 4), q);
    u32 vyaw16 = r[0].vyaw + (s32)(((s16)(r[1].vyaw - r[0].vyaw) * q) >> 15);
    s32 base = CAR_TILT + view_tilt(), vpit = lerp(r[0].vpitch, r[1].vpitch, q) / 16 + (base < 192 ? 192 : base > 512 ? 512 : base), vyaw = (vyaw16 + 8) >> 4;
    height[who] = height_of(car_pos >> 15, vpit);
    s32 sy = SIN(vyaw), cy = COS(vyaw), sp = SIN(vpit), cp = COS(vpit);
    /* camera: 192 units behind the car, 1/16 unit precision */
    s32 cx = lerp(r[0].x << 4, r[1].x << 4, q) + ((car_x * COS(yaw)) >> 10) - (s32)(((s64)sy * cp * 192) >> 24);
    s32 cz = lerp(r[0].z << 4, r[1].z << 4, q) - ((car_x * SIN(yaw)) >> 10) - (s32)(((s64)cy * cp * 192) >> 24);
    s32 cyy = lerp(r[0].y << 4, r[1].y << 4, q) + ((192 * sp) >> 10);
    cam.x = cx; cam.y = cyy; cam.z = cz; cam.sy = sy; cam.cy = cy; cam.sp = sp; cam.cp = cp;
    int first = seg - 2 < 0 ? 0 : seg - 2, py = 0, px = 0, pw = 0, have = 0, bottom = vh, near = -1, far = -1;
    const int far_segs = two ? 72 : VIEW_SEGS;      /* what is farther is less than a point high on half a screen */
    Vehicle *there[MAXVEH];
    int cars = 0;
    int own_act = act.on == A_CRASH || (act.on == A_GESTURE && !crash.on && act.done >= throw->first);

    tab += oy;
    for (i = 0; i < vh; i++) { tab[i][0] = 0; tab[i][1] = 0; }

    for (k = far_segs; k < VIEW_SEGS; k++) pt[k].f = 0;
    for (k = 0; k < far_segs; k++) {
        const Road *p = &road_data[first + k];
        s32 dx = (p->x << 4) - cx, dy = (p->y << 4) - cyy, dz = (p->z << 4) - cz;
        s32 d = ((s64)dx * sy + (s64)dz * cy) >> 14, x = ((s64)dx * cy - (s64)dz * sy) >> 14;
        s32 z = ((s64)d * cp - (s64)dy * sp) >> 14, Y = ((s64)dy * cp + (s64)d * sp) >> 14;
        s32 f, sx, scy, sw;
        pt[k].half = p->half; pt[k].clip = vh - 1;
        if (z < 100 << 4) { pt[k].f = 0; continue; }
        f = (786432 << (4 - two)) / z;                      /* 4096 = life size, at the car */
        sx = ((s64)x * f) >> 12; scy = ((222 >> two) << 4) - (s32)(((s64)Y * f) >> 12); sw = (p->half * f) >> 5;
        pt[k].f = f; pt[k].x = sx >> 4; pt[k].y = scy >> 4;
        if (have && scy < py) {
            int y0 = (py + 15) >> 4, y1 = (scy + 15) >> 4, l, kind = segset[first + k - 1], m;
            if (near < 0) near = far = kind;        /* like the arcade, the nearest road decides for the whole view */
            m = ((first + k - 1) & 2) ? 256 : 0;
            if (y0 > top) y0 = top;
            if (y1 < 0) y1 = 0;
            if (y0 > y1) {
                s32 span = py - scy, stepx = ((sx - px) << 12) / span, stepw = ((sw - pw) << 8) / span;
                s32 ex = (px << 8) + (stepx >> 4) * (py - ((y0 - 1) << 4)), ew = pw + ((stepw * (py - ((y0 - 1) << 4))) >> 8);
                stepw >>= 4;
                for (l = y0 - 1; l >= y1; l--) {
                    s32 row = ew >> 8;
                    tab[l][0] = ((352 - (ex >> 12)) & 2047) << 16;
                    tab[l][1] = ((row > 255 ? 255 : row < 1 ? 1 : row) + m) << 16;
                    ex += stepx; ew += stepw;
                }
                top = y1;
            }
        }
        if (!have) bottom = (scy + 15) >> 4;
        pt[k].clip = pt[k].y <= top + 1 ? vh - 1 : top;    /* lower than the crest in front: hide its foot */
        py = scy; px = sx; pw = sw; have = 1;
    }
    /* nearest strip of road, closer than the first projected point: carry the edges on */
    if (bottom > top + 9)
        for (i = bottom < 0 ? 0 : bottom; i < vh; i++) {
            s32 d = i - bottom + 1, a = tab[bottom - 1][0] >> 16, w = (tab[bottom - 1][1] >> 16) & 255;
            s32 da = (s32)((a - (s32)(tab[bottom - 9][0] >> 16)) << 21) >> 21, dw = w - (s32)((tab[bottom - 9][1] >> 16) & 255);
            w += dw * d / 8;
            tab[i][0] = ((a + da * d / 8) & 2047) << 16;
            tab[i][1] = ((w > 255 ? 255 : w < 1 ? 1 : w) + ((tab[bottom - 1][1] >> 16) & 768)) << 16;
        }
    /* While the background is being exchanged it turns four times as fast, so that each half gets out of sight. */
    if (!swap_now) spinning = 0;
    else if (spinning == 0) spinning = 1;
    else if (spinning == 1 && swap_now == swap_count - 1 && (u16)(vyaw16 + 256) < 512) spinning = 2;
    v->bg_x = 864 + (spinning == 1 ? (s32)((s16)vyaw16 >> 4) : (s32)(vyaw16 >> 6));
    v->bg_y = vpit > 340 ? 104 + (vpit - 232) * 93 / 256 + (vpit > 390 ? (vpit - 390) * PULL10 / (80 * PULL) : 0) : 189 * sp / cp + 34;      /* the arcade's own scroll, logged */
    if (v->bg_y < 0) v->bg_y = 0;
    if (v->bg_y > 310) v->bg_y = 310;
    if (!who) { v->near = near < 0 ? 0 : near; v->far = near < 0 ? 0 : far; }
    else v->far = near < 0 ? 0 : near;              /* the lower half of the road plane is for the lower view */
    if (two) {
    v->bg_y = 128 + v->bg_y / 2;
    for (i = 0; i < VH; i++) { v->back[oy + i][0] = (v->bg_x & 1023) << 16; v->back[oy + i][1] = (v->bg_y + i) << 16; }
    if (who) for (i = 0; i < vh; i++) tab[i][1] += 512 << 16;
    clip_now = -1;
    }
    if (!who) { clear_off(); list_begin(); }
    if (stage == 26) draw_lights();
    if (!swap_now && link.state != L_STAGE && (!turn.t || turn.done)) draw_marks(vyaw16 >> 6, v->bg_y, top);     /* they belong to the first background */
    for (i = 0; i < MAXVEH; i++) if (veh[i].on) { veh[i].seen = (veh[i].seen & ~DRAWN) | all_seen; there[cars++] = &veh[i]; }
    shown[who] = all_seen;
    for (k = far_segs - 1; k >= 0; k--) {
        int s = first + k, j;
        if (pt[k].f && pt[k].f <= 0x1200 >> two && (link.state >= L_STAGE || two || s < (int)head->nseg))    /* the old stage's list ends there, while its pictures wait */
            for (j = obj_index[s + 1] - 1; j >= obj_index[s]; j--) if (HERE(        /* of two in one place the first is in front: the lights on a tree */&obj_data[j])) draw_object(&obj_data[j], k);
        for (j = 0; j < nmovers; j++) if (mv[j].t >= 0 && mv[j].pos >> 7 == s) draw_mover(j, k);
        for (j = 0; j < cars; j++) if (there[j]->seg == s) draw_vehicle(there[j], k);
        if (!finished || seg < road_end + 330) for (j = 0; j < RIVALS; j++) if (cars_shown && rival[j].pos >> 15 == s) draw_rival(j, k);
        if (two && foe.car_pos >> 15 == s) draw_foe(k);
        if (eye != car_pos && s == car_pos >> 15) {     /* some of the traffic is in front of it */
            i = ncmd;
            if (own_act) draw_act(); else draw_car(0, 0, 3);
            draw_shrunk(i);
        }
    }
    clear_off();
    if (titled == 1) {                              /* 288 by 46 */
        Cmd *c = cmd_new(0);
        c->pmod = 0x0088; c->colr = (CAR_VRAM + party->to + party->first) >> 3; c->srca = (CAR_VRAM + party->to + party->first + 32) >> 3;
        c->size = 36 << 8 | 46; c->xa = 16; c->ya = 99;
    }
    if (eye != car_pos) draw_arrow();
    else if (own_act) draw_act();
    else if ((step = parked())) draw_figures(party, step, party_done, 0);
    else draw_car(0, 0, 3);
    draw_sign();
    lap_draw(); draw_sign_word();
    if (two) draw_place();
    if (!who) ticker_draw();
    if (!two || who) cmd_new(0x8000);
}

/* The northern lights (0x12A20): two halves come in from the left and stay. Each runs through six pictures and back, twice,
   before it goes on to the next set. Work RAM holds the pictures; three slots in VDP1 memory take turns. */
#define LIGHTS_AT (1040 - VIEW_SEGS)
static FAR struct { int t, pic[2], slot[2], spare, wait; } lights;

COLD static void draw_lights(void)
{
    const Load *l = load_data + head->nload - 24;
    int half, k;
    if (link.state || (lead_pos >> 15) < LIGHTS_AT) { lights.t = lights.wait = 0; lights.pic[0] = lights.pic[1] = -1; lights.slot[0] = 0; lights.slot[1] = 1; lights.spare = 2; return; }
    if (!who && !again) lights.t += 2;
    if (lights.wait && !again) lights.wait--;
    k = lights.t / 80; half = lights.t / 8 % 10; if (half > 5) half = 10 - half;
    {
        int want[2] = { (k >> 1 & 3) * 6 + half, ((((k + 1) >> 1) + 1) & 3) * 6 + half };      /* right, left */
        for (half = 0; half < 2; half++) {
            const Load *p = l + want[half];
            const Tex *t = &tex_info[p->tex];
            u32 at = tex_at[p->tex];
            int x = lights.t * 8 < 320 ? lights.t * 8 - 160 : 160, y = 64, w, h;
            if (!two) {
                if (want[half] != lights.pic[half] && !lights.wait) {
                    copy32(VDP1_VRAM + p->dst + lights.spare * 5504, (const u8 *)TEX_MEM + p->src, p->size);
                    k = lights.slot[half]; lights.slot[half] = lights.spare; lights.spare = k; lights.pic[half] = want[half]; lights.wait = 2;
                }
                if (lights.pic[half] < 0) continue;
                p = l + lights.pic[half]; t = &tex_info[p->tex]; at = p->dst + lights.slot[half] * 5504;
            } else { x = 80 + x / 2; y = 32; }
            if (!at) continue;
            w = (t->w & 0xFFF) << (t->w >> 12 & 1) >> two; h = t->h << (t->w >> 12 & 1) >> two;
            draw_sprite(half ? x - w + 1 : x, y - h + 1, w, h, VH - 1, half << 4, at, t);
        }
    }
}

static void draw_both(View *v)
{
    who = 0; oy = 0;
    draw_frame(v);
    if (two) { trade(); oy = 112; draw_frame(v); trade(); oy = 0; }
}


/* The game counts 30 steps a second, but there are 60 pictures: every other one shows everything halfway between the last step and
   the one before. With 50 (or 25) pictures it is another part of the way each time. keep_places() remembers where all was before a step.
   halfway(1) moves it back by BEHIND tenths of a step, halfway(0) puts it where it belongs. What has moved too far was not driving, but put
   somewhere else, and stays there. */
#define WAS places[0]                               /* places[1]: the true ones, while halfway(1) is in force */
static FAR struct { s32 pos[2], x[2], squat[2], height[2], veh[MAXVEH], rival[RIVALS][2], mv[MAXMOVE][3]; } places[2];

COLD static void places_moved(int by)                    /* the road is counted from another place: segments */
{
    int i;
    WAS.pos[0] -= by << 15; WAS.pos[1] -= by << 15;
    for (i = 0; i < MAXVEH; i++) WAS.veh[i] -= by << 7;
    for (i = 0; i < RIVALS; i++) WAS.rival[i][0] -= by << 15;
    for (i = 0; i < MAXMOVE; i++) WAS.mv[i][0] -= by << 7;
}

COLD static void keep_places(void)
{
    int i;
    all_seen = rest ? 0 : 255;
    WAS.pos[0] = car_pos; WAS.pos[1] = foe.car_pos; WAS.x[0] = car_x; WAS.x[1] = foe.car_x; WAS.squat[0] = squat; WAS.squat[1] = foe.squat; WAS.height[0] = crash.height; WAS.height[1] = foe.crash.height;
    pull_was = pull; foe_pull_was = foe.pull; go_was = go_wait;
    for (i = 0; i < MAXVEH; i++) WAS.veh[i] = veh[i].on ? (veh[i].seg << 7) + veh[i].frac : -1 << 24;
    if (cars_shown) for (i = 0; i < RIVALS; i++) { WAS.rival[i][0] = rival[i].pos; WAS.rival[i][1] = rival[i].x; }
    for (i = 0; i < nmovers; i++) { WAS.mv[i][0] = mv[i].pos; WAS.mv[i][1] = mv[i].x; WAS.mv[i][2] = mv[i].y; }
}

static void halve(s32 *now, const s32 *old, s32 far)
{
    s32 a = *now, *keep = (s32 *)old + sizeof WAS / 4;
    if (halving) { s32 d = a - *old; *keep = a; if (d < far && d > -far) *now = a - (behind == STEP / 2 ? d >> 1 : d * behind / STEP); } else *now = *keep;
}

COLD static void halfway(int on)
{
    int i;
    if (!behind) return;
    halving = on;
    halve(&car_pos, &WAS.pos[0], 4 << 15); halve(&car_x, &WAS.x[0], 100);
    halve(&squat, &WAS.squat[0], 100); halve(&crash.height, &WAS.height[0], 200);
    if (two) { halve(&foe.squat, &WAS.squat[1], 100); halve(&foe.crash.height, &WAS.height[1], 200); halve(&foe.car_pos, &WAS.pos[1], 4 << 15); halve(&foe.car_x, &WAS.x[1], 100); }
    for (i = 0; i < MAXVEH; i++) if (veh[i].on) {
        s32 p = (veh[i].seg << 7) + veh[i].frac;
        halve(&p, &WAS.veh[i], 4 << 7); veh[i].seg = p >> 7; veh[i].frac = p & 127;
    }
    if (cars_shown) for (i = 0; i < RIVALS; i++) { halve(&rival[i].pos, &WAS.rival[i][0], 4 << 15); halve(&rival[i].x, &WAS.rival[i][1], 100); }
    for (i = 0; i < nmovers; i++) if (mv[i].t > 0) { halve(&mv[i].pos, &WAS.mv[i][0], 4 << 7); halve(&mv[i].x, &WAS.mv[i][1], 1000); halve(&mv[i].y, &WAS.mv[i][2], 1000); }
}

/* Engine, tyres and the sounds that belong to a place on the road; once per drawn frame. */
static const char *const song[] = { "MAGICAL SOUND SHOWER", "PASSING BREEZE", "SPLASH WAVE", "PICTURE THE RIVERS",
    "BLOW YOUR COOL", "LOOKING FOR THE RAINBOW", "SPEED KING", "ADVENTURE", "SONIC CONTROL", "LAST WAVE", "JINGLE BELL", "MEGA RADIO STATION",
    "MEGA DRIVER", "TRAVEL SEAWARD", "DREAM FLYING", "MEGA DRIVE TITLE", "MEGA DRIVE CAR SELECT", "MEGA DRIVE MODE SELECT",
    "MEGA DRIVE FINISH", "MEGA DRIVE STAFF ROLL" };
enum { T_NONE = -1, T_BEGIN = 38, T_GOAL, T_PICK = SONGS, T_LINE_UP, T_MAP };     /* BEGINNER START, the arcade's DREAM FLYING, and the pieces after the songs */
#define OFF 255

/* The computer's cars: the nearest of the first four and the nearest of the rest are heard, from the side they are on. */
COLD static void sound_rivals(void)
{
    static const u8 engine[CARS_ALL] = { 0, 2, 5, 4, 3, 3, 6, 1, 0 };     /* of each car, arcade table 0x12026 */
    int n, i;
    for (n = 0; n < 2; n++) {
        const Rival *r = 0;
        s32 near = 28 << 15, d, x;
        int step, pan;
        for (i = n * 4; i < n * 4 + 4 && i < RIVALS; i++) {
            d = rival[i].pos - car_pos; if (d < 0) d = -d;
            if (d < near) { near = d; r = &rival[i]; }
        }
        if (!r || !cars_shown || r->speed < 3000 || finished) { sound_other(n, 0, 1024, OFF, 0); continue; }
        i = r - rival;
        step = 700 + r->speed / 10000 * 40 + r->speed % 10000 * 3 / 100;
        d = (r->speed - speed) / 256; if (d > 60) d = 60; if (d < -60) d = -60;     /* lower once it is going away */
        step += r->pos > car_pos ? -d : d;
        x = (r->x - car_x) >> 5; pan = x < 0 ? -x : x; if (pan > 5) pan = 5;
        sound_other(n, engine[linked ? net.look : i < chosen ? i : i + 1], step, 10 + (near >> 13), x < 0 ? 0x10 | pan : pan);
    }
}

SMALL static void sound_step(void)
{
    /* split screen: each player to one side, the second on voices of their own */
    /* pitch of the strongest note in the yellow car's arcade engine at every 32nd step of its rev counter, in 1/8 Hz */
    static const u16 revs[9] = { 586, 762, 1056, 1238, 1446, 1696, 1974, 2256, 2498 };
    int r = rpm < 0x800 ? 8 : rpm > 0xF800 ? 0xF8 : rpm >> 8, hz = revs[r >> 5] + (((revs[(r >> 5) + 1] - revs[r >> 5]) * (r & 31)) >> 5);
    int mix = r < 80 ? 0 : r > 176 ? 96 : r - 80, side = car_x < 0 ? -car_x : car_x, moving = speed > 12000 && !crash.on;
    int idle = r < 80 ? (80 - r) / 6 : 0;
    sound_voices(who ? 18 : 0, !two ? 0 : who ? 0x04 : 0x14);
    /* two recordings, one of low revs and one of high, faded across each other */
    sound_loop(S_ENGINE, hz * 1024 / 1142, mix == 96 ? OFF : mix < 48 ? idle + mix / 8 : 6 + (mix - 48));
    sound_loop(S_ENGINE2, hz * 1024 / 1818, mix == 0 ? OFF : mix > 48 ? (96 - mix) / 8 : 6 + (48 - mix));
    sound_loop(S_BRAKE, 1024, !finished && (moving && braking ? 1 : spin > 1 && speed > 0 && !crash.on ? 1 : 0) ? 8 : OFF);
    sound_loop(S_SLIDE, 1024, moving && sliding() ? 8 : OFF);
    sound_loop(S_DIRT, 1024, moving && (crash.bump || side > road_data[car_pos >> 15].half - 24) ? 6 : OFF);
    last_speed = speed;
#ifdef RIVONLY                                      /* test: hear only the others */
    sound_voices(0, 0); for (r = 0; r < 5; r++) sound_loop(r, 1024, OFF);
#endif
    if (!who) sound_rivals();
}

static const char *const rank[] = { "1ST PLACE", "2ND PLACE", "3RD PLACE", "4TH PLACE", "5TH PLACE", "6TH PLACE", "7TH PLACE", "8TH PLACE" };

/* Split screen: the clock and the stage are shared, the rest is shown in each player's half. */
/* Rev counter, speed and gear plate, 9 by 5 characters */
SMALL static void hud_gauge(int row)
{
    static FAR u32 g[45];
    int n = speed / 138, i, k;
    for (i = 0; i < 45; i++) g[i] = HUD_BLANK;
    hud_pic(g, 9, H_REVS + (finished && !speed ? 0 : rpm > 0xFFFF ? 16 : rpm < 0 ? 0 : (rpm + 0x800) >> 12));
    i = gears->count - 1;                       /* plates for 2 to 6 gears */
    hud_pic(g + 28, 9, gear ? H_GEARS + i * (i - 1) / 2 - 1 + gear - 1 : H_AUTO);
    for (i = 5, k = 0; i > 2 && (n || !k); i--, k++, n /= 10) hud_pic(g + 9 + i, 9, H_SPEED + n % 10);
    hud_pic(g + 15, 9, H_KMH);
    for (i = 0; i < 5; i++) copy32((u32)HUD_AT(30, row + i), g + 9 * i, 36);
}


static int clock_tens;                                  /* the digit now on the screen, 10: none, or it is turning */
/* One step of 1/30 s. A digit that changes turns round as in the arcade: 18, 12 and 6 dots wide, gone, and the new one the same way back. */
SMALL static void hud_clock(int y, int t, int n)
{
    int i, j;
    for (i = 0; i < 2; i++) {
        int want = i ? t % 10 + 1 : t > 9 ? t / 10 + 1 : 0, k = dial[n][i].turn, at = dial[n][i].shown;
        if (!k && want == at) continue;
        k = k ? (k + 1) & 7 : at ? 1 : 4;
        if (k == 4) at = want;
        dial[n][i].turn = k; dial[n][i].shown = at;
        if (!i) clock_tens = k || !at ? 10 : at - 1;
        if (k == 4) at = 0;
        if (k > 4) k = 8 - k;
        for (j = 0; j < 9; j++) HUD_AT(17 + 3 * i, y + j / 3)[j % 3] = at ? (u32)(hud_head + 4)[16 * 4] << 16 | (CLOCK_CHR / 32 + 9 * (at - 1 + 10 * i + 20 * k) + j) : HUD_BLANK;
    }
}

SMALL static void hud_forks(int y)
{
    const char *n = course[(int)course[stage].right].name;
    int l = 0;
    if (TOUR) { hud_print(2, y, "NEXT:"); hud_print(8, y, course[(int)course[stage].after].name); return; }
    while (n[l]) l++;
    hud_print(2, y, "<"); hud_print(4, y, course[(int)course[stage].left].name);
    hud_print(36 - l, y, n); hud_print(37, y, ">");
}

/* YOU'RE IN CAR NUMBER 1 or 2: its tiles lie in rows of the text layer that are below the screen, its colours are READY's until then */
/* WORDS.BIN (convert_number.py) lies in the video memory behind the clock's digits, with its tiles; each cell counts them from the start of the file, 0: empty.
   It also has WINNER 1ST and LOSER 2ND, for the end of a race over the cable. */
#define WORDS_AT 0x78000
#define WORD ((const struct { u16 colours[CARS_ALL][16], result[2][16], number[2][6][30], end[2][19][28]; } *)(VDP2_VRAM + WORDS_AT))
SMALL static void words_show(volatile u32 *d, const u16 *cell, int w, int h, const u16 *colour, int n)     /* colour 0: takes it away */
{
    int bank = (hud_head + 4)[16 + 16 * n], i;       /* the colours of READY, or of GO; hud_colours brings them back */
    if (colour) for (i = 1; i < 16; i++) R16(VDP2_CRAM + (bank * 16 + i) * 2) = colour[i];
    for (; h--; d += 64) for (i = 0; i < w; i++, cell++) if (*cell) d[i] = colour ? (u32)bank << 16 | (WORDS_AT / 32 + *cell) : HUD_BLANK;
}
SMALL static void number_show(int x, int y, int n)
{
    words_show(HUD_AT(x, y), WORD->number[n][0], 30, 6, WORD->colours[n && !linked ? chosen2 : chosen], n);
}

/* When the time is up for both consoles, as in the arcade: the place stands, the word above it comes and goes, 2/3 of a second each */
SMALL static void end_show(void)
{
    int n = net.result - 1, t = time_up - END_WAIT;
    if (t < 0) return;
    words_show(HUD_AT(6, 15), WORD->end[n][8], 28, 11, WORD->result[n], 1);
    words_show(HUD_AT(6, 7), WORD->end[n][0], 28, 8, t % 40 < 20 ? WORD->result[n] : 0, 1);
}

COLD static void hud_stage(int y, int at)
{
    char b[11] = "00 OF 31  ";                      /* ten letters: the clock's edge is in the next cell */
    char n[11] = " 0        ";
    int depth = course[at].depth, i;
    b[0] += course[at].at / 10; b[1] += course[at].at % 10; n[1] += depth;
    ink(7, y, TOUR || (depth && depth < 5) ? INK_ORANGE : depth ? INK_RED : INK_YELLOW, TOUR ? b : !depth ? "PRE-STAGE " : depth < 5 ? n : "FINAL STAG");
    if (!TOUR && depth >= 5) for (i = 0; i < 2; i++) *HUD_AT(17, y + i) = (u32)(hud_head + 4)[0] << 16 | (E_CHR / 32 + 2 * clock_tens + i);
}

SMALL static const char *keys_of(int song)          /* beside the start lights, for the controller that is plugged in */
{
    int k = analog[who].kind;
    if (song) return k == K_3D ? "UP: OTHER SONG" : k ? "A, X: OTHER SONG" : swapped[who] ? "Y, Z: OTHER SONG" : "L, R: OTHER SONG";
    return k == K_3D ? "R: GO  L: STOP" : k ? "C: GO  Z: STOP" : "A: GO  B: STOP";
}

/* Laid out like the whole screen in the arcade. t: the clock */
SMALL static void hud_half(int t)
{
    static FAR const char *shown[2];
    static const char blank[] = "                                     ", ready[] = "R", go[] = "G", number[] = "N";
    int y = who ? 14 : 0, at = link.state ? link.next : stage, i;
    const char *say = finished && !party_step() ? winner == who + 1 ? "   YOU WIN !" : "   YOU LOSE" : finished ? 0 :
        time_up ? "  GAME  OVER" : extended ? " EXTEND TIME " : go_wait > 30 ? number : go_wait ? ready : go_shown ? go : 0;
    hud_clock(y + 1, t, who);                       /* before the stage: its E goes over the clock's edge */
    hud_pic(HUD_AT(1, y + 1), 64, H_STAGE); hud_stage(y + 1, at);
    hud_print(24, y + 1, blank + 23); hud_print(24, y + 1, course[at].name);
    hud_print(28, y + 2, autodrive ? "AUTO DRIVE" : "          ");
    hud_gauge(y + 8);
    hud_print(2, y + 4, blank + 1);
    if (!LAST && !link.state && (car_pos >> 15) > road_end - 200) hud_forks(y + 4);
    else if (go_wait) hud_print(2, y + 4, keys_of(!who));
    if (say == shown[who] && tick > 1) return;
    shown[who] = say;
    for (i = 5; i < 11; i++) hud_print(1, y + i, blank + (go_wait == 0 || say == ready ? 7 : 0));
    if (say == number) number_show(1, y + 5, who);
    if (say == ready) hud_colours();
    if (say == ready) hud_pic(HUD_AT(11, y + 5), 64, H_READY);
    else if (say == go) hud_pic(HUD_AT(15, y + 5), 64, H_GO);
    else if (say && say != number) hud_print(13, y + (extended && !time_up && !finished ? 8 : 6), say);    /* below the two cars of lap_draw() */
}

COLD static void put_time(char *p, u32 ticks)
{
    u32 t = ticks * 10 / 3;
    p = put_num(p, t / 6000, t < 60000 ? 1 : 2, '0'); *p++ = '\''; p = put_num(p, t / 100 % 60, 2, '0'); *p++ = '"';
    p = put_num(p, t % 100, 2, '0'); *p = 0;
}

SMALL static void hud_update(void)
{
    char b[24];
    int t;
#ifdef DEBUG
    char *p;
#endif
    t = lap[0].t && lap[0].t < 183;                 /* the last stage's time stays for 6 seconds, in yellow */
    put_time(b, t ? lap[0].time : tick - lap[0].from);
    if (!two) ink(31, 1, t || finished ? INK_YELLOW : INK_WHITE, b);
    t = time_left > 99 * 30 ? 99 : time_left / 30;       /* rounded down, as in the arcade (0xC701): it leaves 40 at once */
    if (two) {
        hud_half(t); trade(); hud_half(t); trade();
#ifdef DEBUG
        for (t = 0; t < 4; t++) { extern int dbg[4]; p = put_num(b, dbg[t], 7, ' '); *p = 0; hud_print(30, 5 + t, b); }
#endif
        return;
    }
    {   /* laid out as in the arcade: stage, clock, time; gauge */
        int at = link.state ? link.next : stage;
        hud_pic(HUD_AT(1, 1), 64, H_STAGE); hud_pic(HUD_AT(25, 1), 64, H_LAP);
        hud_clock(1, t, 0);
        hud_stage(1, at);
        hud_gauge(23);
        hud_print(2, 4, "                  "); hud_print(2, 4, course[at].name);
    }
#ifdef DEBUG
    { extern int dbg[4]; int i; for (i = 0; i < 4; i++) { p = put_num(b, dbg[i], 7, ' '); *p = 0; hud_print(30, 7 + 2 * i, b); } }
#endif
    if (titled) {                                   /* with "Congratulations!" */
        if (titled == 1) put_time(b, tick);
        ink(11, 6, INK_FLAT, titled == 1 ? "TOTAL TIME" : "                  "); if (titled == 1) hud_print(22, 6, b);
    }
    if (cars_shown) { b[0] = '0' + place; b[1] = '/'; b[2] = linked ? '2' : '1' + RIVALS; b[3] = 0; hud_print(31, 4, "POS "); hud_print(35, 4, b); }
    else if (net.alone) hud_print(31, 4, "       ");
    if (!LAST && !link.state && !net.result && (car_pos >> 15) > road_end - 200) hud_forks(6);
    else if (!titled) hud_print(2, 6, "                                    ");
    if (net.result) { end_show(); return; }
    hud_print(2, 25, go_wait ? keys_of(0) : "              ");
    hud_print(2, 26, go_wait ? keys_of(1) : "                ");
    hud_print(2, 24, autodrive ? "AUTO DRIVE" : "          ");
    if (!go_wait) hud_print(15, 11, finished && LAST && (cars_shown || net.goal) ? rank[place - 1] : "         ");
    if (linked && !net.running) { net.say = "WAITING FOR THE OTHER PLAYER"; net.said = 2; }
    if (net.said) { net.said--; hud_print(6, 20, net.said ? net.say : "                            "); }
    hud_print(13, cmd_spare ? 5 : 9, time_up ? "  GAME  OVER  " : extended ? " EXTEND TIME " : "              ");
    {   /* READY, GO */
        static int shown;
        int i, want = go_wait > 30 ? 1 : go_wait ? 2 : go_shown ? 3 : 0;
        if (want != shown) {
            for (i = 0; i < 6; i++) { if (want == 2 || !want) hud_print(5, 10 + i, "                              "); hud_print(11, 12 + i, "                  "); }
            if (want == 1) number_show(5, 10, linked && net.guest);
            if (want == 2) hud_colours();
            if (want == 2) hud_pic(HUD_AT(11, 12), 64, H_READY);
            if (want == 3) hud_pic(HUD_AT(15, 12), 64, H_GO);
            shown = want;
        }
    }
}

/* Copy scenery graphics in as the road needs them, a little per frame. */
static void stream_textures(int seg, u32 budget)
{
    u32 done = load_done;
    while (load_next < (int)head->nload && load_data[load_next].seg <= seg && budget) {
        const Load *l = &load_data[load_next];
        tex_at[l->tex] = 0;
        if (!done) {                                /* whatever was there before is gone */
            int k;
            for (k = 0; k < load_next; k++) {
                const Load *o = &load_data[k];
                if (tex_at[o->tex] == o->dst && o->dst < l->dst + l->size && l->dst < o->dst + o->size) tex_at[o->tex] = 0;
            }
        }
        if (!done) {                                /* pictures with changing colours that were there before are gone */
            const u16 *c = SECT(cycles);
            for (; *c != 0xFFFF; c += 2 + 16 * (c[1] & 255)) if (tex_at[c[0]] >= l->dst && tex_at[c[0]] < l->dst + l->size) tex_at[c[0]] = 0;
        }
        u32 n = l->size - done;
        if (n > budget) n = budget;
        copy32(VDP1_VRAM + l->dst + done, (const u8 *)TEX_MEM + l->src + done, n);
        budget -= n; done += n;
        if (done >= l->size) { done = 0; load_next++; tex_at[l->tex] = l->dst; }
    }
    load_done = done;
}

/* Colours that change along the road: blend between the recorded keys, a part of the list per frame. */
#define FADE_PART 320
static FAR struct { int first, count, key; u16 colour[FADE_PART]; } mix;

COLD static void fade_colours(void)
{
    int keys = fades[0], n = fades[1], seg = lead_pos >> 15, i, t;
    const u16 *at = fades + 2 + n, *a, *b;
    mix.count = 0;
    if (!keys || seg < at[0]) { mix.first = mix.key = 0; return; }
    while (mix.key < keys - 2 && seg >= at[mix.key + 1]) mix.key++;
    t = seg <= at[mix.key] ? 0 : seg >= at[mix.key + 1] ? 32 : (seg - at[mix.key]) * 32 / (at[mix.key + 1] - at[mix.key]);
    mix.first = mix.first + FADE_PART >= n ? 0 : mix.first + FADE_PART;
    mix.count = n - mix.first < FADE_PART ? n - mix.first : FADE_PART;
    a = at + keys + mix.key * n + mix.first; b = a + n;
    for (i = 0; i < mix.count; i++) {
        u32 p = a[i], q = b[i];
        mix.colour[i] = ((((p & 0x7C1F) * (32 - t) + (q & 0x7C1F) * t) >> 5) & 0x7C1F) | ((((p & 0x3E0) * (32 - t) + (q & 0x3E0) * t) >> 5) & 0x3E0);
    }
}

/* Timed effects. Each works on a copy of the colours, and rows that changed are sent out during blanking. */
#define MAX_ROWS 128
#define shade ((u16 *)0x06093000)                   /* between the stage and the car */
static FAR u8 row_changed[MAX_ROWS];
static int effect_time, page_now, page_due;

COLD static void effects_step(void)
{
    const Effect *e;
    const Moving *m = SECT(moving);
    int i, t = effect_time++;
    if (fades[0] && lead_pos >> 15 >= fades[2 + fades[1]]) return;       /* the change of scenery takes over */
    for (e = SECT(effects); e->kind; e++) {
        u16 *c = &shade[e->at];
        if (t < e->start || (e->stop && t >= e->stop)) continue;
        t -= e->start;
        if (e->kind == 1) {
            if (t % e->period == e->phase && t < 32 * e->period + e->phase)
                for (i = 0; i < 16; i++) {
                    int a = c[i], b = e->colour[i];
                    if (a == b) continue;
                    if ((a ^ b) & 0x001F) a += (a & 0x001F) < (b & 0x001F) ? 0x0001 : -0x0001;
                    if ((a ^ b) & 0x03E0) a += (a & 0x03E0) < (b & 0x03E0) ? 0x0020 : -0x0020;
                    if ((a ^ b) & 0x7C00) a += (a & 0x7C00) < (b & 0x7C00) ? 0x0400 : -0x0400;
                    c[i] = a; row_changed[e->at >> 4] = 1;
                }
        } else if (t % e->period == 0 && t / e->period % e->phases == e->phase) {
            for (i = 0; i < 16; i++) c[i] = e->colour[i];
            row_changed[e->at >> 4] = 1;
        }
        t += e->start;
    }
    if (m->count && t % m->period == 0) { if (++page_now >= m->count) page_now = 0; page_due = 1; }
}

SMALL static void effects_reset(void)
{
    const u16 *pal = SECT(cram);
    int i;
    for (i = 0; i < 2048; i++) shade[i] = pal[i];
    for (i = 0; i < MAX_ROWS; i++) row_changed[i] = 0;
    page_now = page_due = 0;
    effect_time = 167;                              /* the arcade starts counting on the linking road before the stage */
}

static void effects_show(void)                      /* during blanking */
{
    const Moving *m = SECT(moving);
    int r, i;
    for (r = 0; r < MAX_ROWS; r++) if (row_changed[r]) {
        volatile u16 *d = (volatile u16 *)(VDP2_CRAM + r * 32);
        for (i = 0; i < 16; i++) d[i] = shade[r * 16 + i];
        row_changed[r] = 0;
    }
    {   /* waterfalls and lights: a colour table for each tick */
        const u16 *c = SECT(cycles);
        for (; *c != 0xFFFF; c += 2 + 16 * (c[1] & 255))    /* bit 15: the start lights */
            if (tex_at[c[0]]) copy32(VDP1_VRAM + tex_at[c[0]] + tex_info[c[0]].lut, c + 2 + 16 * (c[1] & 0x8000 ? go_wait > 60 ? 0 : go_wait > 30 ? 1 : go_wait ? 2 : 3 : effect_time % c[1]), 32);
    }
    if (page_due) {
        copy32(VDP2_VRAM + MAPS + 28 * 0x1000 + m->half * 2048, m->map[page_now], 2048);
        copy32(VDP2_VRAM + MAPS + 29 * 0x1000 + m->half * 2048, m->map[page_now], 2048);
        page_due = 0;
    }
}

COLD static void fade_show(void)                         /* during blanking */
{
    const u16 *to = fades + 2 + mix.first;
    int i;
    for (i = 0; i < mix.count; i++) R16(VDP2_CRAM + to[i] * 2) = mix.colour[i];
    if (swap_now + 1 < swap_count && lead_pos >> 15 >= swaps[swap_now + 1].seg) {
        const Swap *a = &swaps[swap_now++], *b = a + 1;
        for (i = 0; i < 4; i++)
            if (a->page[i] != b->page[i]) copy32(VDP2_VRAM + MAPS + (28 + (i & 1)) * 0x1000 + (i >> 1) * 2048, swap_page[b->page[i]], 2048);
    }
}

/* ------------------------------------------------------------ stage loading */

static void set_fade(int level)                     /* 0 = normal, 255 = black */
{
    u16 v = level ? 0x200 - level : 0;
    VDP2(0x114) = VDP2(0x116) = VDP2(0x118) = v & 0x1FF;
}

/* Split screen: PAIRnn.BIN holds all pictures of a stage, small enough to stay in VDP1 memory together. */
#define PAIR_INFO 0x060CC000                        /* its picture list, out of the way of the next one */
static u32 pair_at;

/* Saturn Mode: the billboards before the end of a stage show the course that comes next there (AFTER in convert.py). For that some
   numbers of the file change: a list of where and what, up to a zero. */
SMALL static const u32 *next_boards(u32 file, const u32 *p)
{
    for (; *p; p += 2) R32(file + p[0]) = p[1];
    return p + 1;
}

SMALL static void pair_info(void)
{
    const u32 *p = (const u32 *)TEX_MEM;            /* count, where the pictures start, their bytes */
    int i;
    if (TOUR) {                                     /* behind the list the picture, with its place and bytes */
        const u32 *q = next_boards(TEX_MEM, (const u32 *)((const u8 *)p + p[1] + p[2] + PLACES));
        copy32(TEX_MEM + q[0], q + 2, q[1]);
    }
    copy32(PAIR_INFO, p + 3, p[0] * sizeof(Tex));
    for (i = 0; i < 512; i++) tex_at[i] = 0;
    pair_at = 0;
}

COLD static int pair_step(u32 n)                         /* returns 0 when they are all there */
{
    const u32 *p = (const u32 *)TEX_MEM;
    const Tex *t = (const Tex *)PAIR_INFO;
    u32 i;
    if (pair_at >= p[2]) return 0;
    if (n > p[2] - pair_at) n = p[2] - pair_at;
    copy32(VDP1_VRAM + 0x4000 + pair_at, (const u8 *)p + p[1] + pair_at, n);
    if ((pair_at += n) >= p[2]) {
        for (i = 0; i < p[0]; i++) if (t[i].w) tex_at[i] = 0x4000;
        copy32(VDP1_VRAM + PLACES_AT, (const u8 *)p + p[1] + p[2], PLACES);
    }
    return 1;
}

/* 1: wheels turned a little, 2: brake lights */
static void car_colours(int look)
{
    const u16 *pal = (const u16 *)CAR(cram) + 176 * look;
    int i;
    for (i = 0; i < 176; i++) R16(VDP2_CRAM + (0x700 + i) * 2) = pal[i];
}

SMALL static void stage_lists(void)
{
    obj_data = SECT(objs);
    model_tex = SECT(models); mip_table = SECT(mips); tex_info = SECT(texinfo); load_data = SECT(loads);
    marks = SECT(marks); swap_count = *(const u16 *)SECT(swaps); swaps = (const Swap *)((const u16 *)SECT(swaps) + 2);
    swap_page = (const u32 (*)[512])(((u32)(swaps + swap_count) + 3) & ~3); fades = SECT(fades); box_data = SECT(boxes); vtypes = (const VType *)((const u16 *)SECT(vtypes) + 1); vviews = (const VView *)((const u8 *)SECT(vtypes) + *(const u16 *)SECT(vtypes)); spawns = SECT(spawns);
    if (two) tex_info = (const Tex *)PAIR_INFO;
    else if (TOUR) next_boards(STAGE_MEM, SECT(tour));
}

static void stage_road(void)
{
    int i;
    road_data = SECT(road); segset = SECT(segset); obj_index = SECT(objidx);
    road_end = head->end; road_len = head->nseg; link.state = link.join = 0;
    if (TOUR && !FORKS && !LAST) for (i = GATE; i < road_len; i++) ((u16 *)obj_index)[i + 1] = obj_index[GATE];     /* no crowd and no party where the road goes on */
}

/* From one stage to the next without a break. The road tiles of the linking road are the same in every stage, and so are the numbers of
 * its colours, so those can blend. The old background fades to a plain sky, line by line in its own colours (the screen behind all layers);
 * then its tiles are exchanged out of sight, and the new one appears out of the sky of the next stage. The arcade has both in memory at once
 * and scrolls from one to the other. */
#define ROAD_COLOURS (47 * 16)
#define ROAD_TILES 72064
#define SKY_AT 0x6C000
enum { TURN_OUT = 14, TURN_BLEND = 56, TURN_PART = 256, TURN_BYTES = 12288 };

SMALL static void turn_start(void)
{
    turn.t = -2; turn.off = turn.done = turn.key = 0; turn.at = ROAD_TILES;
}

static u32 blend(u32 p, u32 q, int t)
{
    return ((((p & 0x7C1F) * (32 - t) + (q & 0x7C1F) * t) >> 5) & 0x7C1F) | ((((p & 0x3E0) * (32 - t) + (q & 0x3E0) * t) >> 5) & 0x3E0);
}

/* while a frame is worked out: a part of the colours, and of the tiles once they are out of sight */
COLD static void turn_step(void)
{
    const u16 *pal = SECT(cram);
    int i, t = turn.t * 32 / TURN_BLEND;
    if (turn.t <= 0) return;
    if (t > 32) t = 32;
    mix.first = mix.first + TURN_PART >= ROAD_COLOURS ? 0 : mix.first + TURN_PART;
    mix.count = ROAD_COLOURS - mix.first < TURN_PART ? ROAD_COLOURS - mix.first : TURN_PART;
    if (t == 32) turn.key++;                        /* three parts with the last mixture */
    for (i = 0; i < mix.count; i++) mix.colour[i] = blend(shade[mix.first + i], pal[mix.first + i], t);
    if (turn.off == 1) {
        u32 tiles = head->char_bytes, maps = MAPS + 0x1E000, n = TURN_BYTES;
        if (turn.at < tiles) {
            if (n > tiles - turn.at) n = tiles - turn.at;
            copy32(VDP2_VRAM + turn.at, (const u8 *)SECT(chars) + turn.at, n);
            turn.at += n; if (turn.at >= tiles) turn.at = MAPS + 0x4000;
        } else if (turn.at < maps) {
            if (n > maps - turn.at) n = maps - turn.at;
            copy32(VDP2_VRAM + turn.at, (const u8 *)SECT(maps) + turn.at - MAPS, n);
            turn.at += n;
        } else { turn.off = 2; turn.at = ROAD_COLOURS; }
    }
}

COLD static void turn_show(const View *v)                /* during blanking */
{
    const u16 *sky = SECT(sky), *pal = SECT(cram);
    int i, t = turn.t * 32 / TURN_BLEND, ratio;
    if (!turn.t) return;
    if (turn.t < 0) {                               /* first the colours as they are now, in two halves. Read while a picture is shown, they leave dark dots in it on a real console */
        for (i = ROAD_COLOURS / 2; i--; ) shade[turn.key + i] = R16(VDP2_CRAM + (turn.key + i) * 2);
        turn.key += ROAD_COLOURS / 2;
        if (!++turn.t) { turn.t = 1; turn.key = 0; }
        return;
    }
    if (t > 32) t = 32;
    for (i = 0; i < mix.count; i++) R16(VDP2_CRAM + (mix.first + i) * 2) = mix.colour[i];
    for (i = 0; i < 224; i++) {
        int row = ((two ? v->back[i][1] >> 16 : v->bg_y + i) & 511) >> 3;
        R16(VDP2_VRAM + SKY_AT + i * 2) = blend(old_sky[row], sky[row], t);
    }
    if (turn.off == 2) {                            /* the new background is in place, still hidden: its colours in parts, or a real console may not be done when the picture begins */
        for (i = turn.at; i < 0x700 && i < (int)turn.at + TURN_PART; i++) if (i >> 4 != 0x6F) R16(VDP2_CRAM + i * 2) = pal[i];
        hud_colours();
        turn.at = i;
        if (i == 0x700) { turn.off = 0; turn.done = 1; swap_now = 0; }
    }
    if (turn.done) ratio = 31 - turn.done++ * 31 / TURN_OUT; else ratio = turn.t * 31 / TURN_OUT;
    if (ratio > 31) { ratio = 31; if (!turn.off) turn.off = 1; }
    if (ratio < 0) ratio = 0;
    VDP2(0xAC) = 0x8000 | SKY_AT >> 17; VDP2(0xAE) = (SKY_AT >> 1) & 0xFFFF;
    VDP2(0x110) = 0x0063;
    VDP2(0x108) = ratio << 8; VDP2(0xEC) = 0x0002;
    turn.t++;
    if (!ratio && turn.done && turn.key > 3) {
        VDP2(0xEC) = 0; VDP2(0x110) = 0x0043; VDP2(0xAC) = 3; VDP2(0xAE) = 0xFFFF;
        turn.t = 0; mix.first = mix.count = 0;
    }
}

SMALL static void use_stage(void)                         /* the files are in memory */
{
    int i;
    const u16 *pal;
    stage_lists(); stage_road(); swap_now = 0; turn.t = turn.off = 0;
    copy32(VDP2_VRAM, SECT(chars), head->char_bytes);
    copy32(VDP2_VRAM + MAPS, SECT(maps), 0x1E000);
    pal = SECT(cram);
    for (i = 0; i < 2048; i++) R16(VDP2_CRAM + i * 2) = pal[i];
    car_colours(0);
    hud_colours();
    if (two) { pair_info(); while (pair_step(1 << 20)) ; }
    VDP2(0xEC) = 0; VDP2(0x110) = 0x0043; VDP2(0xAC) = 3; VDP2(0xAE) = 0xFFFF;
}

/* The road under the wheels is the next stage's already: from here on count along that one. Nothing to be seen. */
SMALL static void stage_on(void)
{
    int i, by = link.join;
    stage = link.next;
    car_pos -= by << 15; foe.car_pos -= by << 15;
    for (i = 0; i < RIVALS; i++) rival[i].pos -= by << 15;
    for (i = 0; i < MAXVEH; i++) veh[i].seg -= by;
    for (i = 0; i < nmovers; i++) mv[i].pos -= by << 7;
    places_moved(by);
    stage_road(); find_lead();
    net.back = 0; state_time = foe.state_time = 0;
    mix.first = mix.count = mix.key = 0; effects_reset();
}

/* The announcer's lines (convert_voices.py) */
#ifndef SAY_MEM
#define HIGH_MEM 0x060DE800                         /* 1.BIN, as in saturn.ld */
#define SAY_MEM 0x060EC000                          /* SAYM.BIN or SAYR.BIN, behind 1.BIN */
#endif
#define SAY_WIDE 0x06086000                         /* SAYB.BIN, only in the menus */
enum { SAY_COIN, SAY_START, SAY_GEARS, SAY_CARS, SAY_WELCOME = 0, SAY_MEET, SAY_SAME, SAY_CODE, SAY_READY = 0, SAY_NUMBER, SAY_OVER = 4, SAY_WELL, SAY_NEXT, SAY_RADIO };

/* The Mega Radio Station, song 11, as in the arcade (0x190F0): every stage has a song of its own. At the fork it fades and
   a jingle of six seconds takes over, and what follows it goes on until the next stage is there. The presenter talks into the beginning of a song. */
#define JINGLE 29
static FAR struct { int part, t, stage, words, cars, said; } radio;     /* words 1: the presenter's words for the last stage are being read, 2: they are here. cars: the same for those about a car */

SMALL static int song_file(int n, int st)
{
    static const u8 list[31] = { 16, 10, 14, 7, 15, 11, 8, 6, 13, 0, 9, 3, 5, 4, 12, 1, 2, 2, 1, 12, 4, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17 };
    return n == RADIO ? RADIO + list[st] : n > RADIO ? n + JINGLE - RADIO : n;
}

SMALL static void radio_tune(void) { radio.part = radio.t = radio.said = 0; radio.stage = stage; stream_quiet(0); }

/* The words for the last stage take the place of the greeting, behind the other lines. */
#define RADIO_WORDS ((SAY_MEM + ((const u32 *)SAY_MEM)[1 + 3 * SAY_RADIO] + 3) & ~3)
SMALL static void radio_words(void)
{
    if (music == RADIO) say_stop();
    cd_begin(0, 5, (void *)RADIO_WORDS); link.tex_read = 5; radio.words = 1; radio.cars = 0;
}
/* Those about the player's car take that place before, from the first fork on. In split screen it is the leader's car. */
SMALL static void radio_cars(void)
{
    if (radio.cars || (two && foe.car_pos > car_pos ? chosen2 : chosen) > 7) return;      /* he knows nothing about the ninth car */
    if (music == RADIO) say_stop();
    cd_begin(two && foe.car_pos > car_pos ? chosen2 : chosen, 6, (void *)RADIO_WORDS); link.tex_read = 6; radio.cars = 1;
}
extern const u16 remark_times[18][16];              /* 1/30 s of the song << 2 | line, 2: the one in say83_data */
extern const u32 say83_data[];

SMALL static void radio_talk(int greet)
{
    if (radio.words == 2) say_line((void *)RADIO_WORDS, 0, timer());
    else if (!greet || !radio.words) say_line((void *)SAY_MEM, greet ? SAY_RADIO : SAY_NEXT, timer());
}

SMALL static void radio_step(int steps)              /* 30 a second */
{
    if (music != RADIO || go_wait || time_up || winner) return;
    radio.t += steps;
    if (radio.part == 0) {
        if (stage != radio.stage) { radio.part = 2; radio.t = 0; }
        else if (pull == PULL) { radio.part = 1; radio.t = 0; }
        else if (radio.said < 16) {
            int e = remark_times[song_file(music, stage) - RADIO][radio.said];
#ifdef EARLY                                        /* test: sixteen seconds sooner */
            if (e) e -= 480 << 2;
#endif
            if (e && radio.t >= e >> 2) {
                radio.said++;
                if (radio.cars == 2 && !pull && radio.t < (e >> 2) + 15) say_line((e & 3) == 2 ? (const void *)say83_data : (const void *)RADIO_WORDS, (e & 3) % 2, timer());
            }
        }
    }
    if (radio.part == 1) {
        stream_quiet(radio.t < 60 ? radio.t * 5 / 2 : 160);
        if (radio.t >= 60) { stream_quiet(0); music_play(JINGLE); radio.part = 2; radio.t = 0; }
    } else if (radio.part == 2 && stage != radio.stage && radio.t >= 180) { radio.part = 3; radio.t = radio.t < 190 ? 120 : 0; }
    if (radio.part == 3) {
        stream_quiet(radio.t < 120 ? radio.t * 5 / 4 : 160);
        if (radio.t >= 120) { music_play(song_file(music, stage)); radio_tune(); radio_talk(0); }
    }
}

/* The scenery that goes on behind the gate (arches under the sea, tunnels through the rock), with the lists that belong to it. The pictures are
 * in VDP1 memory and stay there until the next stage needs the room. */
static FAR struct { Obj obj[200]; u16 models[128][5]; Tex info[320]; u8 mips[5][128]; } old;
SMALL static void link_keep(int from)
{
    int i, n = 0, all = head->nobj;
    link.old = 0;
    for (i = 0; i < all && n < 200; i++) if (obj_data[i].seg >= from && (FORKS || obj_data[i].seg < GATE) && HERE(&obj_data[i])) {
        old.obj[n] = obj_data[i]; old.obj[n].box = 0; link.old = old.obj[n++].seg;
    }
    copy32((u32)old.models, model_tex, sizeof old.models); copy32((u32)old.mips, mip_table, sizeof old.mips); copy32((u32)old.info, tex_info, sizeof old.info);
    all = n;
    for (i = n = 0; i < LINK_MAX; i++) { while (n < all && old.obj[n].seg < link.base + i) n++; link_none[i] = n; }
    obj_data = old.obj; obj_index = link_none - link.base; model_tex = old.models; mip_table = old.mips; tex_info = old.info;
}

/* On the road between two stages: read the next one, a little per frame. */
SMALL static void link_step(void)
{
    int i, seg = lead_pos >> 15, last = trail_pos >> 15;
    if (link.state == L_CHOSEN) {
        if (!link.tex_read) {
            if (!NET_AGREED) return;
            if (!two && load_next < (int)head->nload && load_data[load_next].seg <= GATE) return;     /* pictures still needed from there */
            cd_begin(link.next, two ? 2 : 1, (void *)TEX_MEM); link.tex_read = 1;
        } else if (link.tex_read == 1 && !cd_step()) {
            link.tex_read = 2;
            if (ENDS(link.next)) { cd_begin(chosen, two ? 4 : 3, (void *)PARTY_MEM); link.tex_read = 3; }
            else radio_cars();
        } else if (link.tex_read == 3 && !cd_step()) {
            if (two) { cd_begin(chosen2, 4, (void *)SHOW_MEM(1)); link.tex_read = 4; } else radio_words();
        } else if (link.tex_read == 4 && !cd_step()) radio_words();
        else if (link.tex_read == 5 && !cd_step()) { link.tex_read = 2; radio.words = 2; }
        else if (link.tex_read == 6 && !cd_step()) { link.tex_read = 2; radio.cars = 2; }
        if (link.tex_read == 2 && two && last <= GATE + 3 && seg >= LINK_STRAIGHT && ++link.wait > 45) {     /* too far behind: brought up */
            int swap = car_pos > foe.car_pos;
            if (swap) trade();
            car_pos = (GATE + 4) << 15; car_x = 0; crash.on = 0; crash.height = 0; crash.safe = 30; if (speed < 40000) speed = 40000;
            if (swap) trade();
            find_lead(); last = trail_pos >> 15;
        }
        if (link.tex_read == 2 && last > GATE + 3) {             /* what still lies ahead of the old stage is kept, the rest makes room */
            clear_end(); link_keep(last); nmovers = 0;
            for (i = 0; i < MAXVEH; i++) veh[i].on = 0;
            cd_begin(link.next, 0, (void *)STAGE_MEM); link.state = L_STAGE;
        }
    } else if (link.state == L_STAGE && !cd_step() && last > link.old + 1) {
        clear_end();
        for (i = 0; i < LINK_MAX; i++) link_none[i] = 0;
        if (two) pair_info(); else for (i = 0; i < 512; i++) tex_at[i] = 0;
        stage_lists(); load_next = load_done = next_spawn = 0;
        link.state = L_READY;
        link_join(); movers_reset(); turn_start();
    } else if (link.state == L_READY) {
        if (two && last >= LINK_STRAIGHT && last < link.join - NEARLY && seg - last > BEHIND) {
            /* the new stage starts ahead of whoever leads: on the plain straight, whoever is behind closes up,
             * and is pulled along until the first scenery is near, or would see nothing else for long */
            s32 *p = car_pos < foe.car_pos ? &car_pos : &foe.car_pos;
            i = seg - BEHIND; if (i > link.join - NEARLY) i = link.join - NEARLY;
            *p += (i - last) << 15; find_lead(); last = trail_pos >> 15;
        }
        int there = !two || !pair_step(12288);
        if (!two) stream_textures(seg > link.join ? seg - link.join : 0, 12288);
        if (seg >= link.join + 14 && last >= link.join + 2 && !turn.t && there) stage_on();
    }
}

SMALL static void picture_open(const u8 *p);
COLD static void menu_sprite(const Tex *t, u32 base, int x, int y, int w, int h, int turned);
/* ------------------------------------------------------------ while the disc is read */
/* LOADn.BIN (convert_load.py): the portrait of the player's car with its name, and the small cars that drive below it over the word LOADING */
#define LOAD_TEX 0x4000
#define LOAD_WORD 256                               /* the middle of the word less half a car: there it is when everything has been read */
static FAR struct { int on, base, total, x, since; u16 last; Tex ride[2]; } loading;
SMALL static void loading_draw(void)
{
    int n, t = loading.x >> 1 & 1;
    if (++loading.since < 2 || (loading.on > 1 && !(VDP1(0x10) & 2) && loading.since < 30)) return;
    if (loading.on == 3) VDP2(0xF0) = VDP2(0xF2) = VDP2(0xF4) = VDP2(0xF6) = 0x0707;       /* the pictures before may hold rubbish */
    if (loading.on < 4) loading.on++;
    loading.since = 0; list_begin();
    for (n = two; n >= 0; n--) menu_sprite(&loading.ride[n], LOAD_TEX, loading.x - 72 * n, 204 - loading.ride[n].h - (n ? !t : t), loading.ride[n].w, loading.ride[n].h, 1);
    cmd_new(0x8000); copy32(VDP1_VRAM, cmds, ncmd * 32);
    VDP1(0x04) = 2; VDP1(0x02) = 3;
}

static void loading_step(int sectors)               /* as often as sectors come; the car moves on 60 times a second at most */
{
    int to = -64 + (LOAD_WORD + 64) * (loading.base + sectors) / loading.total;
    if (to > LOAD_WORD) to = LOAD_WORD;
    if ((u16)(timer() - loading.last) < SIXTIETH) return;
    loading.last = timer();
    if (loading.x < to) { to -= loading.x; loading.x += to > 40 ? 5 : to > 16 ? 3 : 1; }
    loading_draw();
}

COLD static u32 load(const char *name, u32 to)      /* tries until it works; returns the size */
{
    u32 size;
    int tries = 0;
    while (!(size = cd_load(name, (void *)to, loading.on ? loading_step : 0))) if (++tries == 3) hud_print(12, 26, "DISC READ ERROR");
    loading.base += (size + 2047) >> 11;
    return size;
}

SMALL static void loading_open(const char *list)
{
    char name[] = "LOAD0.BIN";
    const Tex *cars = (const Tex *)(TEX_MEM + 512 + 320 * 224);
    name[4] += chosen;
    load(name, TEX_MEM);
    loading.total = cd_sectors(list) + 1; loading.base = 0; loading.x = -64; loading.since = 0;
    loading.ride[0] = cars[chosen]; loading.ride[1] = cars[chosen2];
    copy32(VDP1_VRAM + LOAD_TEX, cars + CARS_ALL, 76524 - 512 - 320 * 224 - 12 * CARS_ALL);
    video_init(); set_fade(255);
    VDP2(0x10) = VDP2(0x14) = 0x44FE; VDP2(0x12) = VDP2(0x16) = 0xEEEE;     /* first two banks: one picture of 256 colours */
    picture_open((const u8 *)TEX_MEM);
    hud_print(32, 24, "LOADING");
    VDP2(0x20) = 0x0005; set_fade(0);
    loading.last = timer(); loading.on = 1;
}

SMALL static void loading_close(void)                /* over the word and out of sight, then all is as after video_init() */
{
    while (loading.x < 328 + 72 * two) {
        while ((u16)(timer() - loading.last) < SIXTIETH) ;
        loading.last = timer(); loading.x += loading.x < LOAD_WORD ? 7 : 5; loading_draw(); music_step();
    }
    loading.on = 0;
    video_init(); set_fade(255);
}

SMALL static void load_stage(int n)
{
    char name[] = "STAGE00.BIN", pair[] = "PAIR00.BIN", scenes[] = "PARTY0.BIN", show[] = "SHOW0.BIN";
    int i;
    stage = n;
    pair[4] = name[5] = '0' + n / 10; pair[5] = name[6] = '0' + n % 10;
    if (!demo_on && !loading.on) { set_fade(255); VDP2(0x20) = 0x0004; }    /* the demo's car stays on the screen */
    sound_quiet(); say_stop();
    music_hold();
    link.state = L_NO;
    load(name, STAGE_MEM);
    name[8] = 'T'; name[9] = 'E'; name[10] = 'X';
    load(two ? pair : name, TEX_MEM);
    if (!two && LAST && !demo_on) { scenes[5] += chosen; load(scenes, PARTY_MEM); }
    if (two && LAST) for (i = 0; i < 2; i++) { show[4] = '0' + (i ? chosen2 : chosen); load(show, SHOW_MEM(i)); }
    if (loading.on) loading_close(); else { video_init(); set_fade(255); }
    use_stage();
    for (i = 0; i < 28; i++) hud_print(0, i, "                                        ");
}

/* ------------------------------------------------------------ title, car selection, options */
#define PICTURE (512 + 320 * 224)                   /* MENU.BIN: two maps, colours first */

static void sprites_on(int on) { VDP2(0xF0) = VDP2(0xF2) = VDP2(0xF4) = VDP2(0xF6) = on ? 0x0606 : 0; }

static FAR struct { int part, t, x, y, view, turned, nodes, done; s16 node[6][2]; } close;      /* x, y: middle of the car on the road */

SMALL static void picture_open(const u8 *p)
{
    const u16 *pal = (const u16 *)p;
    int i;
    while (VDP2(0x04) & 8) ;
    while (!(VDP2(0x04) & 8)) ;
    if (close.part == 2) VDP2(0x20) = 0x0004; else set_fade(255);      /* between the maps only the sea */
    sprites_on(0);
    VDP2(0x28) = 0x0012; VDP2(0x3C) = 0x0010; VDP2(0x9A) = 0; VDP2(0x70) = VDP2(0x72) = VDP2(0x74) = VDP2(0x76) = VDP2(0x7A) = VDP2(0x7E) = 0; VDP2(0x78) = VDP2(0x7C) = 1;
    for (i = 0; i < 256; i++) R16(VDP2_CRAM + i * 2) = pal[i];
    for (i = 0; i < 224; i++) copy32(VDP2_VRAM + i * 512, p + 512 + i * 320, 320);
}
static void menu_picture(int n) { picture_open((const u8 *)TEX_MEM + (n - 1) * PICTURE); }

static int second;                                  /* player 2 picks: their driver stands on the other side, in yellow */

/* A, B, C and Start in the menus: the console's own CD player, as Sega asked of every game. Its address is in the system's table at 0x0600026C
   (SYS_EXECDMP). A Saroo puts its own way in there when it starts a game, and Start in the CD player then leads to its menu. Without a table
   the console starts again. This never comes back. */
COLD static void cd_player(void)
{
    u32 to = R32(0x2600026C);
    cable_close(); sound_quiet(); say_stop();
    music_play(T_NONE); cd_quiet();
    while (!(VDP2(0x04) & 8)) ;
    VDP2(0x00) = 0; VDP1(0x04) = 0; VDP1(0x0C) = 0; /* no picture, and the sprite chip stops */
    R8(0xFFFFFE16) = 0;                             /* the timer as it was */
    R32(0x25FE00A0) = R32(0x26000348);              /* the interrupts it wants, which cable_open() took off */
    if (!to || to & 1) { R8(0x20100063) = 1; R8(0x2010001F) = 0x0D; for (;;) ; }
    __asm__ volatile ("mov %1, r15\n\tjmp @%0\n\tnop" : : "r" (to), "r" (0x06002000));      /* the stack where Sega's games have it */
    __builtin_unreachable();
}

static FAR struct { const u16 *from; int first; } evening;      /* the name entry's next colours, from number FIRST on */

/* The menus count in 1/60 s. With 50 fields a second, one more is counted after every fifth: it reads no pads and draws nothing. */
static int menu_more, menu_fields;
COLD static u16 menu_press(u16 *old)                     /* one field; buttons that went down */
{
    u16 pad, now;
    if (menu_more) { menu_more = 0; return 0; }
    if (pal && ++menu_fields == 5) { menu_fields = 0; menu_more = 1; }
    while (VDP2(0x04) & 8) ;
    while (!(VDP2(0x04) & 8)) ;
    pad_ask();
    if (evening.from) {                             /* while the pads answer: once the picture has begun, a real console most likely shows stray dots */
        int i;
        for (i = evening.first; i < 256; i++) R16(VDP2_CRAM + i * 2) = evening.from[i];
        evening.from = 0;
    }
    pad = pad_take();
    if (reset_asked) cd_player();
    if (second) {
        pad = pads[1] | (pad & P_B);
#ifdef NINTH_TEST
        pad |= pads[0];
#endif
    } else pad |= pads[1];         /* player 2's own choice; either one can go back */
    now = pad & ~*old; *old = pad;
    music_step();
    return now;
}

static u8 helped[2];                                /* the car drove itself for a while: no time for the table */

static void clear_rows(int from, int to) { for (; from <= to; from++) hud_print(0, from, "                                        "); }

/* The car selection (convert_ring.py): the cars stand in a ring, 16 steps from one to the next, as in the arcade. */
#define RING_MEM 0x00240000                         /* RING.BIN, behind MENU.BIN */
#define RING_AT ((const u32 *)RING_MEM)
#define RING(n) ((const void *)(RING_MEM + RING_AT[n]))
#define RING_LIST(n, i) ((const u16 *)(RING_MEM + ((const u32 *)RING(n))[i]))
typedef struct { u8 pic, flags; s16 x, y; u16 w, h; } RingItem;
static FAR struct { u8 crowd[256]; int step, x, y, old_x, old_y, asked, lists, since, t, walk, left, lift, waiting, near; } ring;       /* near: the way in, fields until the view has pulled back to the car */

#define CLOSE_TEX 0x56260                           /* behind the pictures of the ring */
/* BOARD.BIN, between MENU.BIN and RING.BIN: automatic or manual, two boards that come down behind the car (convert_board.py) */
#define BOARD_MEM 0x0022B000
static FAR struct { int on, t, step, away, posing, manual; } board;     /* step: of the driver, who walks to the board that is chosen; 8 = he is there. away: how far the boards have slid */
/* POSE.BIN, behind the best times' pictures (STILL_FILE): once the gears are chosen both boards slide aside, and two people stand beside the car (convert_pose.py) */
#define POSE_MEM (STAGE_MEM + 0x63800)
#define POSE_TEX (CLOSE_TEX + ((const u32 *)BOARD_MEM)[1])
#define MATE_TEX 0x70000                            /* behind the poses: words for link play, and a flag */
#define MATE_FLAG (MATE_TEX + 0xD00)
#define HELLO_TEX (MATE_FLAG + 832)                 /* and WELCOME! */
#define HELLO_SIZE 4352
#define POSE_TIME 63                                /* fields before the options come */
#define SLIDE 20                                    /* fields that takes, 8 dots in each, as in the arcade */

SMALL static void ring_open(int to)
{
    int i;
    while (VDP2(0x04) & 8) ;
    while (!(VDP2(0x04) & 8)) ;
    set_fade(255);
    sprites_on(0); VDP2(0x3C) = 0x0010; VDP2(0x9A) = 0; VDP2(0x74) = 0;
    for (i = 0; i < 256; i++) { R16(VDP2_CRAM + i * 2) = ((const u16 *)RING(0))[i]; ring.crowd[i] = i; }
    copy32(VDP2_VRAM, (const u8 *)RING(0) + 512, 1024 * 224);
    VDP2(0x28) = 0x001A;                            /* 1024 x 256 */
    copy32(VDP1_VRAM + CLOSE_TEX, (const u8 *)BOARD_MEM + *(const u32 *)BOARD_MEM, ((const u32 *)BOARD_MEM)[1]);
    copy32(VDP1_VRAM + POSE_TEX, (const u8 *)POSE_MEM + *(const u32 *)POSE_MEM, ((const u32 *)POSE_MEM)[1]);
    copy32(VDP1_VRAM + MATE_TEX, RING(10), 3312);
    copy32(VDP1_VRAM + MATE_FLAG, flag_data.dot[!net.guest], 800);
    copy32(VDP1_VRAM + HELLO_TEX, (const Tex *)RING(11) + 8, HELLO_SIZE);
    ring.near = 24;
    ring.step = to * 16; ring.walk = -1; ring.lift = ring.t = ring.lists = ring.asked = ring.since = 0;
}

/* A picture whose data are at BASE in VDP1 memory, x and y at its top left corner */
COLD static void menu_sprite(const Tex *t, u32 base, int x, int y, int w, int h, int turned)
{
    Cmd *c;
    if (x > 319 || y > 223 || x + w <= 0 || y + h <= 0) return;
    c = cmd_new(1 | turned << 4); c->pmod = 0x0088; c->colr = (base + t->lut) >> 3; c->srca = (base + t->addr) >> 3; c->size = (t->w >> 3) << 8 | t->h;
    c->xa = x; c->ya = y; c->xc = x + w - 1; c->yc = y + h - 1;
}

/* On the way in the camera stands closer: what is nearer than it is not seen, the rest is larger. How far down its foot is says how far away it is. */
COLD static void ring_item(const RingItem *r)
{
    int n = r->flags & 2 ? ring.crowd[r->pic] : r->pic, x = r->x, y = r->y - ring.lift, w = r->w, h = r->h;
    const Tex *t = (const Tex *)RING(1) + n;
    if (r->flags & 2) { h = t->h * w >> 8; w = t->w * w >> 8; x -= (w - 1) >> 1; y -= h - 1; }
    if (ring.near) {
        int k = 8192 - (ring.near * 9 >> 1) * (2 * (y + h) - 193);
        if (k < 900) return;
        k = (8192 << 8) / k;
        x = 160 + ((x - 160) * k >> 8); y = 96 + ((2 * y - 193) * k >> 9); w = w * k >> 8; h = h * k >> 8;
    }
    menu_sprite(t, 0x4000, x, y, w, h, r->flags & 1);
}

/* The driver's shirt and cap have two colours, light and dark red (BRIGHT: a little lighter, in BOARD.BIN), or yellow for player 2. */
SMALL static void dress(u32 at, int bright)
{
    volatile u16 *lut = (volatile u16 *)(VDP1_VRAM + at);
    int i, light = 0x843E + bright, dark = 0x8037 + bright;
    for (i = 1; i < 15; i++) {
        if (lut[i] == (second ? light : 0x8B7F)) lut[i] = second ? 0x8B7F : light;
        if (lut[i] == (second ? dark : 0x825B)) lut[i] = second ? 0x825B : dark;
    }
}

/* The driver, for player 2 the other way round */
SMALL static void ring_driver(int n)
{
    RingItem r = ((const RingItem *)RING(4))[n];
    dress(0x4000 + ((const Tex *)RING(1))[r.pic].lut, 0);
    if (second) { r.x = 320 - r.x - r.w; r.flags ^= 1; }
    ring_item(&r);
}

/* Every other field, once the last list is drawn: 1 = begin a new one */
SMALL static int menu_list(void)
{
    if (menu_more) return 0;
    ring.since++;
    if (ring.since < 2 || (ring.lists > 1 && !(VDP1(0x10) & 2) && ring.since < 30)) return 0;
    ring.since = 0; ring.asked = 1; ring.lists++;
    list_begin();
    return 1;
}


COLD static void ring_list(const u16 *l)
{
    int n = *l++;
    for (; n--; l += 5) ring_item((const RingItem *)l);
}

COLD static void board_item(int n, int tone, int x, int up)
{
    const RingItem *r = (const RingItem *)(BOARD_MEM + 0x600) + n;
    menu_sprite((const Tex *)(BOARD_MEM + 8) + r->pic + tone, CLOSE_TEX, r->x + x, r->y - up, r->w, r->h, r->flags);
}

SMALL static void board_draw(int gears, int who)
{
    int up = board.t < 26 ? 208 - 8 * board.t : 0, k = board.t / 2 % 10, x = board.manual ? -8 * board.away : 8 * board.away, i;
    if (k > 5) k = 10 - k;
    for (i = 0; board.away && i < 2; i++) {         /* behind the boards */
        const RingItem *r = (const RingItem *)(POSE_MEM + 0x100) + 2 * who + i;
        menu_sprite((const Tex *)(POSE_MEM + 8) + r->pic, POSE_TEX, r->x + 160 * board.manual, r->y, r->w, r->h, 0);
    }
    for (i = 0; i < 2; i++) {
        int lit = i == board.manual, tone = lit ? k : 6;
        menu_sprite((const Tex *)(BOARD_MEM + 8) + 5 * i + (lit ? board.t / 4 & 3 : 4), CLOSE_TEX, 8 + 152 * i + x, 56 - up, 160, 168, 0);
        board_item(2 * i, tone, x, up); board_item(2 * i + 1, tone, x, up);
        if (i) board_item(2 + gears, tone, x, up);
    }
}

/* Link play: the arcade's flag, with the other player's number, on the car they have taken, and JUST A MOMENT PLEASE for the one who is done. The
   nine cars are the last nine of the list, not always in the same order: AT is where one stands at each sixteenth step from the front. */
COLD static void ring_mate(void)
{
    static const s16 at[10][2] = { { 161, 218 }, { 326, 185 }, { 313, 150 }, { 251, 136 }, { 187, 131 }, { 126, 139 }, { 63, 136 }, { 11, 155 }, { -3, 187 }, { 161, 218 } };
    const u16 *l = RING_LIST(3, ring.step);
    const RingItem *r = (const RingItem *)(l + 1 + 5 * (*l - 9)), *best = r;
    int by = net.in.by < CARS_ALL ? net.in.by : 0, turn = by * 16 - ring.step, k, f, i, x, y, least = 999, t = ring.t & 63;
    Tex p = { 32, 0, 216, 21 };
    if (ring.waiting && ring.t % 60 < 40) {
        menu_sprite(&p, MATE_TEX, 48, 92, 216, 21, 0);
        p.addr = 32 + 2272; p.w = 96; menu_sprite(&p, MATE_TEX, 181, 116, 96, 21, 0);
    }
    if (!NET_TAKES || t > 27 || (t > 11 && t < 16) || (board.on && !board.posing)) return;       /* the boards hide the cars */
    if (turn < 0) turn += RING_STEPS;
    k = turn >> 4; f = turn & 15;
    x = at[k][0] + ((at[k + 1][0] - at[k][0]) * f >> 4); y = at[k][1] + ((at[k + 1][1] - at[k][1]) * f >> 4);
    for (i = 0; i < 9; i++, r++) {
        int dx = r->x + (r->w >> 1) - x, dy = r->y + r->h - y, d = (dx < 0 ? -dx : dx) + (dy < 0 ? -dy : dy);
        if (d < least) { least = d; best = r; }
    }
    copy32(VDP1_VRAM + MATE_FLAG + 800, flag_data.colours[by], 32);
    p.addr = 0; p.lut = 800; p.w = p.h = 40;
    menu_sprite(&p, MATE_FLAG, best->x + (best->w >> 1), best->y + (best->h >> 3) - 39, 40, 40, 0);
}

/* WELCOME!: a letter every four fields, and five colours that run along them */
COLD static void ring_hello(void)
{
    int i, k;
    for (i = 0; i < 8; i++) {
        Tex p = ((const Tex *)RING(11))[i];
        k = ring.t / 2 - 2 * i;
        if (k < 0) return;
        k &= 7; if (k > 4) k = 8 - k;
        menu_sprite((p.lut = 32 * k, &p), HELLO_TEX, ((const Tex *)RING(11))[i].lut, 80 - ((p.h - 1) >> 1), p.w, p.h, 0);
    }
}

/* One field: turns towards car TO, and makes a new list every other field once the last one is drawn */
SMALL static void ring_step(int to)
{
    int away = (to * 16 - ring.step + RING_STEPS * 3 / 2) % RING_STEPS - RING_STEPS / 2, i;
    ring.t++; board.t++; if (board.step < 8) board.step++;
    if (board.posing) { if (board.away < SLIDE) board.away++; } else if (board.away) board.away--;
    if (away && ring.walk < 0) { ring.walk = 0; ring.left = (away < 0) ^ second; }      /* the driver steps aside, */
    else if (away && ring.walk > 34) ring.walk = ring.walk > 46 ? 0 : 46 - ring.walk;
    else if (away && ring.walk == 33) ring.walk = 17;                        /* waits there, */
    else if (ring.walk >= 0 && ++ring.walk >= (ring.left ? 50 : 48)) ring.walk = -1;     /* and comes back */
    if (ring.t & 1) { i = away > 16 || away < -16 ? 2 : 1; ring.step = (ring.step + RING_STEPS + (away > 0 ? i : away < 0 ? -i : 0)) % RING_STEPS; }
    if (!(ring.t & 7)) for (i = 0; i < 256; i++) ring.crowd[i] = ((const u8 *)RING(2))[ring.crowd[i]];
    if (ring.near && ring.t > 62) ring.near--;
    if (!menu_list()) return;
    ring.x = ((const u16 *)RING(9))[ring.step]; ring.y = 0;
    if (board.on && !(board.posing && away)) {      /* behind the car, which is the last of the list */
        static const u8 speeds[CARS_ALL] = { 6, 2, 5, 2, 2, 3, 4, 3, 6 };
        const u16 *l = RING_LIST(3, ring.step);
        int n = *l++;
        for (i = 0; i < n; i++, l += 5) { if (i == n - 1) board_draw(speeds[to], to); ring_item((const RingItem *)l); }
        i = board.posing ? board.manual ? 22 + (board.t >> 3 & 1) : 21 : board.step < 8 ? (board.manual ? 9 : 13) + board.step / 2 : 17 + 2 * board.manual + (board.t >> 3 & 1);
        dress(CLOSE_TEX + ((const Tex *)(BOARD_MEM + 8))[((const RingItem *)(BOARD_MEM + 0x600))[i].pic].lut, 1);
        board_item(i, 0, 0, 0);
        ring.lift = board.t < 29 ? board.t : 29;
    } else {
    ring_list(RING_LIST(3, ring.step));
    ring_driver(ring.walk < 0 ? 98 + (ring.t >> 3 & 1) : ring.walk + (ring.left ? 48 : 0));
    }
    if (ring.near) {
        if (ring.near > 3) ring_hello();
    } else {
        if (net.joined) ring_mate();
        if (!board.posing) ring_list(RING_LIST(6, 1 + (ring.t >> 3 & 7)));
        ring.lift = 0;
        if (ring.t % 40 < 22 && !board.on) {
            ring_list(RING_LIST(6, 0));
            if (!away || ring.walk > 13) ring_list(RING_LIST(5, to));
        }
    }
    cmd_new(0x8000);
    VDP1(0x02) = 3;
}

COLD static void ring_show(int scroll)                   /* as blanking begins */
{
    if (!ring.asked) return;
    ring.asked = 0;
    copy32(VDP1_VRAM, cmds, ncmd * 32);
    VDP1(0x04) = 2;
    if (!scroll) return;
    VDP2(0x70) = ring.old_x; VDP2(0x74) = ring.old_y; ring.old_x = ring.x; ring.old_y = ring.y;      /* sprites reach the screen one list later */
    if (ring.lists == 4) sprites_on(1);
}

/* The best times; row EDIT is being named, at letter LETTER. */
/* The world map after a race (convert_map.py): the way you took lights up, road by road. */
static FAR u8 way[6], way_end, way_goal, way_new;       /* stage at each step, how far it went, to the goal?, to be shown */
#define MAP_ROADS 80                                /* first colour number of the roads: three each */
typedef struct { s16 x, y, w, h; u32 at; } MapSign;
typedef struct {
    s16 at[2][17][2];                               /* east, west: 11 forks, 5 ends, the start */
    u16 lit, lit_fork[3], car_pal[CARS_ALL][16];
    MapSign sign[10 + CARS_ALL];                               /* 7 views of a turning sign, FINISH, which way round (2), 8 cars */
} MapInfo;
#define MAP ((const MapInfo *)(TEX_MEM + 2 * PICTURE))

static int map_side(void) { return way_end && way[1] == 2; }

static int map_row(int d)                           /* from the top, at step d = 1 to 5 */
{
    int k = way[d] - (1 + d * (d - 1));
    return k < d ? d - 1 - k : k - d;
}

#define map_under ((u32 (*)[17])0x06092BC0)          /* behind hud_mem: what FINISH covers: it goes on and off over the car */

/* Puts a sign on the map, or takes it away again if n < 0. Its place is that of view OF. */
SMALL static void map_sign(int n, int of, int x, int y, int flip, int colours)
{
    const MapSign *m = &MAP->sign[of], *g = &MAP->sign[n < 0 ? of : n];
    const u8 *base = (const u8 *)TEX_MEM + map_side() * PICTURE + 512, *p = (const u8 *)MAP + g->at;
    u32 line[40]; u8 *l = (u8 *)line;
    int i, j, left, first;
    x += m->x; y += m->y;
    if (x < 0) x = 0;
    if (x > 320 - m->w) x = 320 - m->w;
    first = x & ~3; left = x - first;
    for (j = 0; j < m->h; j++) {
        if (y + j < 0 || y + j > 223) continue;
        for (i = 0; i < m->w + 4; i++) l[i] = first + i > 319 ? 0 : of == 7 ? (n < 0 ? 0 : R8(VDP2_VRAM + (y + j) * 512 + first + i)) : base[(y + j) * 320 + first + i];
        if (n >= 0) for (i = 0; i < m->w; i++) { int c = p[j * m->w + (flip ? m->w - 1 - i : i)]; if (c) l[left + i] = c + colours; }
        if (of == 7 && n == 7 && j < 16) copy32((u32)map_under[j], (const void *)(VDP2_VRAM + (y + j) * 512 + first), m->w + 4);
        copy32(VDP2_VRAM + (y + j) * 512 + first, of == 7 && n < 0 ? map_under[j & 15] : line, m->w + 4);
    }
}

static void map_light(int road, int fork)
{
    const u16 *c = &MAP->lit;
    int i;
    for (i = 0; i < 3; i++) R16(VDP2_CRAM + (MAP_ROADS + 3 * road + i) * 2) = c[fork ? 1 + i : 0];
}

#define MAP_FORK(d) ((d) ? 1 + (d) * ((d) - 1) / 2 + map_row(d) : 0)

SMALL static void map_cars(void)
{
    const s16 *at = MAP->at[map_side()][way_goal ? MAP_FORK(5) : way_end ? MAP_FORK(way_end) : 16];
    int side = map_side(), x = at[0];
    if (way_end && !way_goal) x += side ? 22 : -22;     /* half way along the road */
    if (two) map_sign(10 + chosen2, 10 + chosen2, x + (side ? 40 : -40), at[1], !side, 240);
    map_sign(10 + chosen, 10 + chosen, x, at[1], !side, 224);
}

/* The way taken: the first road, then the slanted and the level road to each fork */
SMALL static void map_lights(void)
{
    int d;
    for (d = 0; d < way_end + way_goal; d++) {
        map_light(d < 2 ? 2 * d : 1 + d * (d - 1) / 2 + 1 + map_row(d), 0);
        if (d > 1) { int r = map_row(d - 1); map_light(27 + 2 * ((d - 1) * (d - 2) / 2 + r) + map_row(d) - r, 0); }
        if (d < 5) map_light(d ? 16 + MAP_FORK(d) : 1, 1);
    }
}

enum { PACE = 24 };                                 /* fields for each road */
/* One field; T counts from 0. */
SMALL static void show_map(int t)
{
    const s16 (*at)[2] = MAP->at[map_side()];
    int d, step = t / PACE, last = way_end + way_goal;
    if (t % 6 == 0) {
        d = t / 6 % 5;                              /* one of the signs each time: together they turn at an even pace */
        if (d < way_end && d < step) map_sign((t / 30 + d) % 7, 6, at[MAP_FORK(d)][0], at[MAP_FORK(d)][1], 0, 0);
    }
    if (t % PACE == 1 && step == last + 1) {        /* arrived: the car, or both */
        int i, side = map_side();
        for (i = 0; i < 32; i++) R16(VDP2_CRAM + (224 + i) * 2) = MAP->car_pal[i < 16 ? chosen : chosen2][i & 15];
        map_cars();
        if (way_end) map_sign(8 + side, 8 + side, 0, 0, 0, 0);
    }
    if (way_goal && (t -= (last + 2) * PACE) >= 0 && t % 20 == 0) map_sign(t / 20 & 1 ? -1 : 7, 7, at[MAP_FORK(5)][0], at[MAP_FORK(5)][1], 0, 0);
}

/* The close-up (convert_close.py): the car goes the way it took, past the landmarks. Speeds and places are the arcade's. */
#define CLOSE_AT ((const u32 *)STAGE_MEM)
#define CLOSE(n) ((const void *)(STAGE_MEM + CLOSE_AT[n]))
#define SEA (0x8000 | 31 << 10 | 23 << 5)

/* Where the car is T fields after it started, and which forks it has passed */
SMALL static void close_walk(int t)
{
    int west = map_side(), way1 = west ? -1 : 1, px = west ? 640 : 384, py = 244, d, last = way_end ? way_end : 1, len, go;
    close.nodes = close.done = 0; close.view = 0; close.turned = 1;
    if (t < 0) t = 0;
    if (t < 42) { close.x = px - 23 + t / 2; close.y = 326 - 2 * t; return; }
    t -= 42;
    for (d = 1; ; d++) {
        close.node[close.nodes][0] = px; close.node[close.nodes++][1] = py;
        if (d > 1) {
            int s = map_row(d) > map_row(d - 1) ? 1 : -1;
            if (t < 20) { close.x = px - s * t / 2; close.y = py + 2 * s * t; close.view = s > 0 ? 2 : 0; close.turned = s < 0; return; }
            t -= 20; px -= 10 * s; py += 40 * s;
        }
        close.view = 1; close.turned = !west; close.y = py;
        len = d == 1 ? 103 : 105; if (d == last) len = way_goal ? 126 : len / 2;
        go = d == 1 ? t * 3 : t * 7 / 2;
        if (go < len || d == last) { close.done = go < len ? 0 : t; close.x = px + way1 * (go < len ? go : len); return; }
        t -= d == 1 ? 34 : 30; px += way1 * len;
    }
}

COLD static void close_pic(int n, int x, int y) { const Tex *t = (const Tex *)CLOSE(3) + n; menu_sprite(t, CLOSE_TEX, x - ring.x, y - ring.y, t->w, t->h, 0); }

/* A picture that stands at x, y */
SMALL static void close_stand(int n, int x, int y) { const Tex *t = (const Tex *)CLOSE(3) + n; close_pic(n, x - (t->w - 1) / 2, y - t->h + 1); }

COLD static void close_car(int kind)
{
    static const s8 foot[3] = { 5, 2, 7 };
    const u16 *c = (const u16 *)CLOSE(6) + (kind * 3 + close.view) * 3;
    menu_sprite((const Tex *)CLOSE(3) + c[0], CLOSE_TEX, close.x - ring.x - c[1] / 2, close.y + foot[close.view] - ring.y - c[2] + 1, c[1], c[2], close.turned);
}

SMALL static void close_draw(void)
{
    const u16 *l = CLOSE(4), *pics = CLOSE(5);
    int n = l[1], i, t = close.t, cars = 0, x, y;
    if (!menu_list()) return;
    close_walk(t);
    x = close.x; y = close.y;                       /* the view: still at first, and at the end of the map: past it the other side would show */
    if (t < 42) { x = map_side() ? 640 : 384; y = 244; }
    if (close.nodes == 5 && close.view == 1) { i = map_side() ? 175 : close.node[4][0] == 832 && y < close.node[4][1] ? 842 : 832; if (map_side() ? x < i : x > i) x = i; }     /* 842: the top road begins there */
    ring.x = x - 160; ring.y = y - 104;
    for (l += 2; n--; ) {
        int count = l[1], at = t % l[0];
        const u16 *p = l + 4;
        if (!cars && (s16)l[2] > close.y + 6) { cars = 1; if (two) { close_walk(t - 14); close_car(chosen2); close_walk(t); } close_car(chosen); }
        for (i = 0; p[4 * i] <= at; i++) ;
        if (p[4 * i + 1] >> 8 != 255) close_pic(p[4 * i + 1] >> 8, (s16)p[4 * i + 2], (s16)p[4 * i + 3]);
        l = p + 4 * count;
    }
    if (!cars) { if (two) { close_walk(t - 14); close_car(chosen2); close_walk(t); } close_car(chosen); }
    for (i = 0; i < close.nodes; i++) close_stand(pics[0] + ((t - 42) >> 2 & 7), close.node[i][0], close.node[i][1]);
    if (way_goal && close.done && close.done / 10 & 1) close_stand(pics[1], close.x - (map_side() ? -4 : 4), close.y - 12);
    cmd_new(0x8000);
    VDP1(0x02) = 3;
}

/* The world map ZOOM / 256 times as large, with its point x, y in the middle */
COLD static void map_zoom(int zoom, int x, int y)
{
    int inc = 0x1000000 / zoom;
    x = (x << 16) - 160 * inc; y = (y << 16) - 112 * inc;
    VDP2(0x78) = inc >> 16; VDP2(0x7A) = inc & 0xFF00; VDP2(0x7C) = inc >> 16; VDP2(0x7E) = inc & 0xFF00;
    VDP2(0x70) = x >> 16 & 0x7FF; VDP2(0x72) = x & 0xFF00; VDP2(0x74) = y >> 16 & 0x7FF; VDP2(0x76) = y & 0xFF00;
}

SMALL static void map_blue(void)                    /* only the roads: land and sea take the sea's colour */
{
    int i;
    for (i = 1; i < MAP_ROADS; i++) R16(VDP2_CRAM + i * 2) = SEA;
    R16(VDP2_VRAM + 0x7FFFE) = SEA;
    for (i = 0; i < 256; i++) if (i < 224) fill32(VDP2_VRAM + i * 512 + 320, 0x01010101, 192); else fill32(VDP2_VRAM + i * 512, 0x01010101, 512);
}

SMALL static void close_open(void)
{
    const u16 *m = CLOSE(2), *pal = CLOSE(0);
    int i;
    VDP2(0x20) = 0x0004;                            /* just the sea while the tiles are copied */
    copy32(VDP2_VRAM, CLOSE(1), CLOSE_AT[9]);
    for (i = 0; i < 2048; i++) R32(VDP2_VRAM + 0x40000 + ((i & 32) << 7) + (i >> 6) * 128 + (i & 31) * 4) = m[i] * 8;
    for (i = 0; i < 256; i++) R16(VDP2_CRAM + i * 2) = pal[i];
    map_zoom(256, 160, 112);
    VDP2(0x28) = 0x0011; VDP2(0x3C) = 0x0011; VDP2(0x40) = 0x0000; VDP2(0x42) = 0x0000;
    VDP2(0x70) = ring.x; VDP2(0x74) = ring.y; ring.old_x = ring.x; ring.old_y = ring.y;
    sprites_on(1); VDP2(0x20) = 0x0005;
}

/* The title (convert_title.py): sky and road slide past at their own speeds, everything else is sprites on straight tracks */
#define TITLE_MEM 0x002E2000                        /* TITLE.BIN, behind RING.BIN. TITLE2.BIN lies where the car goes later. */
#define TITLE_AT ((const u32 *)CAR_MEM)
typedef struct { u16 from, ticks; s16 x, y, dx, dy; u16 w, h; u8 pic, pad[3]; } Track;
static FAR struct { int t, part, sky[2], road[2]; } title;       /* part: fifths of a t, with 25 pictures a second */

SMALL static void title_open(void)
{
    const u32 *f = (const u32 *)TITLE_MEM;
    const u16 *pal = (const u16 *)(f + 1), *cell = pal + 256;
    int x, y;
    while (VDP2(0x04) & 8) ;
    while (!(VDP2(0x04) & 8)) ;
    set_fade(255); sprites_on(0);
    for (x = 0; x < 256; x++) R16(VDP2_CRAM + x * 2) = pal[x];
    copy32(VDP2_VRAM, cell + 18 * 128 + 10 * 64, f[0]);
    for (y = 0; y < 28; y++) for (x = 0; x < 128; x++)
        R32(VDP2_VRAM + 0x40000 + ((x & 64) << 8) + y * 256 + (x & 63) * 4) = (y < 18 ? cell[y * 128 + x] : cell[18 * 128 + (y - 18) * 64 + (x & 63)]) * 2;
    copy32(VDP1_VRAM + CLOSE_TEX, (const void *)(CAR_MEM + TITLE_AT[2]), TITLE_AT[3]);
    VDP2(0x28) = 0x0010; VDP2(0x3C) = 0x0010; VDP2(0x40) = VDP2(0x42) = 0x1010;
    VDP2(0x70) = VDP2(0x72) = VDP2(0x74) = VDP2(0x76) = VDP2(0x7A) = VDP2(0x7E) = 0; VDP2(0x78) = VDP2(0x7C) = 1;
    VDP2(0xA0) = LINETAB >> 17; VDP2(0xA2) = (LINETAB >> 1) & 0xFFFF; VDP2(0x9A) = 0x0002;      /* a scroll for each line */
    title.t = ring.lists = ring.asked = ring.since = 0;
}

/* Who plays: three boards over the title, coloured like those of the gears. The letters are the large ones of the portraits, from IDLE.BIN. */
#define MODE_TEX 0x1800                             /* between the longest list of the menus and the pictures of the ring */
#define MODE_FROM ((const u32 *)STAGE_MEM)
static int players;                                 /* 0: one, 1: split screen, 2: link cable */
static FAR struct { Tex pic[28]; u32 dim[26]; int t, wait; } mode;     /* A to Z and two cars; where the pale colours of each letter lie; fields until the hint may change */

SMALL static void mode_load(void)                   /* IDLE.BIN is in STAGE_MEM */
{
    static const char used[] = "SINGLEPAYRTCK";
    static const u32 corner[2] = { 0xD294D294, 0xB18CB18C };      /* a board is 4 lighter at the top and 4 darker at the bottom */
    const Tex *from = (const Tex *)(STAGE_MEM + MODE_FROM[0]);
    const u8 *data = (const u8 *)(STAGE_MEM + MODE_FROM[1]);
    u32 at = MODE_TEX + 32;
    int i, k;
    copy32(VDP1_VRAM + MODE_TEX, corner, 8);
    for (i = 0; i < 15; i++) {
        int n = i < 13 ? used[i] - 'A' : 13 + i;
        Tex *t = &mode.pic[n];
        const u16 *lut;
        *t = from[i < 13 ? 75 + n : i == 13 ? 13 : 16];                     /* the yellow car and the red one, from the side */
        lut = (const u16 *)(data + t->lut);
        copy32(VDP1_VRAM + at, lut, 32);
        copy32(VDP1_VRAM + at + 64, data + t->addr, t->w * t->h / 2);
        for (k = 0; k < 16; k++) {
            int c = lut[k], v = ((c & 31) + (c >> 5 & 31)) * 3 / 8;         /* bluish grey */
            R16(VDP1_VRAM + at + 32 + 2 * k) = c > 0x8000 ? 0x8000 | (v + 4) << 10 | v << 5 | v : c;
        }
        t->lut = at; t->addr = at + 64;
        if (n < 26) mode.dim[n] = at + 32;
        at += 64 + ((t->w * t->h / 2 + 31) & ~31);
    }
}

SMALL static void mode_box(int x, int y, int w, int h, int colour, int shaded)
{
    Cmd *c = cmd_new(4);
    c->pmod = shaded ? 0x00C4 : 0x00C0; c->colr = 0x8000 | colour; c->grda = MODE_TEX >> 3;
    c->xa = c->xd = x; c->xb = c->xc = x + w - 1; c->ya = c->yb = y; c->yc = c->yd = y + h - 1;
}

SMALL static void mode_screen(int x, int y, int w, int h, int n)     /* a television with a car on it */
{
    const Tex *t = &mode.pic[26 + n];
    mode_box(x, y, w, h, 0x6F7B, 0); mode_box(x + 1, y + 1, w - 2, h - 2, 0x1CA5, 0);
    w -= 6; if (w > t->w) w = t->w;
    menu_sprite(t, 0, x + 3, y + (h - t->h * w / t->w) / 2 + (mode.t >> 3 & 1), w, t->h * w / t->w, 1);
}

SMALL static void mode_draw(void)
{
    static const char *const name[] = { "SINGLE PLAYER", "SPLIT SCREEN", "LINK PLAY" };
    int i;
    mode.t += 1 + (pal && !title.part);
    mode_box(40, 205, 240, 13, 0x1CA5, 0);          /* behind the hint */
    for (i = 0; i < 3; i++) {
        const char *s = name[i];
        int y = 113 + 30 * i, x = 98, on = i == players, k = mode.t >> 1 & 15;
        if (k > 7) k = 15 - k;
        mode_box(16, y, 288, 27, on ? 31 | (16 + 2 * k) << 5 : 18 << 10 | 6 << 5 | 4, 0);
        mode_box(18, y + 2, 284, 23, on ? 22 | 3 << 5 | 3 << 10 : 11 << 10 | 4 << 5 | 3, 1);
        if (i == 2) { mode_screen(22, y + 2, 32, 23, 0); mode_screen(60, y + 2, 32, 23, 1); mode_box(54, y + 18, 6, 2, 0x6F7B, 0); }
        else if (i == 1) {                          /* one above the other */
            const Tex *t = &mode.pic[26];
            mode_box(26, y + 2, 62, 23, 0x6F7B, 0); mode_box(27, y + 3, 60, 10, 0x1CA5, 0); mode_box(27, y + 14, 60, 10, 0x1CA5, 0);
            menu_sprite(t, 0, 32, y + 3 + (mode.t >> 3 & 1), 40, 9, 1); menu_sprite(t + 1, 0, 48, y + 14 + ((mode.t + 4) >> 3 & 1), 30, 9, 1);
        } else mode_screen(26, y + 2, 62, 23, 0);
        for (; *s; s++) {
            Tex t;
            if (*s == ' ') { x += 10; continue; }
            t = mode.pic[*s - 'A'];
            if (!on) t.lut = mode.dim[*s - 'A'];
            menu_sprite(&t, 0, x, y + 13 - t.h * 5 / 16, t.w * 5 / 8, t.h * 5 / 8, 0);
            x += t.w * 5 / 8 - (t.w > 24 ? 4 : 0);
        }
    }
}

SMALL static void mode_hint(int on)                 /* what is needed for it */
{
    static const char *const text[] = { "   ONE PLAYER AND ONE PAD   ", " TWO PLAYERS WITH A PAD EACH", "TWO SATURNS AND A LINK CABLE" };
    hud_print(6, 26, on ? text[players] : "                            ");
}

/* The arcade asks to turn the key: a sign with a key that turns, and lettering that blinks. SIGN: 1 with them, 2 with the boards instead */
SMALL static void title_step(int sign)
{
    const Track *k = (const Track *)(CAR_MEM + TITLE_AT[1]);
    int n = TITLE_AT[4], m;
    if (!menu_list()) return;
    for (; n--; k++) {
        const Tex *p = (const Tex *)(CAR_MEM + TITLE_AT[0]) + k->pic;
        if (sign == 1 && !n) {                           /* the copyright line lies over the sign */
            const Tex *q = (const Tex *)(CAR_MEM + TITLE_AT[0]) + TITLE_AT[6] - 3;
            menu_sprite(q + 1 + (title.t >> 3 & 1), CLOSE_TEX, 236, 144, 56, 80, 0);
            if (title.t % 30 < 24) menu_sprite(q, CLOSE_TEX, 40, 183, 240, 18, 0);
        }
        if (sign == 2 && k->y > 190) continue;      /* the lines at the bottom make room */
        m = title.t - k->from;
        if (m >= 0 && m < k->ticks) menu_sprite(p, CLOSE_TEX, k->x + m * k->dx + title.part * k->dx / 5, k->y + m * k->dy + title.part * k->dy / 5, k->w, k->h, 0);
    }
    if (sign == 2) mode_draw();
    cmd_new(0x8000);
    VDP1(0x02) = 3;
    title.sky[1] = title.sky[0]; title.road[1] = title.road[0];         /* sprites reach the screen one list later */
    title.sky[0] = 864 + 8 * title.t + title.part * 8 / 5; title.road[0] = 20 * title.t + 4 * title.part;
    if (pal && ++title.part == 5) { title.part = 0; title.t++; }
    if (++title.t >= (int)TITLE_AT[5]) title.t = 100;    /* behind the best times it goes on */
}

COLD static void title_scroll(void)                      /* as blanking begins */
{
    int i;
    if (ring.since) return;
    for (i = 0; i < 224; i++) R32(VDP2_VRAM + LINETAB + i * 4) = (i < 144 ? title.sky[1] & 1023 : title.road[1] & 511) << 16;
    if (ring.lists == 4) sprites_on(1);
}

/* One field of everything after a race. Returns 1 at the end. */
SMALL static int show_routes(int t)
{
    const s16 (*at)[2] = MAP->at[map_side()];
    const u16 *pal = (const u16 *)((const u8 *)TEX_MEM + map_side() * PICTURE);
    int i;
    if (t == 0) { close.part = close.t = 0; ring.lists = ring.asked = ring.since = 0; }
    i = ++close.t;
    if (close.part == 0) {
        if (i == 45) { map_blue(); close.part = 1; close.t = 0; }
    } else if (close.part == 1) {
        map_zoom(256 + i * 8, 160 + (at[0][0] - 160) * i / 24, 112 + (at[0][1] - 104) * i / 24);
        close.t = 0; close_draw(); close.t = i;
        if (i >= 24 && ring.lists > 3) { close_open(); close.part = 2; close.t = 0; }
    } else if (close.part == 2) {
        close_draw();
        if (close.done > 115) {
            const s16 *end = at[way_goal ? MAP_FORK(5) : MAP_FORK(way_end)];
            sprites_on(0);
            menu_picture(1 + map_side()); map_blue(); map_zoom(512, end[0], end[1]);
            VDP2(0x20) = 0x0005; close.part = 3; close.t = 0;
        }
    } else if (close.part == 3) {
        const s16 *end = at[way_goal ? MAP_FORK(5) : MAP_FORK(way_end)];
        map_zoom(512 - i * 256 / 21, end[0] + (160 - end[0]) * i / 21, end[1] + (112 - end[1]) * i / 21);
        if (i == 21) {
            for (i = 1; i < 256; i++) R16(VDP2_CRAM + i * 2) = pal[i];
            R16(VDP2_VRAM + 0x7FFFE) = 0;
            map_lights(); close.part = 4; close.t = (way_end + way_goal + 1) * PACE;
        }
    } else show_map(i);
    return close.part == 4 && close.t > 600;
}

static const char *const car_name[9] = { "MAD POWER", "SPEED BUSTER", "EASY HANDLING", "SMOOTH OPERATOR", "BAD BOY", "ROAD MONSTER", "QUICK REACTOR", "WILD CHASER", "VIRTUA FORMULA" };
static FAR Best ninth;                                  /* too slow for the table, but the best to its goal */

SMALL static void show_best(int mine, int t)         /* mine: the rows that are new */
{
    int i;
    hud_print(15, 3, "BEST TIMES");
    for (i = 0; i < BESTS + (ninth.ticks != 0); i++) {
        const Best *e = i < BESTS ? &save.best[i] : &ninth;
        char b[16] = { i < BESTS ? '1' + i : '-', 0 };
        int y = 6 + 2 * i;
        hud_print(1, y, mine >> i & 1 && t & 16 ? ">" : " "); hud_print(3, y, b);
        b[0] = e->name[0]; b[1] = e->name[1]; b[2] = e->name[2]; b[3] = 0;
        hud_print(5, y, b);
        if (!e->ticks) continue;
        put_time(b, e->ticks);
        hud_print(10, y, b); hud_print(19, y, car_name[e->by]);
    }
}

/* Before a demo race (convert_idle.py, timed in 1/60 s as in the arcade): the best times to three of the goals, then the car */
#define STILL_AT ((const u32 *)STAGE_MEM)
#define STILL(n) (STAGE_MEM + STILL_AT[n])
#define STILL_FILE(n) (STAGE_MEM + 0xF800 + (n) * 0x16000)      /* three courses, one portrait. They end where POSE_MEM begins. */
enum { P_RIBBON = 2, P_COURSE = 3, P_CAR = 13, P_SECOND = 37, P_MINUTE, P_DIGIT, P_LETTER = 49, P_LARGE = 75, P_NINTH = 101 };
static FAR struct { int first, n, t; } still;           /* t: fields */

SMALL static void still_pic(int n, int lut, int x, int y, int turned)
{
    Tex t = ((const Tex *)STILL(0))[n];
    if (lut >= 0) t.lut = STILL_AT[3] + (lut == 8 ? 2 : lut) * 32;
    menu_sprite(&t, CLOSE_TEX, x, y, t.w, t.h, turned);
}

SMALL static void still_load(void)
{
    char course[] = "COURSE0.BIN", port[] = "PORT0.BIN";
    int i;
    music_hold();                                   /* the best times stay on the screen meanwhile */
    while (!cd_load("IDLE.BIN", (void *)STAGE_MEM, 0)) ;
    for (i = 0; i < 3; i++) { course[6] = '0' + (still.first + i) % 10; while (!cd_load(course, (void *)STILL_FILE(i), 0)) ; }
    port[4] += demo.by;
    while (!cd_load(port, (void *)STILL_FILE(3), 0)) ;
    set_fade(255); sprites_on(0); clear_rows(0, 27);
    copy32(VDP1_VRAM + CLOSE_TEX, (const void *)STILL(1), STILL_AT[2]);
    music_resume();
    still.n = still.t = ring.lists = ring.asked = ring.since = 0;
}

SMALL static void still_course(void)
{
    const u32 *f = (const u32 *)STILL_FILE(still.n);
    const u16 *pal = (const u16 *)(f + 1), *cell = pal + 256;
    int x, y;
    while (VDP2(0x04) & 8) ;
    while (!(VDP2(0x04) & 8)) ;
    if (still.n) set_fade(-255); else set_fade(255);
    VDP2(0x9A) = 0; VDP2(0x70) = 360;
    for (x = 0; x < 256; x++) R16(VDP2_CRAM + x * 2) = pal[x];
    copy32(VDP2_VRAM, cell + 28 * 86, f[0]);
    for (y = 0; y < 28; y++) for (x = 0; x < 86; x++) R32(VDP2_VRAM + 0x40000 + ((x & 64) << 8) + y * 256 + (x & 63) * 4) = *cell++ * 2;
    VDP2(0x28) = 0x0010; VDP2(0x3C) = 0x0010; VDP2(0x40) = VDP2(0x42) = 0x1010;
}

SMALL static void still_record(void)                /* the picture of one record */
{
    static const u8 rest[10] = { 64, 80, 96, 128, 140, 160, 176, 188, 208, 224 };
    const Record *r;
    int goal = (still.first + still.n) % 10, t = still.t, i, nose = t < 40 ? 272 - 8 * (40 - t) : t > 77 ? 272 - 8 * (t - 77) : 272;
    char b[16];
    if (!menu_list()) return;
    r = &save.course[goal];
    for (i = 0; i < 3; i++) b[i] = r->name[i];
    put_time(b + 3, r->ticks);
    still_pic(1, -1, 0, 11, 0); still_pic(0, -1, 0, 17, 0);
    still_pic(P_RIBBON, -1, 68, 61, 0); still_pic(P_COURSE + goal, -1, 92, 62, 0);
    for (i = 0; i < 10 && b[i]; i++) {
        int c = b[i], x = rest[i] - (t < 16 ? 14 * (16 - t) : t > 109 ? 8 * (t - 109) : 0), lut = t >= 40 || nose > x ? r->by : 4;     /* white until the car has passed */
        if (c == '"' || c == '\'') still_pic(c == '"' ? P_SECOND : P_MINUTE, lut, x - 4, 115, 0);
        else if (c >= '0' && c <= '9') still_pic(P_DIGIT + c - '0', lut, x - 8, 120, 0);
        else if (c >= 'A' && c <= 'Z') still_pic(P_LETTER + c - 'A', lut, x - ((const Tex *)STILL(0))[P_LETTER + c - 'A'].w / 2, 120, 0);
    }
    if (t >= 4) {
        const Tex *p;
        i = t < 40 ? 0 : t < 76 ? (t - 40) / 6 : 5;                 /* turns round */
        p = (const Tex *)STILL(0) + (r->by == 8 ? P_NINTH : P_CAR + r->by * 3) + (i < 3 ? i : 5 - i);
        still_pic(p - (const Tex *)STILL(0), -1, nose - p->w / 2, 135 - p->h, i < 3);
    }
    cmd_new(0x8000);
    VDP1(0x02) = 3;
}

SMALL static void still_name(void)                  /* the name of the car flies in over its portrait */
{
    const char *s = car_name[demo.by];
    int i;
    if (!menu_list()) return;
    for (i = 0; s[i]; i++) if (s[i] != ' ') {
        const Tex *p = (const Tex *)STILL(0) + P_LARGE + s[i] - 'A';
        int x = 356 + 66 * i - 12 * (still.t - 24), w = p->w * 5 / 8, h = p->h * 5 / 8;
        if (x < 32 + 18 * i) x = 32 + 18 * i;
        menu_sprite(p, CLOSE_TEX, x - w / 2, 20 - h / 2, w, h, 0);
    }
    cmd_new(0x8000);
    VDP1(0x02) = 3;
}

/* Every sound by hand: the effects by the numbers of types.h, the announcer's lines in memory here, and all pieces of music */
static FAR struct { int row, n[3], tune, t; } test;
SMALL static int sound_test(u16 now, int songs)     /* returns 1 to go back */
{
    static const char names[] = "ENGINE, SLOW|ENGINE, FAST|TYRES, BRAKING|TYRES, SLIDING|ROUGH GROUND|GO|CROWD|CHECKPOINT NEAR|CHECKPOINT|HIT 2, BOUNCE|HIT 1, LIGHT|"
        "HIT 3, HARD|SKID AFTER HIT 3|HIT 4, BIG CRASH|SKID AFTER HIT 4|CABLE CAR|TANKER|TAXI|PICKUP|BLUE CAR|HORN 1|HORN 2|OTHER ENGINE 1|OTHER ENGINE 2|"
        "OTHER ENGINE 3|OTHER ENGINE 4|OTHER ENGINE 5|OTHER ENGINE 6|OTHER ENGINE 7|ENDING 1|ENDING 2|ENDING 3|ENDING 4|ENDING 5|ENDING 6|ENDING 7|JUNGLE|ELEPHANTS|";
    static const char *const kind[] = { "EFFECT", "VOICE", "MUSIC" };
    const u32 *here = (const u32 *)SAY_MEM;
    int i, n, count[3];
    cheer_step(1);
    count[0] = S_ELEPHANTS + 1; count[1] = here[0] + *(const u32 *)SAY_WIDE; count[2] = songs ? T_MAP + 1 : 1;
    if (now & P_DOWN) test.row = (test.row + 1) % 3;
    if (now & P_UP) test.row = (test.row + 2) % 3;
    n = test.n[test.row];
    if (now & (P_RIGHT | P_R)) n++;
    if (now & (P_LEFT | P_L)) n += count[test.row] - 1;
    test.n[test.row] = n %= count[test.row];
    if (now & (P_A | P_B | P_C)) { sound_quiet(); say_stop(); test.tune = T_NONE; }
    if (now & P_A) {
        if (test.row == 2) { test.tune = n; test.t = 13 * 60 + 12; }
        else if (test.row == 1) say_line(n < (int)here[0] ? (const void *)SAY_MEM : (const void *)SAY_WIDE, n < (int)here[0] ? n : n - (int)here[0], timer());
        else if (n < S_GO) sound_loop(n, 1024, n < S_BRAKE ? 0 : n == S_DIRT ? 6 : 8);     /* as loud as in a race */
        else if (n >= S_OTHERS && n < S_OTHERS + 7) sound_other(0, n - S_OTHERS, 1024, 10, 0);
        else sound_play(n);
    }
    if (test.tune == T_BEGIN && !--test.t) test.tune = T_NONE;      /* BEGINNER START is the one song that does not go round */
    hud_print(14, 8, "SOUND TEST");
    for (i = 0; i < 3; i++) {
        char b[4] = { '0' + (test.n[i] + 1) / 10, '0' + (test.n[i] + 1) % 10, ' ', 0 };
        hud_print(5, 11 + 2 * i, i == test.row ? ">" : " "); hud_print(7, 11 + 2 * i, kind[i]); hud_print(15, 11 + 2 * i, b);
    }
    {
        const char *p = names;
        char b[22];
        for (n = test.n[0]; n; p++) if (*p == '|') n--;
        for (i = 0; i < 21; i++) b[i] = *p == '|' ? ' ' : *p++;
        b[21] = 0; hud_print(18, 11, b);
    }
    {
        const char *p;
        char b[23];
        n = test.n[2]; p = n < RADIO ? song[n] : n == JINGLE ? "RADIO JINGLE" : n < JINGLE ? "RADIO SONG" : n == T_BEGIN ? "BEGINNER START" : n == T_GOAL ? "DREAM FLYING, ARCADE" : n == T_PICK ? "CAR SELECTION"
            : n == T_LINE_UP ? "START LINE" : n == T_MAP ? "MAP" : song[n - JINGLE + RADIO];
        for (i = 0; i < 22; i++) b[i] = *p ? *p++ : ' ';
        b[22] = 0; hud_print(18, 15, b);
    }
    hud_print(7, 18, "A: PLAY   C: STOP   B: BACK");
    return now & P_B;
}

/* The best time for all courses in one drive stands below the menu. */
SMALL static void tour_best(void)
{
    char b[12];
    hud_print(7, 22, "                              ");
    if (!tour || !save.tour.ticks) return;
    put_time(b, save.tour.ticks);
    hud_print(7, 22, "BEST:"); hud_print(13, 22, b); hud_print(23, 22, car_name[save.tour.by % CARS_ALL]);
}

/* The name entry (convert_name.py): a certificate by a road at sunset. Everything is timed as in the arcade, in fields. */
#define NAME_AT ((const u32 *)STAGE_MEM)
#define NAMED(n) (STAGE_MEM + NAME_AT[n])
enum { N_SMALL = 32, N_COURSE = 95, N_TIME = 1278, N_TURN = 80, N_REST = 126 };     /* small letters from '!', course names; fields until the time is up,
                                                       for the letters to come down, and before it goes dark */
static FAR struct { int on, loaded, mine, t, by, goal, at, place, held, dir, over; Best *best; char *text; char time[12]; } naming;     /* place: quarters of a letter, at: where it goes; mine: new rows of the table */

SMALL static void name_open(int by, int goal, u32 ticks, char *text)
{
    int i;
    if (!naming.loaded) {
        while (!cd_load("NAME.BIN", (void *)STAGE_MEM, 0)) ;      /* the song plays on beside it */
        naming.loaded = 1;
    }
    clear_rows(0, 27);
    picture_open((const u8 *)NAMED(9)); hud_colours();
    copy32(VDP1_VRAM + CLOSE_TEX, (const void *)NAMED(1), NAME_AT[2]);
    ring.lists = ring.asked = ring.since = 0;
    naming.on = 1; naming.by = by; naming.goal = goal; naming.text = text;
    naming.t = naming.at = naming.held = naming.over = 0; naming.place = -40;
    for (i = 0; i < 3; i++) text[i] = ' ';
    put_time(naming.time, ticks);
}

/* The next time that is good enough gets its place in the table. Returns 0 if there is none. */
COLD static int name_next(void)
{
    int i, at;
    for (i = 0; i < 2; i++) if (entry[i].ticks) {
        ninth = (Best){ "   ", entry[i].ticks, entry[i].by, entry[i].goal, { 0, 0 } };
        entry[i].ticks = 0; at = best_place(ninth.ticks); naming.best = &ninth;
        if (at == BESTS && !best_is_record(&ninth)) { ninth.ticks = 0; continue; }
        if (at < BESTS) {
            best_insert(at, ninth.ticks, ninth.by, ninth.goal); ninth.ticks = 0; naming.best = &save.best[at];
            naming.mine = (naming.mine & ((1 << at) - 1)) | (naming.mine >> at << (at + 1)) | 1 << at;
        } else naming.mine |= 1 << BESTS;
        name_open(naming.best->by, naming.best->goal, naming.best->ticks, naming.best->name);
        if (two) hud_print(2, 26, i ? "PLAYER 2" : "PLAYER 1");
        return 1;
    }
    return 0;
}

SMALL static void name_pic(int n, int lut, int x, int y, int w, int h, int flags)       /* flags: 1 turned round, 2 behind the certificate */
{
    Tex t = ((const Tex *)NAMED(0))[n];
    int had = ncmd;
    if (lut >= 0) t.lut = NAME_AT[3] + 32 * lut;
    menu_sprite(&t, CLOSE_TEX, x, y, w ? w : t.w, h ? h : t.h, flags & 1);
    if (flags & 2 && ncmd > had) cmds[had].pmod |= 0x0600;                      /* only outside the window */
}

COLD static void name_draw(void)
{
    const s16 *circle = (const s16 *)NAMED(4), *crew = (const s16 *)NAMED(5) + naming.by * 12, *way = (const s16 *)NAMED(6), *pass = (const s16 *)NAMED(7), *p;
    const Tex *tex = (const Tex *)NAMED(0);
    int i, k, n, shown = (naming.t - 6) >> 3 & 1, turning = naming.place != naming.at * 4, late = N_TURN - naming.t;
    Cmd *c;
    if (!menu_list()) return;
    c = cmd_new(8); c->xa = 144; c->ya = 8; c->xc = 303; c->yc = 207;
    for (n = pass[0], pass++; n; n--, pass += 3) {
        i = (naming.t % 1300 - pass[0]) >> 1;
        if (i < 0 || i >= way[0]) continue;
        p = way + 1 + (pass[2] * way[0] + i) * 3;
        k = tex[pass[1]].w * p[2] >> 12; i = tex[pass[1]].h * p[2] >> 12;
        if (k > 1 && i > 0) name_pic(pass[1], -1, p[0] - k / 2 + 1, p[1] - i + 1, k, i, 2 | pass[2]);
    }
    if (naming.t > 10 && !naming.over) for (k = 64; k >= 0; k--) for (n = 0; n < 2; n++) {     /* from the back to the front, both sides */
        int slot = n ? 128 - k : k, letter = slot + naming.place, back = k > 22, w, h, y;
        if (n && (!k || k == 64)) continue;
        if (letter & 3) continue;
        letter = ((letter >> 2) - 1) & 31;                                    /* ED comes first, then A */
        if (!k && !turning && !shown && late <= 0) continue;
        p = circle + slot * 4;
        w = p[2] * tex[letter].w >> 4; h = p[3] * tex[letter].h >> 4; y = p[1];
        if (late > 0) y -= late * (5 + (y - 87) * 12 / 47) >> 4;                /* the circle comes down and tilts */
        if (w < 1) continue;
        name_pic(letter, back ? 2 : !k && !turning && late <= 0, p[0] - w / 2 + 1, y - h / 2, w, h, back ? 3 : 0);
    }
    if (naming.goal > 20 && naming.goal < 31) name_pic(N_COURSE + naming.goal - 21, -1, 164, 47, 0, 0, 0);
    for (i = 0; i < 3; i++) name_pic(crew[4 * i], -1, crew[4 * i + 1], crew[4 * i + 2], 0, 0, 0);
    for (i = 0; naming.time[i]; i++) name_pic(N_SMALL + naming.time[i] - '!', -1, 168 + 8 * i, 84, 0, 0, 0);
    for (i = 0; i < 3; i++) {
        k = naming.text[i];
        if (i == naming.held && !naming.over) { k = (naming.at - 1) & 31; k = !shown ? ' ' : k < 26 ? 'A' + k : "!?.><\\"[k - 26]; }
        if (k > ' ') name_pic(N_SMALL + k - '!', -1, 248 + 8 * i, 84, 0, 0, 0);
    }
    cmd_new(0x8000);
    VDP1(0x02) = 3;
}

/* One field. NOW: buttons that went down, PAD: those held. Returns 1 when it is over. */
SMALL static int name_step(int now, int pad)
{
    const s16 *p = (const s16 *)NAMED(8), *pass = (const s16 *)NAMED(7);
    int i, t = ++naming.t, k = (naming.at - 1) & 31;
    i = (t + 1) / 20; if (i >= p[0]) i = p[0] - 1;
    if ((t + 1) % 20 == 0) { evening.from = (const u16 *)(p + 2) + 256 * i; evening.first = p[1]; }     /* menu_press() writes them in the next blanking */
    for (i = 0; i < pass[0]; i++) if (pass[1 + 3 * i] == t % 1300) sound_play(i % 3 ? i % 3 > 1 ? S_BLUE : S_PICKUP : S_TAXI);
    name_draw();
    if (naming.over) return t - naming.over >= N_REST + 60;
    i = 20 - (t < 30 ? 0 : (t - 30) / 60);
    if (t & 1) hud_clock(1, i < 0 ? 0 : i, 0);
    if (t <= N_TURN) { if (!(t & 1)) naming.place++; return 0; }     /* turns until ED is in front */
    if (naming.place != naming.at * 4) { if (!(t & 1)) naming.place += naming.dir; }
    else if (pad & (P_LEFT | P_RIGHT)) { naming.dir = pad & P_RIGHT ? 1 : -1; naming.at += naming.dir; }
    i = 0;
    if (now & P_B || (now & (P_A | P_C | P_START) && k == 30)) { if (naming.held) naming.text[--naming.held] = ' '; }        /* < */
    else if (now & (P_A | P_C | P_START)) {
        if (k == 31) i = 1;
        else { naming.text[naming.held++] = k < 26 ? 'A' + k : "!?. "[k - 26]; i = naming.held == 3; sound_play(i ? S_HORN2 : S_HORN); }
    }
    if (i || t >= N_TIME) {
        for (i = naming.held; i < 3; i++) naming.text[i] = '-';
        naming.over = t; clear_rows(0, 4);
    }
    return 0;
}

SMALL static void say_car(int n, int gears)          /* its name, and then the line for the gear boards; Virtua Formula has no name line */
{
    if (n < 8) { say_line((void *)SAY_MEM, SAY_CARS + n, timer()); if (gears) say_then(SAY_GEARS); }
    else if (gears) say_line((void *)SAY_MEM, SAY_GEARS, timer());
    else say_stop();
}

static int song_stays;                              /* after a race its last song plays through the loading */

SMALL static void menu(int songs)
{
    static const char PICK_CAR[] = "PLAYER 2, PICK A CAR", PICK_GEARS[] = "PLAYER 2, PICK GEARS", NO_TITLE[] = "                    ";
    static const char *const label[] = { "COURSE", "CLOCK", "SONG", "FPS", "PLAYER 1", "PLAYER 2", "SOUND TEST", "START THE RACE" };
    enum { TITLE, CALLING, MODE, CARS, GEARS, POSE, OPTIONS, SECOND, WAITING, SOUNDS, TABLE, NAMING, ROUTES, RECORDS, PORTRAIT } at = TITLE;
    static u8 loaded;
    int calls = 0, welcome = 0, told = 0, talk = 0, leaving = 0;  /* welcome: fields until the announcer says it */
    u16 old = 0xFFFF, now;
    int i, row = 7, t = 0, idle = 0, kept = 1, bright = 255, dim = 0, shown = -1, playing = !song_stays ? T_NONE : way_goal ? T_GOAL : T_NONE - 1;
    video_init();
    set_fade(255);
    if (!song_stays) music_play(T_NONE);
    song_stays = 0;
    loading_open("|IDLE.BIN|MENU.BIN|BOARD.BIN|POSE.BIN|RING.BIN|TITLE.BIN|TITLE2.BIN|SAYM.BIN|SAYB.BIN|");
    load("IDLE.BIN", STAGE_MEM); mode_load();
    load("MENU.BIN", TEX_MEM); load("BOARD.BIN", BOARD_MEM); load("POSE.BIN", POSE_MEM); load("RING.BIN", RING_MEM); load("TITLE.BIN", TITLE_MEM);
    load("TITLE2.BIN", CAR_MEM); load("SAYM.BIN", SAY_MEM); load("SAYB.BIN", SAY_WIDE);
    if (way_new) {
        char name[] = "CLOSE0.BIN";
        name[5] += map_side();
        load(name, STAGE_MEM);
    }
    loading_close();
    copy32(VDP1_VRAM + 0x4000, RING(7), RING_AT[8]);
    music_step();                                   /* there is no other chance for a while */
    if (way_new) copy32(VDP1_VRAM + CLOSE_TEX, CLOSE(7), CLOSE_AT[8]);
    music_step();
    if (!loaded) {
        loaded = 1; save_load(); tour = save.pad & 1; lock30 = save.pad >> 1 & 1; swapped[0] = save.pad >> 2 & 1; swapped[1] = save.pad >> 3 & 1;
        manual = save.manual; manual2 = save.pad >> 7; easy = save.easy > 2 ? 0 : save.easy; players = save.two > 2 ? 0 : save.two; two = players == 1; chosen = save.by; chosen2 = save.by2;
#ifdef NINTH_TEST                                    /* test: 1 alone, 2 in split screen */
        chosen = 8; chosen2 = 8; players = two = NINTH_TEST > 1; tour = manual = 0;
#endif
#if defined FAKE && defined CAR_NUMBER
        two = players = 1; chosen = CAR_NUMBER; chosen2 = (chosen + 3) & 7;
#endif
        if (songs) music = save.music % songs;
    } else if (tour) save_store();                  /* a new best time */
    set_fade(255);
    VDP2(0x10) = 0x44FE; VDP2(0x12) = 0xEEEE;       /* first two banks: one picture of 256 colours */
    VDP2(0x14) = 0x44FE; VDP2(0x16) = 0xEEEE;
    VDP2(0x28) = 0x0012; VDP2(0x3C) = 0x0010; VDP2(0x9A) = 0;
    VDP2(0xF0) = VDP2(0xF2) = VDP2(0xF4) = VDP2(0xF6) = 0;      /* no sprites: their picture was never cleared */
    VDP2(0x20) = 0x0005;
    if (way_new) { at = ROUTES; t = -1; }
    else if (entry[0].ticks || entry[1].ticks) { at = NAMING; dim = 0; }
    for (;; t++) {
        int want, who_picks;
        if (at == NAMING && !naming.on && !name_next()) { at = TABLE; idle = 0; dim = 190; naming.loaded = 0; kept = save_store(); hud_print(11, 24, kept ? "  TIMES SAVED" : "CANNOT SAVE HERE"); }
        want = at == ROUTES ? 1 + map_side() : at == RECORDS ? 4 : at == PORTRAIT ? 5 : at == NAMING ? 6 : at <= MODE || at >= TABLE ? 0 : 3; who_picks = second ? chosen2 : chosen;
        if (want != shown) {
            if (want == 6) ; else if (want == 3) ring_open(who_picks); else if (want == 4) still_course(); else if (want == 5) { picture_open((const u8 *)STILL_FILE(3)); still.t = ring.lists = ring.asked = ring.since = 0; }
            else if (want) menu_picture(want); else { title_open(); if (at == MODE || at == CALLING) title.t = 100; }
            shown = want; bright = 200;
        }
        i = at == NAMING || (at == ROUTES && way_goal) ? T_GOAL : at == ROUTES ? T_MAP : want != 3 && at != MODE && at != CALLING ? T_NONE : at == SOUNDS ? test.tune : at == OPTIONS && row == 2 ? song_file(music, 0) : T_PICK;
        if (i != playing && songs) music_play(playing = i);
        board.on = at >= GEARS && at != SECOND; board.posing = board.on && at != GEARS; board.manual = second ? manual2 : manual;
        ring.waiting = at == WAITING;
        if (want == 3) ring_step(who_picks);
        if (want == 0) title_step(at == TITLE ? 1 : at == MODE ? 2 : 0);
        if (want == 4) still_record();
        if (want == 5) still_name();
        now = menu_press(&old);
        if (want == 3 && ring.near && now) ring.near = now = 0;     /* a button cuts the way in short, and does nothing else */
        talk = say_step(timer());
        if (now & P_B) leaving = 0;
        if (net.joined) {
            net.talk = talk != 0; net.tell = at == WAITING ? F_PICKED | F_READY : at > CARS ? F_PICKED : 0;
            net_menu();
            if (!net.heard) { net.joined = calls = 0; at = CALLING; dim = 190; welcome = 0; say_stop(); clear_rows(1, 26); now = 0; }
        }
        if (leaving) { if (!talk || now & (P_START | P_A | P_C)) break; now = 0; }  /* the race, once the announcer is done; a button cuts him short */
        if (welcome && !--welcome) say_line((void *)SAY_WIDE, SAY_WELCOME, timer());
        if (at == ROUTES && close.part == 4 && !told) { told = 1; say_line((void *)SAY_WIDE, SAY_MEET, timer()); say_then(SAY_SAME); }
        if (want == 3 || want == 0 || at >= NAMING) ring_show(want == 3 || (want && close.part == 2));
        if (want == 0) title_scroll();
        if (want > 3 && ring.lists == 4) sprites_on(1);
        i = want == 3 && ring.near ? 5 : 25;        /* the way in begins slowly, as in the arcade */
        if (bright > dim) bright = bright - i < dim ? dim : bright - i; else if (bright < dim) bright = bright + 25 > dim ? dim : bright + 25;
        if ((want >= 3 || !want) && ring.lists < 5) bright = 225;           /* dark until the sprites are there */
        if (want == 4 && still.t >= 150) bright = (150 - still.t) * 8; else if (want == 4 && still.n && still.t < 24) bright = (still.t - 24) * 10;     /* a white flash from one to the next */
        set_fade((want >= 3 || !want) && ring.lists < 5 ? 255 : bright);
        if (bright < 0) bright = 0;
        idle = now || pads[0] || pads[1] ? 0 : idle + 1;
        if (at == ROUTES) {
            i = t >= 0 && show_routes(t);
            if ((t > 40 && now) || i) { way_new = close.part = 0; VDP2(0x20) = 0x0005; R16(VDP2_VRAM + 0x7FFFE) = 0; idle = 0; at = TITLE; if (entry[0].ticks || entry[1].ticks) { at = NAMING; dim = 0; } }
        } else if (at >= RECORDS) {
            if (ring.lists >= 5) still.t++;
            hud_print(9, 22, t & 32 || ring.lists < 5 ? "                     " : "TURN THE IGNITION KEY");
            if (now) { at = TITLE; idle = 0; clear_rows(22, 22); }
            else if (at == PORTRAIT) { if (still.t > 150) { demo_on = 1; hud_print(9, 22, "                     "); goto leave; } }
            else {
                i = still.t;
                VDP2(0x70) = 360 - i * 3 / 2;
                if (i >= 180) {
                    if (still.n < 2) { still.n++; still.t = 0; still_course(); }
                    else { still.first = (still.first + 3) % 10; at = PORTRAIT; }
                }
            }
        } else if (at == NAMING) {
            if (ring.lists < 5) naming.t = 0;       /* the picture is not there yet */
            if (naming.over && naming.t - naming.over > N_REST) { bright = (naming.t - naming.over - N_REST) * 4; if (bright > 255) bright = 255; }
            if (name_step(now, pads[0] | pads[1])) {
                best_course(naming.best); naming.on = 0; evening.from = 0; set_fade(bright = 255); clear_rows(0, 27);
            }
        } else if (at == TABLE) {
            show_best(naming.mine, t);
            if (!now && !naming.mine && idle > IDLE * 2 / 3) { still_load(); at = RECORDS; dim = 0; }
            else if (now || (naming.mine && idle > 480)) { at = TITLE; dim = 0; idle = 0; naming.mine = ninth.ticks = 0; clear_rows(1, 26); }
        } else if (at == TITLE && idle > IDLE) {
            at = TABLE; dim = 190; idle = 0; clear_rows(3, 26);
        } else if (at == TITLE) {                   /* the code for Virtua Formula in the Mega Drive game: here it only plays its jingle */
            static const u8 code[7] = { P_LEFT >> 8, P_RIGHT >> 8, P_LEFT >> 8, P_RIGHT >> 8, P_B >> 8, P_C >> 8, P_A >> 8 };
            static u8 typed;
            if (now) {
                if (now >> 8 != code[typed]) typed = now >> 8 == code[0];
                else { if (typed++ > 4) now = 0; if (typed == 7) { typed = 0; say_line((void *)SAY_WIDE, SAY_CODE, timer()); } }
            }
            if (now & (P_START | P_A | P_C)) { at = MODE; say_line((void *)SAY_MEM, SAY_START, timer()); mode.wait = 4; }
        } else if (at == MODE) {
            i = now & (P_DOWN | P_RIGHT) ? 1 : now & (P_UP | P_LEFT) ? 2 : 0;
            if (i) { players = (players + i) % 3; mode.wait = 4; }
            if (mode.wait && ring.lists >= 5 && !--mode.wait) mode_hint(1);        /* the boards reach the screen later than text */
            if (now & (P_START | P_A | P_C)) {
                if (players == 2) { at = CALLING; dim = 190; calls = 0; net_join((timer() << 8) + t); } else { at = CARS; welcome = 90; }
            }
            else if (now & P_B) { at = TITLE; say_stop(); }
            two = players == 1;
            if (at != MODE) mode_hint(0);
        } else if (at == SECOND) {
            if (now & P_RIGHT) chosen2 = (chosen2 + 1) % CARS_ALL;
            if (now & P_LEFT) chosen2 = (chosen2 + CARS_ALL - 1) % CARS_ALL;
            if (now & (P_START | P_A | P_C)) {          /* the driver comes from the other side */
                at = GEARS; board.t = board.away = 0; board.step = manual2 ? 8 : 0; hud_print(10, 1, PICK_GEARS);
                say_car(chosen2, 0);
            }
            if (now & P_B) { at = OPTIONS; second = 0; dim = 190; hud_print(10, 1, NO_TITLE); }
        } else if (at == CALLING) {
            net_menu();
            hud_print(8, 9, "JOIN TWO CONSOLES WITH"); hud_print(8, 10, "A LINK CABLE, AND PICK"); hud_print(8, 11, "LINK PLAY ON BOTH.");
            hud_print(8, 14, net.heard ? "THE OTHER ONE IS THERE  " : cable.other ? "THE DISCS ARE NOT ALIKE " : t % 60 < 40 ? "WAITING FOR CHALLENGERS!" : "                        ");
            hud_print(8, 17, "B: BACK");
#ifdef LINK_TEST
            hud_print(12, 7, "LINK TEST 3"); link_show(19, 1);
#endif
            if (net.in.dice == net.out.dice) net.out.dice += timer();
            calls = net.heard && net.in.flags & F_HEARD && net.in.dice != net.out.dice ? calls + 1 : 0;
            if (calls > 30) { net.joined = 1; at = CARS; dim = 0; welcome = 90; clear_rows(6, 22); }     /* so the other surely hears of it */
            else if (now & P_B) { cable_close(); at = MODE; dim = 0; mode.wait = 4; clear_rows(6, 22); }
        } else if (at == WAITING) {
            hud_print(3, 26, "B: BACK");
            if (now & (P_START | P_A | P_C)) { say_stop(); talk = net.talk = 0; }
            calls = !talk && (net.in.flags & (F_HEARD | F_TALK | F_READY)) == (F_HEARD | F_READY) ? calls + 1 : 0;      /* both announcers finish */
            if (calls > 15) break;
            if (now & P_B && !calls) { at = OPTIONS; dim = 190; clear_rows(6, 26); }
        } else if (at == SOUNDS) {
            if (sound_test(now, songs)) { clear_rows(6, 22); at = OPTIONS; }
        } else if (at == CARS) {
            if (now & P_RIGHT) chosen = (chosen + 1) % CARS_ALL;
            if (now & P_LEFT) chosen = (chosen + CARS_ALL - 1) % CARS_ALL;
            if (now & (P_START | P_A | P_C)) { at = GEARS; board.t = board.away = 0; board.step = manual ? 0 : 8; welcome = 0; say_car(chosen, players != 1); }
            if (now & P_B) { if (net.joined) { cable_close(); net.joined = 0; clear_rows(1, 1); } at = MODE; welcome = 0; say_stop(); mode.wait = 4; }
        } else if (at == GEARS) {                   /* as in the arcade: left or right, then the pedal */
            i = now & P_RIGHT ? 1 : now & P_LEFT ? 0 : board.manual;
            if (i != board.manual) { if (second) manual2 = i; else manual = i; board.step = board.away = 0; }
            if (now & (P_START | P_A | P_C)) {
                at = POSE; board.t = 32;
                if (second) {                       /* two players hear about Sega once, when all is chosen, as in the arcade */
                    hud_print(10, 1, NO_TITLE);
                    if (talk) say_then(SAY_GEARS); else say_line((void *)SAY_MEM, SAY_GEARS, timer());
                }
            }
            if (now & P_B) { at = second ? SECOND : CARS; if (second) hud_print(10, 1, PICK_CAR); }
        } else if (at == POSE) {                    /* nothing in front of it until his cap has jumped three times, and a quarter of a second more; a button skips that */
            if (now & P_B) { at = GEARS; if (second) { hud_print(10, 1, PICK_GEARS); say_stop(); } }
            else if (now & (P_START | P_A | P_C) || board.t >= 32 + POSE_TIME) {
                if (second) leaving = 1; else if (!leaving) { at = OPTIONS; dim = 190; row = 7; }
            }
        } else {
            if (now & P_DOWN) row = (row + 1) & 7;
            if (now & P_UP) row = (row + 7) & 7;
            if (row == 5 && players != 1) row = now & P_UP ? 4 : 6;        /* player 2 only where there is one */
            i = now & P_RIGHT ? 1 : now & P_LEFT ? -1 : row < 6 && now & (P_A | P_C) ? 1 : 0;
            if (i && row == 0) tour ^= 1;
            if (i && row == 1 && !NET_GUEST) easy = (easy + 3 + i) % 3;   /* to the right: easy, medium, arcade */
            if (i && row == 2 && songs) { music = (music + songs + i) % songs; }
            if (i && row == 3) lock30 ^= 1;
            if (i && (row == 4 || row == 5) && !analog[row - 4].kind) swapped[row - 4] ^= 1;
            if (players == 2) tour = 0;             /* the cable knows only forks */
            for (i = 0; i < 8; i++) {
                int y = 6 + 2 * i - (i > 5 && players != 1 ? 2 : 0), k = i & 1, kind = NET_GUEST ? net.in.kind : easy;
                if (i == 5 && players != 1) continue;
                hud_print(5, y, i == row ? ">" : " "); hud_print(7, y, label[i]);
                if (i < 6) {
                    hud_print(16, y, "                        ");
                    hud_print(16, y, i > 3 ? analog[k].kind == K_3D ? "3D CONTROL PAD" : analog[k].kind ? "ARCADE RACER" : swapped[k] ? "GEARS L, R  SONG Y, Z" : "GEARS Y, Z  SONG L, R" : i == 0 ? tour ? "SATURN MODE" : "ARCADE MODE" : i == 1 ? kind == 1 ? "EASY" : kind ? "MEDIUM" : "ARCADE" : i == 3 ? lock30 || players == 2 ? pal ? "25, LOCKED" : "30, LOCKED" : pal ? "50" : "60" : song[music]);
                }
            }
            tour_best();
            if (row == 6 && now & (P_A | P_C)) { clear_rows(6, 22); at = SOUNDS; test.tune = T_NONE; continue; }
            if ((now & P_START) || (row == 7 && now & (P_A | P_C))) {
                if (!players) { if (!talk) break; leaving = 1; at = POSE; dim = 0; clear_rows(6, 22); continue; }
                if (players == 2) { clear_rows(6, 22); at = WAITING; dim = calls = 0; continue; }
                at = SECOND; second = 1; dim = shown = 0;       /* the way in again, for the other player's car */
                clear_rows(6, 22);
                hud_print(10, 1, PICK_CAR); continue;
            }
            if (now & P_B) { at = GEARS; board.t = 26; board.step = 8; dim = 0; clear_rows(6, 22); }
        }
    }
    save.manual = manual; save.easy = easy; save.two = players; save.by = chosen; save.by2 = chosen2; save.music = music; save.pad = tour | lock30 << 1 | swapped[0] << 2 | swapped[1] << 3 | manual2 << 7;
    save_store();                                   /* the options too, if they changed */
    entry[0].ticks = entry[1].ticks = 0;
    if (at == WAITING) {
        net.joined = net.tell = net.quiet = 0;
        net_mate(net.in.by);
    }
    net.alone = linked;
leave:
    second = 0;
    say_stop();
    music_play(T_NONE);
}

/* Link play: MATEn.BIN has the other player's car from each height (hills.py). It takes the place of the rivals in the car file, who do not race then:
   straight and turning lie together, turning hard further back (convert_car.py). */
SMALL static void mate_pictures(void)
{
    char name[] = "MATE0.BIN";
    const u32 *size = (const u32 *)TEX_MEM;
    const Tex *a = (const Tex *)(size + 2);
    const CarView *v = (const CarView *)(a + 18);
    CarView *w = (CarView *)&other_view[0][0];
    int first = w->tex, i;
    Tex *b = (Tex *)CAR(info) + first;
    u32 at[2] = { b[0].lut, b[2].lut };
    name[4] += net.look; load(name, TEX_MEM);
    copy32((u32)CAR(tex) + at[0], v + 18, size[0]); copy32((u32)CAR(tex) + at[1], (const u8 *)(v + 18) + size[0], size[1]);
    for (i = 0; i < 18; i++, a++, b++, v++, w++) {
        *b = *a; b->addr += at[i % 3 == 2]; b->lut += at[i % 3 == 2];
        *w = *v; w->tex = first + i;
    }
}

SMALL static void load_car(int n)                         /* for the player at hand; the engine sound is always the first player's */
{
    char name[] = "CAR0.BIN", high[] = "HILL0.BIN";
    name[3] += n;
    if (two) { name[0] = 'D'; name[1] = 'U'; name[2] = 'O'; }
    car_mem = DUO_MEM(who); party_mem = SHOW_MEM(who);
    load(name, car_mem);
    if (!who) {
        char engine[] = "ENG0.BIN";                 /* its engine: two sound heads and their samples */
        u32 size;
        engine[3] += n;
        size = load(engine, TEX_MEM);
        sound_engine((const void *)TEX_MEM, size);
    }
    car_count = CAR(count); car_anim = CAR(anims); crash_rows = CAR(rows); gears = CAR(gears); others = CAR(others); other_view = CAR(views);
    if (linked) mate_pictures();
    CAR_VRAM = (who ? foe.vram : 0x80000) - car->tex_bytes;
    copy32(VDP1_VRAM + CAR_VRAM, CAR(tex), car->tex_bytes);
    if (!two) {
        char crew[] = "THROW0.BIN";
        crew[5] += n; load(crew, THROW_MEM);
        copy32(TEX_MEM, (const u8 *)CAR(tex) + throw->to, throw->bytes); copy32(KEPT, (const void *)TEX_MEM, throw->bytes);
    }
    high[4] += n; if (two) { high[1] = 'A'; high[3] = 'F'; }
    load(high, (u32)CAR(tex));
    seen_as[who].of = seen_as[who + 2].of = seen_as[who].next = 0;
    act.on = act.done = 0;
}

SMALL static void load_cars(void)
{
    who = 0;
    load_car(chosen);
    if (two) { trade(); load_car(chosen2); trade(); }
}


int dbg[4];
/* The demo race, while nobody plays: each car in turn on a road of its own, with three hints (convert_demo.py), timed as in the arcade */
#define DEMO_MEM 0x002ED000                         /* DEMO.BIN, behind the longest .TEX of these stages */
#define DEMO_AT ((const u32 *)DEMO_MEM)
#define DEMO(n) ((const void *)(DEMO_MEM + DEMO_AT[n]))
#define DEMO_CELL(bank, c) ((c) ? (u32)(bank)[(((c) >> 12) - 1) * 16] << 16 | (HUD_CHR / 32 + ((c) & 0xFFF)) : HUD_BLANK)
enum { DEMO_END = 630 };                            /* 1/30 s */

SMALL static int demo_start(void)                   /* returns the stage */
{
    static const u8 road[8] = { 14, 3, 16, 11, 25, 1, 12, 7 };
    u8 *k = demo.keep;
    k[0] = chosen; k[1] = two; k[2] = manual; k[3] = want_rivals; k[4] = route; k[5] = foe.autodrive; k[6] = autodrive;
    chosen = demo.by; demo.by = (demo.by + 1) % CARS_ALL;
    two = manual = want_rivals = gear = net.alone = 0; autodrive = 1; demo.t = demo.page = 0;
    return road[chosen & 7];
}

SMALL static void demo_end(void)
{
    const u8 *k = demo.keep;
    chosen = k[0]; two = k[1]; manual = k[2]; want_rivals = k[3]; route = k[4]; foe.autodrive = k[5]; autodrive = k[6];
    demo_on = way_new = 0;
    set_fade(255); sound_quiet();
    fill32(VDP2_VRAM + HUD_MAP, HUD_BLANK, 0x2000);
    music_hold();
    hud_load();                                     /* the lettering again */
}

/* The letters that run through the radio's display, six at a time */
SMALL static void demo_radio(int step)
{
    const u32 *top = DEMO(2), *base = (const u32 *)((const u8 *)top + 8 + 192 + 2240);
    const u16 *font = DEMO(4);
    const u8 *text = DEMO(5);
    int n, i, k, x, ink = top[1] & 15;
    for (n = 0; text[n] != 255; n++) ;
    for (i = 0; i < 128; i++) R32(VDP2_VRAM + HUD_CHR + 64 * 32 + i * 4) = base[i];
    for (k = 0; k < 6; k++) {
        int c = step - 5 + k;
        if (c < 0 || c >= n || !text[c]) continue;
        for (i = 0; i < 11; i++) for (x = 0; x < 16; x++) if (font[text[c] * 11 + i] >> (15 - x) & 1) {
            int px = 10 * k + x, py = 5 + i, sh = 28 - (px & 7) * 4;
            u32 at = VDP2_VRAM + HUD_CHR + 64 * 32 + ((py >> 3) * 8 + (px >> 3)) * 32 + (py & 7) * 4;
            if (px < 64) R32(at) = (R32(at) & ~(15u << sh)) | (u32)ink << sh;
        }
    }
}

SMALL static void demo_hud(void)
{
    int t = demo.t, page = t < 20 ? 0 : t < 198 ? 1 : t < 214 ? 0 : t < 392 ? 2 : t < 410 || t > DEMO_END + 8 ? 0 : 3, x, y;
    if (page != demo.page) {
        demo.page = page; demo.hand = demo.said = -1;
        for (y = 0; y < 22; y++) hud_print(0, y, "                                        ");
        if (page) {
            const u32 *top = DEMO(page - 1);
            const u16 *bank = (const u16 *)(top + 2), *cell = bank + 96;
            for (y = 0; y < 6; y++) for (x = 1; x < 16; x++) R16(VDP2_CRAM + (bank[y * 16] * 16 + x) * 2) = bank[y * 16 + x];
            copy32(VDP2_VRAM + HUD_CHR + 64 * 32, cell + 1120, top[0]);
            for (y = 0; y < 22; y++) for (x = 0; x < 40; x++, cell++) HUD_AT(x, y)[0] = DEMO_CELL(bank, *cell);
        }
    }
    if (page == 3) {
        int hand = (t - 410) / 10 % 6, said = (t - 410) / 5 % 42;
        if (hand != demo.hand) {
            const u16 *bank = (const u16 *)((const u32 *)DEMO(2) + 2), *cell = (const u16 *)DEMO(3) + hand * 168;
            demo.hand = hand;
            for (y = 0; y < 12; y++) for (x = 0; x < 14; x++, cell++) HUD_AT(3 + x, 9 + y)[0] = DEMO_CELL(bank, *cell);
        }
        if (said != demo.said) demo_radio(demo.said = said);
    }
    hud_print(9, 22, t & 16 || t > DEMO_END + 8 ? "                     " : "TURN THE IGNITION KEY");
}

/* COUNTS: a build whose pause screen says how many pictures were late (build.py --counts) */
#ifdef COUNTS
#define COUNT(x) do { x; } while (0)
static FAR struct { int shown, fields, cpu, vdp1; u16 late[31]; } pace;       /* since the race began: pictures, 1/60 s, how often which chip was late, and 1/60 s lost in each stage */
#else
#define COUNT(x) do { } while (0)
#endif

/* Start during a race, on either pad. Returns 1 to leave the race. Everything stands still: the picture stays, darker. */
SMALL static int pause_race(void)
{
    enum { X = 10, Y = 10, W = 20,
#ifdef COUNTS
        H = 13 };
#else
        H = 7 };
#endif
    u32 under[W * H];                               /* what the plates of the race have there */
    int i, leave = 0;
    u16 old = 0xFFFF, now;
    while (VDP2(0x04) & 8) ;
    VDP1(0x00) = 0;                                 /* no clearing: the picture stays */
    sound_quiet(); say_stop();
    music_pause(0);
    for (i = 0; i < W * H; i++) { under[i] = *HUD_AT(X + i % W, Y + i / W); *HUD_AT(X + i % W, Y + i / W) = HUD_BLANK; }
    set_fade(130);
    hud_print(17, 11, "PAUSE");
#ifdef COUNTS
    {   /* pictures shown of those there was time for, who was late: the processor or the sprite chip, and the four worst stages */
        char b[24], *p = put_num(b, pace.shown, 6, ' ');
        int k, below = 0x10000 << 5;
        for (i = 0; i < 4; i++) *p++ = " OF "[i];
        p = put_num(p, pace.fields, 6, ' '); *p = 0; hud_print(12, 17, b);
        p = put_num(b, pace.cpu, 5, ' '); *p = 0; hud_print(10, 18, "CPU"); hud_print(13, 18, b);
        p = put_num(b, pace.vdp1, 5, ' '); *p = 0; hud_print(20, 18, "VDP1"); hud_print(24, 18, b);
        for (k = 0; k < 4; k++) {
            int most = 0;
            for (i = 0; i < 31; i++) { int v = pace.late[i] << 5 | i; if (pace.late[i] && v < below && v > most) most = v; }
            if (!most) break;
            below = most;
            p = put_num(b, course[most & 31].at, 2, ' '); *p = 0; hud_print(10, 19 + k, b); hud_print(13, 19 + k, course[most & 31].name);
            p = put_num(b, most >> 5, 4, ' '); *p = 0; hud_print(26, 19 + k, b);
        }
    }
#endif
    for (;;) {
        hud_print(13, 13, leave ? "  CARRY ON     " : "> CARRY ON     ");
        hud_print(13, 15, leave ? "> TITLE SCREEN" : "  TITLE SCREEN");
        while (VDP2(0x04) & 8) ;
        while (!(VDP2(0x04) & 8)) ;
        if (linked) { net_listen(0); net_tell(C_RACE); if (linked && !(net.pauses & 1)) { leave = 0; break; } }
        now = pad_read() | pads[1]; i = now & ~old; old = now;
        if (reset_asked) { leave = 1; break; }
        if (i & (P_UP | P_DOWN)) leave ^= 1;
        if (i & P_START) { leave = 0; break; }
        if (i & (P_A | P_C)) break;
    }
    net.pauses += net.pauses & 1;
    for (i = 0; i < W * H; i++) *HUD_AT(X + i % W, Y + i / W) = under[i];
    if (leave) return 1;
    set_fade(0);
    music_pause(1);
    return 0;
}

/* Once per frame of a race */
SMALL static void say_race(void)
{
    static int over;
    say_step(timer());
    if (go_wait && go_wait < START_WAIT) {
        if (!go_said) { go_said = 1; say_line((void *)SAY_MEM, SAY_NUMBER + (linked && net.guest), timer()); }
        if (go_said == 1 && go_wait <= START_WAIT - 65) { go_said = 2; music_play(T_LINE_UP); }
        if (go_said == 2 && go_wait <= 30) { go_said = 3; say_line((void *)SAY_MEM, SAY_READY, timer()); }
    }
    if (!time_up) over = 0;
    else if (!over && !finished) { over = 1; say_line((void *)SAY_MEM, SAY_OVER, timer()); }
}

/* Only at 60 pictures a second, and only where the sprite chip would be late: rows of cliffs or trees stand behind each other. Every other one
   can go if the one before it and the one behind it cover nearly all of its place. Which ones depends on their place on the road, or they
   would flicker. */
#ifndef BUDGET
#define BUDGET 170000                               /* what the chip gets done in time, in dots */
#endif
#ifndef SHOWS
#define SHOWS 1200                                  /* dots that may change where one is left out, and where that is not enough */
#define SHOWS_MORE 3000
#endif
typedef struct { int x0, y0, x1, y1; } Part;
static int dots(const Part *p) { return p->x1 < p->x0 || p->y1 < p->y0 ? 0 : (p->x1 - p->x0 + 1) * (p->y1 - p->y0 + 1); }

static int part_of(const Cmd *c, Part *b)           /* what is on the screen */
{
    int kind = c->ctrl & 15;
    b->x0 = c->xa; b->y0 = c->ya;
    if (kind == 0) { b->x1 = b->x0 + (c->size >> 8) * 8 - 1; b->y1 = b->y0 + (c->size & 255) - 1; }
    else { b->x1 = c->xc; b->y1 = c->yc; }
    if (b->x0 < 0) b->x0 = 0;
    if (b->y0 < 0) b->y0 = 0;
    if (b->x1 > 319) b->x1 = 319;
    if (b->y1 > 223) b->y1 = 223;
    return kind > 4 ? 0 : dots(b);
}

static Part both(const Part *a, const Part *b)
{
    Part p;
    p.x0 = a->x0 > b->x0 ? a->x0 : b->x0; p.x1 = a->x1 < b->x1 ? a->x1 : b->x1;
    p.y0 = a->y0 > b->y0 ? a->y0 : b->y0; p.y1 = a->y1 < b->y1 ? a->y1 : b->y1;
    return p;
}

/* The chip's time for a picture of so many dots: a line costs about 12 more, and it reads the dots that are left out of a line, too. */
static int cost_of(const Cmd *c, const Part *b, int size)
{
    int lines = b->y1 - b->y0 + 1, skipped = (c->ctrl & 15) == 1 ? (c->size >> 8) * 8 - (c->xc - c->xa + 1) : 0;
    return size + lines * 12 + (skipped > 0 ? skipped * lines >> 1 : 0);
}

static int crowded;                                 /* pictures since the chip was late, counting down: with two players the processor has no time to look at every picture */
static void thin_out(void)
{
    const int budget = BUDGET / 5 * UNITS, shows = SHOWS >> two, shows_more = SHOWS_MORE >> two;
    static int lean, more;                          /* pictures for which it goes on */
    struct { int kind; Cmd *c; Part near, at; } row[8];     /* the newest of each kind, and the one before it; with two players, of each view */
    int i, k, n = 0, sum = 0, saved = 0, size;
    for (i = 3; i < ncmd; i++) {
        Part b;
        sum += 60;
        if ((k = part_of(&cmds[i], &b))) sum += cost_of(&cmds[i], &b, k);
    }
    if (sum > budget) lean = 90; else if (lean && sum < budget - budget / 8) lean--;
    if (!lean) { more = 0; return; }
    for (i = ncmd - 1; i > 3; i--) {                /* from near to far */
        Cmd *c = &cmds[i], *was;
        Part b, p, q;
        if (!c->pad || !part_of(c, &b)) continue;
        if (two) { if (c->pad >> 10 & 1) { if (b.y0 < 112) b.y0 = 112; } else if (b.y1 > 111) b.y1 = 111; }
        if (!dots(&b)) continue;
        for (k = 0; k < n && row[k].kind != c->pad; k++) ;
        if (k == n) { if (n < 8) { row[n].kind = c->pad; row[n].c = 0; row[n++].at = b; } continue; }
        was = row[k].c;                             /* stands between NEAR and this one; 0: nothing before it */
        if (was && (size = dots(&row[k].at)) > 1000 >> two) {
            int d = c->grda - was->grda;
            p = both(&row[k].at, &row[k].near); q = both(&row[k].at, &b);
            size -= dots(&p) + dots(&q); p = both(&p, &q); size += dots(&p);
            if (d > 0 && was->grda / d & 1 && size < (more ? shows_more : shows)) {
                was->ctrl |= 0x4000; saved += cost_of(was, &row[k].at, dots(&row[k].at));
                row[k].at = row[k].near;            /* NEAR stays the one before it */
                c = 0;                              /* and this one stays */
            }
        }
        row[k].near = row[k].at; row[k].at = b; row[k].c = c;
    }
    if (sum - saved > budget) more = 90; else if (more && sum < budget) more--;
}

/* 60 pictures a second: the newest list and lines go to where nothing is being shown or drawn from. */
#define TABLE(n) (LINETAB + (n) * 0x2000 + ((n) > 1) * 0x2000)       /* the sky's colours lie between */
COLD static void send_picture(const View *v)
{
    if (!fast) return;
    if (!two) thin_out(); else if (crowded) { crowded--; thin_out(); }
    list_at ^= 1; table_at = table_at == 2 ? 0 : table_at + 1;
    copy32(VDP1_VRAM + LIST(list_at), cmds, ncmd * 32);
    copy32(VDP2_VRAM + TABLE(table_at), v->line, sizeof v->line);
    if (two) copy32(VDP2_VRAM + TABLE(table_at) + 0x1000, v->back, sizeof v->back);
}

/* Waits until the sprite chip is done, and swaps. If it is done before the blanking, the buffer is cleared for nothing during the blanking.
   If not, there is still time for the swap during most of it, but then the list has to clear the buffer. Returns the fields since *LAST. */
COLD static int swap_fast(int drawing, u16 *last)
{
    int t, n, clean = 0, ready, blank = 1, was, late = (u16)(timer() - *last) >= field + room;       /* late: the processor was */
    for (;;) {
        was = blank; blank = VDP2(0x04) & 8;
        t = (u16)(timer() - *last); for (n = 0; t >= field; n++) t -= field;
        ready = !drawing || VDP1(0x10) & 2 || n > 15;
        if (!blank) {
            if (ready && !clean && !link.state && t > field / 4 && t < field - 150) { VDP1(0x00) = 8; VDP1(0x02) = 3; clean = 1; }
            continue;
        }
        if (t > field / 2) n++;                     /* the timer and the fields do not quite agree: */
        if (!was || t > field / 2) *last += t - (t > field / 2) * field, t = 0;      /* the blanking begins now */
        if (!n) continue;
        if (clean) break;
        if (ready && t < (turn.t ? 160 : room)) { VDP1(0x02) = 3; break; }      /* the colours of the next stage need half of the blanking */
    }
    R16(VDP1_VRAM + LIST(list_at) + 32 + 2) = (LIST(list_at) + (clean ? 3 : 2) * 32) >> 3;
    R16(VDP1_VRAM + 2) = LIST(list_at) >> 3; R16(VDP1_VRAM) = 0x5000;
    *last = timer() - t;
    if (n > 1 && !late) crowded = 90;
    if (n > 1) COUNT(if (late) pace.cpu++; else pace.vdp1++);
    return n;
}

COLD static void game(void)
{
    u16 pad, old_pad = 0, old_pad2 = 0, last, now;
    int songs, cur = 0, i, due = 0, steps, drawing = 0, next = 0, fresh = 1, slowest;
    video_init();
    sound_init();
    while (!cd_load("SOUND.BIN", (void *)0x25A00000, 0)) ;
    songs = music_init();
    while (!cd_index()) ;
    hud_load(); say_stop();
    if (songs) songs = CHOICES;
#ifdef MUSIC
    music = MUSIC;                                  /* test: this song */
#endif
#if (defined DEBUG || defined PICK) && !defined FROM_MENU
#ifdef TWO
    two = 1;
#endif
#ifdef CAR_NUMBER
    chosen = CAR_NUMBER; chosen2 = (chosen + 1) & 7;
#endif
#ifdef MANUAL
    manual = 1;
#endif
    load_cars();
    VDP2(0x20) = 0x0004;                            /* test build: L adds 1, R adds 10, A starts there */
    for (old_pad = 0xFFFF;;) {
        char b[3] = { '0' + next / 10, '0' + next % 10, 0 };
        while (VDP2(0x04) & 8) ;
        while (!(VDP2(0x04) & 8)) ;
        pad = pad_read(); set_fade(0);
        hud_print(10, 10, b);
        if (pad & ~old_pad & P_L) next = (next + 1) % 31;
        if (pad & ~old_pad & P_R) next = (next + 10) % 31;
        if (pad & ~old_pad & P_A) break;
        old_pad = pad;
    }
    time_left = 3000;
    goto new_stage;
#endif
#ifdef FAKE                                         /* test: as if a race had just ended */
    for (i = 0, stage = 0; ; i++) { way[i] = stage; way_end = i; if (i == 5 || i == FAKE >> 5) break; stage = FAKE >> i & 1 ? course[stage].right : course[stage].left; }
    way_goal = way_end == 5; way_new = 1; stage = 0;
    entry[0].ticks = 8000 + FAKE; entry[0].by = FAKE & 7; entry[0].goal = 23;
    if (two) entry[1] = entry[0], entry[1].ticks += 40;
#endif
from_title:
    while (VDP2(0x04) & 8) ;
    VDP1(0x00) = 0; fast = 0;
    net_leave();
    reset_asked = 0;
    menu(songs);
    next = demo_on ? demo_start() : 0;
    if (!demo_on) {
        char all[] = "|CAR0.BIN|ENG0.BIN|THROW0.BIN|SAYR.BIN|STAGE00.BIN|STAGE00.TEX|WORDS.BIN|", pair[] = "|DUO0.BIN|DUO0.BIN|ENG0.BIN|SAYR.BIN|STAGE00.BIN|PAIR00.BIN|WORDS.BIN|";
        all[4] += chosen; all[13] += chosen; all[24] += chosen; pair[4] += chosen; pair[13] += chosen2; pair[22] += chosen;
        loading_open(two ? pair : all);
    }
    radio.words = radio.cars = 0; load_cars(); if (!demo_on) { load("SAYR.BIN", SAY_MEM); load("WORDS.BIN", VDP2_VRAM + WORDS_AT); }
    cmd_spare = two || linked ? 12 : 0;
    link.state = L_NO; tick = speed = foe.speed = 0; old_pad = old_pad2 = 0xFFFF;
    helped[0] = helped[1] = 0;
new_stage:
#ifdef START_AT                                     /* test: from the menu into this stage (START_AT=test_at[0]: patched into the program, see ends.sh) */
    if (!demo_on) { next = START_AT; time_left = 3000; time_up = 0; tick = 1; }
#endif
    fast = 0;
    load_stage(next);
    game_reset();
    if (demo_on) { while (!cd_load("DEMO.BIN", (void *)DEMO_MEM, 0)) ; speed = 40000; time_up = extended = 0; }
#ifdef GOAL                                         /* test: just before the goal, in place GOAL */
    if (LAST) { car_pos = (road_end - 40) << 15; speed = 40000; place = GOAL; if (two) { foe.car_pos = car_pos - (30 << 15); foe.speed = speed; } else stream_textures(car_pos >> 15, 1 << 22); }
#endif
#ifdef ALONE                                        /* test: with GOAL, one player gets there and the other (0: the first) runs out of time */
    if (two) { if (ALONE) { foe.speed = 0; foe.car_pos -= 60 << 15; } else { foe.car_pos = car_pos; car_pos -= 90 << 15; speed = 0; } time_left = 150; }
#endif
#ifdef NEAREND                                      /* test: shortly before the fork */
    car_pos = (road_end - NEAREND) << 15; speed = 40000; if (two) { foe.car_pos = car_pos - (30 << 15); foe.speed = speed; } else stream_textures(car_pos >> 15, 1 << 22);
#endif
    if (!two) stream_textures(0, 1 << 20);
    lap_load(); if (go_wait) flag_load(); copy32(VDP1_VRAM + ARROW, arrow_data, 1440 + 96);
    due = behind = 0; fresh = 1; drawing = 0; fade = 255; fast = !linked && !lock30; slowest = fast ? 1 : 2; COUNT(if (!stage || demo_on) fill32((u32)&pace, 0, sizeof pace)); if (fast) VDP1(0x0A) = 0x5000 | (CLEARED - 1); keep_places(); cur = 0; mix.count = 0; effects_reset(); movers_reset();
#ifdef GOAL                                         /* test: the colours that the sky has by then */
    find_lead(); for (i = 0; i < 100; i++) { fade_colours(); fade_show(); }
#endif
    draw_both(&frame_tab[0]); send_picture(&frame_tab[0]);
    draw_both(&frame_tab[1]); send_picture(&frame_tab[1]);
    if (songs > 0) {
        music_play(demo_on || go_wait ? T_NONE : song_file(music, stage)); radio_tune();
        ticker[0].phase = ticker[1].phase = 0;
        if (!demo_on && !go_wait) ticker_start(music);
    }
    last_speed = speed; foe.last_speed = foe.speed;
    if (fast) { while (VDP2(0x04) & 8) ; while (!(VDP2(0x04) & 8)) ; }      /* swap_fast() counts from the beginning of a blanking */
    last = timer();
    for (;;) {
        const View *v;
        /* wait for the sprite chip, then swap at the next vertical blank */
        if (fast) { now = last; i = swap_fast(drawing, &now); }
        else {
            if ((u16)(timer() - last) >= 2 * field) COUNT(pace.cpu++);
            else {
                for (i = 0; drawing && !(VDP1(0x10) & 2) && i < 400000; i++) ;
                if ((u16)(timer() - last) >= 2 * field) COUNT(pace.vdp1++);
            }
            for (i = 0; drawing && !(VDP1(0x10) & 2) && i < 400000; i++) ;
            while ((u16)(timer() - last) < field + field / 4) ;     /* never faster than every other field */
            while (VDP2(0x04) & 8) ;
            VDP1(0x02) = 3;
            while (!(VDP2(0x04) & 8)) ;
            now = timer();
            i = ((u16)(now - last) + field / 2) / field;
        }
        due += i * UNITS; COUNT(pace.fields += i; pace.shown += i < slowest ? i : slowest; if (i > slowest) pace.late[stage] += i - slowest);      /* due: how far the game is behind, in 1/300 s; below 0: ahead */
        dbg[0] = i;                                 /* fields per frame */
        if (dbg[0] > slowest && tick > 5) dbg[1]++;               /* late frames so far */
        dbg[2] = car_pos >> 15;
        last = now;

        /* the sprites now on screen are from the frame before the newest one */
        v = &frame_tab[cur ^ 1];
        i = fast ? TABLE(table_at ? table_at - 1 : 2) : LINETAB;
        if (!fast) copy32(VDP2_VRAM + LINETAB, v->line, sizeof v->line);
        VDP2(0xA0) = i >> 17; VDP2(0xA2) = (i >> 1) & 0xFFFF;
        if (two) {                                  /* each half of the screen has its own bit of background */
            if (!fast) copy32(VDP2_VRAM + LINETAB + 0x1000, v->back, sizeof v->back);
            VDP2(0xA4) = (i + 0x1000) >> 17; VDP2(0xA6) = ((i + 0x1000) >> 1) & 0xFFFF; VDP2(0x9A) = 0x0606;
            VDP2(0x80) = 0; VDP2(0x84) = 0;
        }
        else { VDP2(0x80) = v->bg_x & 1023; VDP2(0x84) = v->bg_y; }
        VDP2(0x40) = (v->near * 4 + 2) << 8 | v->near * 4;
        VDP2(0x42) = (v->far * 4 + 2) << 8 | v->far * 4;
        if (drawing && fresh) {
            fade += (finished && all_over()) || (demo_on && demo.t > DEMO_END) ? 14 : -24;
            if (fade < 0) fade = 0;
            if (fade > 255) fade = 255;
            set_fade(fade);
        }
        if (!fast) copy32(VDP1_VRAM, cmds, ncmd * 32);
        if (fresh) { if (link.state < L_STAGE) { fade_show(); effects_show(); } turn_show(v); }      /* what the last step has changed */
        if (!two && fresh) car_colours((speed && beat & 2 ? 1 : 0) + (braking ? 2 : 0));
        VDP1(0x04) = 2;                             /* draws when the buffers swap, as blanking ends */
        if (drawing) VDP2(0x20) = turn.off ? 0x0005 : 0x0007;       /* layers on from the second frame */
        drawing = 1;

        if (due <= 0) {                             /* no step of the game: the same again, a field further on */
            pad_ask();
            if (!go_wait) music_step();
            fresh = 0; again = 1; behind = -due;
            cur ^= 1;
            halfway(1); draw_both(&frame_tab[cur]); halfway(0); send_picture(&frame_tab[cur]);
            continue;
        }
        if (!pads_asked) pad_ask();
        pad_take(); pad = pad_race(); again = 0;
        clear_off();
        if (reset_asked && !demo_on) { clear_end(); sound_quiet(); say_stop(); music_pause(0); goto from_title; }      /* A, B, C and Start: the title */
        if (demo_on) {
            u16 now = pad | pads[1];
            if ((now & ~old_pad) || (demo.t > DEMO_END && fade == 255)) { clear_end(); demo_end(); goto from_title; }
            old_pad = now; pad = 0; time_left = 9000; autodrive = 1;
        }
        if (DRIVES(pad, old_pad)) autodrive ^= 1;
        if (pad & P_LEFT) route &= ~(1 << course[stage].depth);
        if (pad & P_RIGHT) route |= 1 << course[stage].depth;
        if (two) {
            u16 now = pads[1] & ~old_pad2, drives = DRIVES(pads[1], old_pad2);
            old_pad2 = pads[1];
            if (now & P_START) pad |= P_START;
#ifdef DEBUG
            if (DRIVES(pad, old_pad)) foe.autodrive = autodrive;
#endif
#ifdef IDLE2
            foe.autodrive = 0;
#endif
            if (drives) foe.autodrive ^= 1;
        }
        if (linked && pad & ~old_pad & P_START && !fade) net.pauses++;
        if ((pad & ~old_pad & P_START && !fade) || (linked && net.pauses & 1)) {
            if (pause_race()) goto from_title;
            pad = pad_race(); old_pad = old_pad2 = 0xFFFF; last = timer(); due = STEP / 2;
        }
        if (songs > 0 && !demo_on && !winner && ((pad & ~old_pad) & (P_L | P_R))) {       /* another song, at any time */
            music = (music + ((pad & P_R) ? 1 : songs - 1)) % songs; ticker_start(music);
            if (!go_wait) { music_play(song_file(music, stage)); radio_tune(); if (music == RADIO) radio_talk(1); }
        }
        if (!demo_on) old_pad = pad;
        for (steps = 0; due > 0 && steps < 4; steps++) { keep_places(); game_step(pad); pull_step(); if (two) { trade(); game_step(pads[1]); SLOW2; pull_step(); trade(); players_touch(); find_lead(); } if (link.state != L_STAGE) movers_step(); if (link.state < L_STAGE) effects_step(); due -= STEP; }
        if (due > 0) due = 0;
        net_listen(steps);
        for (i = 0; i <= two; i++) {
            if (autodrive && !TEST && !HELPED_OK) helped[who] = 1;
            state_time = finished && speed ? 0 : state_time + steps;
            if (!finished && LAST && (car_pos >> 15) >= road_end + 14) {
                finished = 1; state_time = 0; next = 0; sound_play(S_CROWD);
#ifdef PATCHED
                place = test_at[3];
#endif
                if (!winner && !demo_on) say_line((void *)SAY_MEM, SAY_WELL, timer());
                if (!helped[who]) { entry[who].ticks = tick; entry[who].by = who ? chosen2 : chosen; entry[who].goal = stage; if (TOUR) tour_done(); }
                net.mine = tick;
                if (!winner && !demo_on && songs > 0) { stream_quiet(0); music_play(T_GOAL); ticker_start(CHOICES); }     /* until the names are entered, as in the arcade */
                if (!winner) winner = who + 1;
                if (two) place = winner == who + 1 ? 1 : 2;
            }
            if (two) trade();
        }
        if (net.mine && (linked || net.goal)) place = net.goal && (net.goal < net.mine || (net.goal == net.mine && net.guest)) ? 2 : 1;
        find_lead();
        {   /* the crowd and a call before the line, and CHECKPOINT on it, as in the arcade */
            static int heard;
            int d = (lead_pos >> 15) - road_end, n = link.state || d < -96 ? 0 : d < -62 ? 1 : 2;
            if (n > heard && !demo_on && !finished) sound_play(n > 1 ? S_NEAR : S_CROWD);
            heard = n;
        }
        if (!LAST && !link.state && (lead_pos >> 15) >= road_end + 2) {        /* whoever is in front chooses the road */
            s32 x = lead_pos == car_pos ? car_x : foe.car_x;
            int right = x >= 0, depth = course[stage].depth, first = 1;
            if (linked) {
#ifdef FORKBOTH                                     /* test: as if both had decided at once, each their own way */
                if (net.guest && net.picks > depth) { net.sides ^= 1 << depth; right = net.sides >> depth & 1; }
                else
#endif
                if (net.picks > depth) { right = net.sides >> depth & 1; first = 0; }      /* the other one was here first */
                else { net.sides |= right << depth; net.picks = depth + 1; }
            }
            next = TOUR ? course[stage].after : right ? course[stage].right : course[stage].left;
            link_start(right, next);
            if (first) { time_left += course[next].extra; extended = 90; }
            sound_play(S_CROWD); sound_play(S_CHECK);
        }
#ifdef HOP                                          /* test: from the beginning of every stage to shortly before its end */
        time_left = 2000;
        { static int hops; if (tick < 9) hops = -1; if (stage != hops && !turn.t && !link.state && car_pos >> 15 > 140 && !crash.on) { hops = stage; car_pos = (road_end - HOP) << 15; car_x = 0; if (two) { foe.car_pos = car_pos - (20 << 15); foe.car_x = 0; } else stream_textures(car_pos >> 15, 1 << 22); find_lead(); } }
#endif
        way_end = course[stage].depth; way[way_end] = stage;
        net_tell(C_RACE);
        if (link.state) { next = link.next; link_step(); }
        if (out_of_time()) goto after_race;
        if (finished && fade == 255) { route = (route * 5 + 3) & 31;    /* goes through all 32 routes */ goto after_race; }
        if (link.state < L_STAGE && !two) stream_textures(car_pos >> 15, 6144);
#ifdef OFFROAD                                      /* test: one wheel beside the road, then both, right and left */
        i = road_data[car_pos >> 15].half; car_x = tick / 45 % 3 == 0 ? i + 10 : tick / 45 % 3 == 1 ? i + 60 : -i - 60; crash.on = 0; crash.safe = 9; if (speed < 30000) speed = 30000;
#endif
#ifdef BUMP                                         /* test: a big crash, a gesture, a spin, a gesture and so on */
        i = tick % 400;
        if (tick > 100 && i < 2 && !crash.on) crash_start(28, -speed / 2, 0, 0);
        if (two) { trade(); if (tick > 100 && i >> 1 == 20 && !crash.on) crash_start(28, -speed / 2, 0, 0); if (i >> 1 == 75) { act.on = A_GESTURE; act.t = 0; } trade(); }
        if ((i >> 1 == 60 || i >> 1 == 150) && !act.on) { act.on = A_GESTURE; act.t = 0; }
        if (i >> 1 == 100 && !crash.on) crash_start(10, 0, 0, 0);
        if (i > 60 && i & 32) braking = foe.braking = 1;
#endif
#ifdef TAPS                                         /* test: small hits, light and heavier in turn */
        i = tick % 240;
        if (tick > 150 && !crash.on && (i >> 1 == 20 || i >> 1 == 80)) crash_start(i >> 1 == 20 ? 10 : 15, -speed / 4, 300, 0);
        if (two) { trade(); if (tick > 150 && !crash.on && (i >> 1 == 24 || i >> 1 == 100)) crash_start(i >> 1 == 24 ? 15 : 10, -speed / 4, 300, 0); trade(); }
#endif
        wild_step(steps); cheer_step(2 * steps); ticker_step(steps); if (!demo_on) { say_race(); radio_step(steps); lap_step(steps); }
        if (two) { act_half(steps); trade(); act_half(steps); trade(); } else act_frame(steps);
        if (LAST) { party_frame(); if (two) { trade(); party_frame(); trade(); } }
        sound_step();
        if (two) { trade(); sound_step(); trade(); }
        extended = extended > steps ? extended - steps : 0;
        if (!go_wait && fresh) music_step();         /* there was no picture without a step in between */
        fresh = 1;
        if (demo_on) { demo.t += steps; demo_hud(); } else hud_update();
        if (turn.t) turn_step(); else if (link.state < L_STAGE) fade_colours();
        cur ^= 1;
        behind = -due;
        halfway(1); draw_both(&frame_tab[cur]); halfway(0);
        send_picture(&frame_tab[cur]);
        dbg[3] = (u16)(timer() - last);            /* processor time used, of 7000 */
        if (pal && fast && due + UNITS > 0) pad_ask();      /* the next picture has a step, too: the answer is there by then, and nobody waits 5 ms for it */
#ifdef MOSTCMD
        { static int most; if (ncmd > most) most = ncmd; dbg[3] = most; }
#endif
        continue;
after_race:
        sound_quiet();                              /* or the engine goes on through the map and the menu */
        next = 0; way_goal = winner > 0; way_new = !TOUR; song_stays = songs > 0;
        goto from_title;
    }
}

int main(void)
{
    R8(0xFFFFFE10) = 1; R8(0xFFFFFE16) = 2;         /* free-running timer, clock / 128 */
    fill32(0x060D8000, 0, 0x6800);                  /* FAR */
    cd_init();
    while (!cd_load("1.BIN", (void *)HIGH_MEM, 0)) ;
    game();
    return 0;
}
