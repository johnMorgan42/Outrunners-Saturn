/* The link cable (HSS-0107): the serial port of the first SH-2, 8 bits, no parity, 1 stop bit, about 26000 bits a second (clock / 128 / 8).
 * Every byte makes an interrupt, the only ones in this program: they are the highest level there is, and all others stay off.
 * Until 1.3.1 the two DMA channels carried the bytes. On a real Saturn
 * that lost every other byte: asked by level, the channel sends a second byte before the port has taken its request back. */
#pragma GCC optimize("Os")                         /* 0.BIN has little room */
#include "types.h"
#include "cable.h"

#define SMR R8(0xFFFFFE00)
#define BRR R8(0xFFFFFE01)
#define SCR R8(0xFFFFFE02)
#define TDR R8(0xFFFFFE03)
#define SSR R8(0xFFFFFE04)
#define RDR R8(0xFFFFFE05)
#define IPRB R16(0xFFFFFE60)
#define VCRA R16(0xFFFFFE62)
#define VCRB R16(0xFFFFFE64)
#define SBYCR R8(0xFFFFFE91)
#define SCU_IMS R32(0x25FE00A0)
#define SCU_IST R32(0x25FE00A4)
#define SYS_IMS R32(0x26000348)                     /* what the console's own program last wrote to it */
enum { TIE = 0x80, RIE = 0x40, TE = 0x20, RE = 0x10, TDRE = 0x80, RDRF = 0x40, ERRORS = 0x38, SPEED = 7, ROOM = 512, VECTOR = 0x60 };

static u8 rx[ROOM] FAR, tx[sizeof(Packet)] FAR;
static volatile u32 wr;                             /* how many bytes came, ever; rx[] has the last ROOM */
static u32 rd, *old_table, table[128] FAR;          /* where the processor looks up its interrupts: the console's table, and a copy with ours in it */
static volatile int tx_at;                          /* the next one to go; sizeof(Packet) = all are gone */
static int tx_still, is_open;
CableState cable;

/* One for all three: a byte came, there is room for the next one to go, or a byte was lost. A bit of SSR goes off if it is read as 1 and then written
   as 0, and only the first write after a read may count, so there is one for everything. */
static void __attribute__((interrupt_handler)) on_byte(void)
{
    u8 s = SSR, done = s & (ERRORS | RDRF);         /* nothing more comes before the errors are off. The sum will tell */
    if (s & 0x20) cable.late++;
    if (s & 0x10) cable.bad++;
    if (s & RDRF) { rx[wr & (ROOM - 1)] = RDR; wr++; }
    if (s & TDRE && SCR & TIE) {
        if (tx_at < (int)sizeof(Packet)) { TDR = tx[tx_at++]; done |= TDRE; cable.sent++; }
        if (tx_at >= (int)sizeof(Packet)) SCR = RIE | TE | RE;
    }
    SSR = (u8)~done;
    SSR;                                            /* the write is done before it returns */
}

static void mask(u32 level) { __asm__ volatile ("ldc %0, sr" : : "r" (level << 4) : "t"); }

void cable_open(void)
{
    volatile int i;
    if (is_open) cable_close();
    cable.power = SBYCR; SBYCR &= 0xDE;                                  /* the port has its clock */
    SCR = 0; SMR = 0; BRR = SPEED;
    for (i = 0; i < 400; i++) ;                     /* at least one bit's time */
    SSR; SSR = TDRE;                                /* no byte, no errors */
    wr = rd = 0; tx_at = sizeof(Packet); tx_still = 0;
    cable = (CableState){ .power = cable.power };
    SCU_IMS = 0xBFFF; SCU_IST;                      /* nothing from outside the processor: the blanking has the same level */
    __asm__ volatile ("stc vbr, %0" : "=r" (old_table));
    for (i = 0; i < 128; i++) table[i] = i >= VECTOR && i < VECTOR + 3 ? (u32)on_byte : old_table[i];
    __asm__ volatile ("ldc %0, vbr" : : "r" (table) : "memory");
    VCRA = VECTOR << 8 | (VECTOR + 1); VCRB = (VECTOR + 2) << 8 | (VECTOR + 2);
    IPRB |= 0xF000;
    is_open = 1;
    SCR = TE | RE;
    SCR = RIE | TE | RE;
    mask(14);
}

