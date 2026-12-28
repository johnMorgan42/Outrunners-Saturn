/* The link cable (HSS-0107): the serial port of the first SH-2, 8 bits, no parity, 1 stop bit, about 105000 bits a second.
 * Its two DMA channels carry the bytes, so that none is lost while a frame is worked out. No interrupts. */
#pragma GCC optimize("Os")                         /* 0.BIN has little room */
#include "types.h"
#include "cable.h"

#define SMR R8(0xFFFFFE00)
#define BRR R8(0xFFFFFE01)
#define SCR R8(0xFFFFFE02)
#define SSR R8(0xFFFFFE04)
#define RDR R8(0xFFFFFE05)
#define DRCR(c) R8(0xFFFFFE71 + (c))
#define SAR(c)  R32(0xFFFFFF80 + (c) * 16)
#define DAR(c)  R32(0xFFFFFF84 + (c) * 16)
#define TCR(c)  R32(0xFFFFFF88 + (c) * 16)
#define CHCR(c) R32(0xFFFFFF8C + (c) * 16)
#define DMAOR   R32(0xFFFFFFB0)
enum { TIE = 0x80, RIE = 0x40, TE = 0x20, RE = 0x10, RDRF = 0x40, ERRORS = 0x38, SPEED = 7, ROOM = 2048 };

static u8 rx_room[ROOM] FAR, tx_room[64] FAR;
#define RX ((volatile u8 *)((u32)rx_room | 0x20000000))      /* past the cache */
#define TX ((volatile u8 *)((u32)tx_room | 0x20000000))
static int rd, rx_still, tx_still;
static u32 rx_seen, rx_how, tx_how;                 /* how a request is seen, by level or by edge: changed if nothing moves */

static void receive(int at)
{
    SCR &= ~RIE;
    CHCR(0); CHCR(0) = 0;
    SAR(0) = 0xFFFFFE05; DAR(0) = (u32)&RX[at]; TCR(0) = ROOM - at; DRCR(0) = 1;
    CHCR(0) = 0x4001 | rx_how;                      /* bytes, to rising addresses, one at a time between the CPU's */
    SCR |= RIE;
    rx_seen = (u32)&RX[at]; rx_still = 0;
}

void cable_open(void)
{
    volatile int i;
    SCR = 0; SMR = 0; BRR = SPEED;
    for (i = 0; i < 400; i++) ;                     /* at least one bit's time */
    SSR; SSR = 0;
    DMAOR; DMAOR = 1;
    CHCR(1); CHCR(1) = 0;
    SCR = TE | RE;
    rx_how = tx_how = 0; rd = tx_still = 0;
    receive(0);
}

void cable_close(void)
{
    CHCR(0); CHCR(0) = 0; CHCR(1); CHCR(1) = 0;
    SCR = 0; DMAOR = 0;
}

static u16 sum_of(const volatile u8 *p)
{
    int i;
    u16 a = 1, b = 0;
    for (i = 0; i < (int)sizeof(Packet) - 2; i++) { a = (a + p[i]) & 255; b = (b + a) & 255; }
    return b << 8 | a;
}

int cable_poll(Packet *in)
{
    int wr, i, got = 0;
    u32 now = DAR(0);
    u8 state = SSR;
    if (state & ERRORS) { SSR = (u8)~ERRORS & 0xF8; }        /* a byte is lost, the sum will tell */
    if ((state & RDRF) && now == rx_seen) { if (++rx_still > 4) { RDR; SSR; SSR = (u8)~RDRF & 0xF8; rx_how ^= 0x40; receive(rd = 0); return 0; } }
    else rx_still = 0;
    rx_seen = now;
    wr = now - (u32)RX;
    if (wr < 0 || wr > ROOM) { receive(rd = 0); return 0; }
    while (wr - rd >= (int)sizeof(Packet)) {
        volatile u8 *p = RX + rd;
        if (p[0] != 0xA5 || p[1] != 0x5A || p[2] != CABLE_VERSION || sum_of(p) != (u16)(p[sizeof(Packet) - 2] << 8 | p[sizeof(Packet) - 1])) { rd++; continue; }
        for (i = 0; i < (int)sizeof(Packet); i++) ((u8 *)in)[i] = p[i];
        rd += sizeof(Packet); got = 1;
    }
    if (wr > ROOM - 512) {                          /* start again at the top, with what is left over */
        int left;
        CHCR(0); CHCR(0) = 0;
        wr = DAR(0) - (u32)RX; left = wr - rd;
        for (i = 0; i < left; i++) RX[i] = RX[rd + i];
        rd = 0;
        receive(left);
    }
    return got;
}

void cable_send(Packet *out)
{
    int i;
    if ((CHCR(1) & 3) == 1) {                       /* the last one is still on its way */
        if (++tx_still < 5) return;
        tx_how ^= 0x40;
    }
    tx_still = 0;
    out->sync = 0xA55A; out->version = CABLE_VERSION; out->sum = sum_of((const u8 *)out);
    SCR &= ~TIE;
    CHCR(1) = 0;
    for (i = 0; i < (int)sizeof(Packet); i++) TX[i] = ((const u8 *)out)[i];
    SAR(1) = (u32)TX; DAR(1) = 0xFFFFFE03; TCR(1) = sizeof(Packet); DRCR(1) = 2;
    CHCR(1) = 0x1001 | tx_how;
    SCR |= TIE;
}
