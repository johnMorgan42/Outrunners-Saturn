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

/* An interrupt from outside that was asked for before the mask went on still comes once: the mask does not take it back */
static void __attribute__((interrupt_handler)) ignored(void) { }

static void mask(u32 level) { __asm__ volatile ("ldc %0, sr" : : "r" (level << 4) : "t"); }

void cable_open(void)
{
    volatile int i;
    if (is_open) cable_close();
    SBYCR &= 0xDE;                                  /* the port has its clock */
    SCR = 0; SMR = 0; BRR = SPEED;
    for (i = 0; i < 400; i++) ;                     /* at least one bit's time */
    SSR; SSR = TDRE;                                /* no byte, no errors */
    wr = rd = 0; tx_at = sizeof(Packet); tx_still = 0;
    cable = (CableState){ 0 };
    SCU_IMS = 0xBFFF; SCU_IST;                      /* nothing from outside the processor: the blanking has the same level. It stays so afterwards, or the next one to come would be waiting when this is called again */
    __asm__ volatile ("stc vbr, %0" : "=r" (old_table));
    for (i = 0; i < 128; i++) table[i] = i < 0x40 || i >= VECTOR + 3 ? old_table[i] : i < VECTOR ? (u32)ignored : (u32)on_byte;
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
        if (at(rd) != 0xA5 || at(rd + 1) != 0x5A) { rd++; continue; }
        for (i = 0; i < (int)sizeof(Packet) - 2; i++) { a = (a + at(rd + i)) & 255; b = (b + a) & 255; }
        if (at(rd + i) != b || at(rd + i + 1) != a) { rd++; continue; }
        if (at(rd + 2) != CABLE_VERSION) { cable.other = at(rd + 2); rd++; continue; }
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
#endif
