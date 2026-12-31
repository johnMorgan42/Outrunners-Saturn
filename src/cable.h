/* What goes over the link cable: one kind of packet, once per frame from the menus to the end of the race. */
enum { C_CALL = 1, C_RACE, C_BYE };                 /* mode: in the menus, in the race, leaving */
enum { F_HEARD = 1, F_BRAKE = 2, F_TALK = 4, F_PICKED = 8, F_READY = 16, F_ROAD = 32, F_STILL = 64 };      /* flags: the other's packets arrive here; brake lights; its announcer still speaks in the menus; its car is chosen; it waits for the race; it is on the road between two stages; its time is up and its car stands, or it is at the goal */
#define CABLE_VERSION 4
typedef struct {
    u16 sync; u8 version, mode;
    u32 dice;                                       /* the higher one is the host */
    s32 at;                                         /* on the road: segment << 15 */
    s16 x; u16 speed;
    s16 end; s8 turn; u8 depth;                     /* where its next stage begins */
    u16 goal; u8 by, flags;                         /* its time at the goal, 0 = not there yet */
    u8 go, pauses, picks, sides;                    /* ticks to the start; odd = paused; forks decided, a bit for each: right */
    u16 clock, cross;                               /* the time that is left; when it passed its last checkpoint */
    u8 kind, spare; u16 sum;                        /* its clock: 0 arcade, 1 easy, 2 medium. The host's counts */
} Packet;                                           /* 36 bytes */
typedef struct { u32 sent, came, good; volatile u16 late, bad; u8 other; } CableState;     /* bytes out, bytes in, whole packets; bytes lost, bytes that made no sense; the other disc's version, if not ours */
extern CableState cable;
void cable_open(void);
void cable_close(void);
int cable_poll(Packet *in);                         /* the newest one that arrived; 0 = none */
void cable_send(Packet *out);
#ifdef LINK_TEST
void cable_last(u8 *to, int n);
#endif