void cable_close(void)
{
    if (!is_open) return;
    mask(15);
    SCR = 0; SCR; IPRB &= 0x0FFF;
    __asm__ volatile ("ldc %0, vbr" : : "r" (old_table));
    SCU_IMS = SYS_IMS;
    is_open = 0;
}

static u8 at(u32 n) { return rx[n & (ROOM - 1)]; }

int cable_poll(Packet *in)
{
    u32 end = wr;
    int i, got = 0;
    if (!is_open) return 0;
    if (end - rd > ROOM - 64) rd = end - (ROOM - 64);        /* nobody asked for a while, as when a race loads: only the last ones */
    cable.came = end;
    while (end - rd >= sizeof(Packet)) {
        u16 a = 1, b = 0;
        if (at(rd) != 0xA5 || at(rd + 1) != 0x5A || at(rd + 2) != CABLE_VERSION) { rd++; continue; }
        for (i = 0; i < (int)sizeof(Packet) - 2; i++) { a = (a + at(rd + i)) & 255; b = (b + a) & 255; }
        if (at(rd + i) != b || at(rd + i + 1) != a) { rd++; continue; }
        for (i = 0; i < (int)sizeof(Packet); i++) ((u8 *)in)[i] = at(rd + i);
        rd += sizeof(Packet); got = 1; cable.good++;
    }
    return got;
}

void cable_send(Packet *out)
{
    int i;
    u16 a = 1, b = 0;
    if (!is_open) return;
    if (tx_at < (int)sizeof(Packet) && ++tx_still < 5) return;       /* the last one is still on its way */
    tx_still = 0;
    out->sync = 0xA55A; out->version = CABLE_VERSION;
    for (i = 0; i < (int)sizeof(Packet) - 2; i++) { a = (a + ((u8 *)out)[i]) & 255; b = (b + a) & 255; }
    out->sum = b << 8 | a;
    SCR = RIE | TE | RE;                            /* no more of the last one */
    for (i = 0; i < (int)sizeof(Packet); i++) tx[i] = ((u8 *)out)[i];
    tx_at = 0;
    SCR = TIE | RIE | TE | RE;
}

#ifdef LINK_TEST
/* For the test disc. The last N bytes that came */
void cable_last(u8 *to, int n) { u32 end = wr; while (n--) *to++ = at(end - 1 - n); }

/* How long 32 bytes take to go, in steps of the timer (4.8 us): about 2400 if all is well. HOW 0, 1: by DMA as until 1.3.1, asked by level or by edge; 2: by interrupts.
   0xFFFF: they never went. Needs no cable. With the port open; nothing else is sent meanwhile. */
static u16 now(void) { u16 h = R8(0xFFFFFE12); return h << 8 | R8(0xFFFFFE13); }
u32 cable_try(int how)
{
    u16 from, t = 0;
    volatile int i;
    while (!(SSR & 4) && ++t) ;                     /* the port is quiet */
    for (i = 0; i < (int)sizeof(Packet); i++) tx[i] = 0x55;
    from = now();
    if (how == 2) { tx_at = 0; SCR = TIE | RIE | TE | RE; while (tx_at < (int)sizeof(Packet)) if ((u16)(now() - from) > 8000) { t = 0xFFFF; break; } }
    else {
        mask(15);                                   /* or the interrupt would take the request */
        R32(0xFFFFFFB0); R32(0xFFFFFFB0) = 1; R32(0xFFFFFF9C); R32(0xFFFFFF9C) = 0;
        R32(0xFFFFFF90) = (u32)tx | 0x20000000; R32(0xFFFFFF94) = 0xFFFFFE03; R32(0xFFFFFF98) = sizeof(Packet); R8(0xFFFFFE72) = 2;
        R32(0xFFFFFF9C) = 0x1001 | how << 6;
        SCR = TIE | TE | RE;
        while ((R32(0xFFFFFF9C) & 3) == 1) if ((u16)(now() - from) > 8000) { t = 0xFFFF; break; }
    }
    from = now() - from;
    SCR = RIE | TE | RE;
    if (how != 2) { R32(0xFFFFFF9C); R32(0xFFFFFF9C) = 0; R32(0xFFFFFFB0) = 0; mask(14); }
    tx_at = sizeof(Packet);
    return t == 0xFFFF ? t : from;
}
#endif
