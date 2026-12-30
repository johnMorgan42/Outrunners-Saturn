/* Best times and options, kept in the console's own backup memory.
 * The routines for that memory are packed in the console's BIOS: the word at 0x06000358 is the routine that unpacks
 * them, and it leaves their table at the address it stores at 0x06000354. They need 16 KB for themselves and 8 KB to
 * work in, and take the stage's place, so this may only run from the menu, while no stage is loaded. */
#pragma GCC optimize("Os")                          /* used between races only */
#include "types.h"
#include "best.h"

#define LIB  0x06018000
#define WORK 0x0601C000
#define VECTOR (*(volatile u32 *)0x26000358)
typedef struct { char file[12], comment[11]; u8 language; u32 date, size; u16 blocks; } Dir;

FAR Save save;
static FAR Save stored;                                 /* as it is in the backup memory */
#define OLD_SIZE __builtin_offsetof(Save, course)
static const char file_name[12] = "OUTRUNNERS1";    /* at most 11 characters */

static int smpc(int command)
{
    u32 guard = 200000;
    R8(0x20100063) = 1; R8(0x2010001F) = command;
    while ((R8(0x20100063) & 1) && --guard) ;
    return guard != 0;
}

/* Unpack the routines. Returns their table, or 0 on a console (or emulator) that has none. */
static const u32 *library(void)
{
    static u16 units[6];                            /* number and partitions of: built-in, cartridge, serial */
    u32 init = VECTOR, i;
    const u32 *table;
    if (!init || (init & 0x1FFFFFFF) >= 0x80000 || (init & 1)) return 0;
    for (i = 0; i < 0x6000; i += 4) *(volatile u32 *)(LIB + i) = 0;
    smpc(0x1A);                                     /* no reset button until we are done */
    ((void (*)(u32, u32, u16 *))init)(LIB, WORK, units);
    table = *(const u32 *volatile *)0x26000354;
    if (!units[0] || !table) { smpc(0x19); return 0; }
    ((int (*)(u32, u32))table[1])(0, 0);
    return table;
}

static void fresh(void)
{
    int i, j;
    u8 *p = (u8 *)&save;
    for (i = 0; i < (int)sizeof save; i++) p[i] = 0;
    save.magic = SAVE_MAGIC;
    for (i = 0; i < BESTS; i++) for (j = 0; j < 3; j++) save.best[i].name[j] = '-';
    for (i = 0; i < 10; i++) {                      /* the arcade's own first records */
        save.course[i].by = i & 7; save.course[i].ticks = 9000;
        for (j = 0; j < 3; j++) save.course[i].name[j] = "SGATSUWIZAIKSNBKNDHDKNKJMKASMA"[i * 3 + j];
    }
}

/* Is this the best time to its goal so far? Then it is the record from now on. */
int best_is_record(const Best *b) { return b->ticks && b->goal > 20 && b->goal < 31 && b->ticks < save.course[b->goal - 21].ticks; }
void best_course(const Best *b)
{
    int i;
    Record *r = &save.course[b->goal - 21];
    if (!best_is_record(b)) return;
    r->ticks = b->ticks; r->by = b->by;
    for (i = 0; i < 3; i++) r->name[i] = b->name[i];
}

void save_load(void)
{
    const u32 *lib = library();
    u32 i;
    fresh();
    if (lib) {
        u8 *data = (u8 *)&stored;
        static FAR Dir dir[1];
        /* look first: the reader copies as much as the file holds */
        int n = ((int (*)(u32, const char *, u32, Dir *))lib[7])(0, file_name, 1, dir);
        if (n == 1 && (dir->size == sizeof(Save) || dir->size == sizeof(Save) - sizeof(Record) || dir->size == OLD_SIZE) && !((int (*)(u32, const char *, void *))lib[5])(0, file_name, data)
            && ((const Save *)(const void *)data)->magic == SAVE_MAGIC)
            for (i = 0; i < dir->size; i++) ((u8 *)&save)[i] = data[i];
        smpc(0x19);
    }
    if (save.by > 8) save.by = 0;
    if (save.by2 > 8) save.by2 = 0;
    for (i = 0; i < BESTS; i++) { save.best[i].name[3] = 0; if (save.best[i].by > 8) save.best[i].by = 0; if (save.best[i].goal > 30) save.best[i].goal = 0; best_course(&save.best[i]); }
    for (i = 0; i < 10; i++) if (save.course[i].by > 8) save.course[i].by = 0;
    stored = save;
}

/* Returns 1 if it is safely stored, 0 if not: no backup memory, or no room. */
int save_store(void)
{
    static FAR Dir dir;
    const u32 *lib;
    const char *comment = "BEST TIMES";
    u32 i;
    int ok;
    for (i = 0; i < sizeof save && ((u8 *)&save)[i] == ((u8 *)&stored)[i]; i++) ;
    if (i == sizeof save) return 1;
    if (!(lib = library())) return 0;
    for (i = 0; i < 12; i++) dir.file[i] = file_name[i];
    for (i = 0; i < 11; i++) dir.comment[i] = i < 10 ? comment[i] : 0;
    dir.language = 1; dir.date = 0; dir.size = sizeof save; dir.blocks = 0;
    ok = !((int (*)(u32, const Dir *, const void *, u32))lib[4])(0, &dir, &save, 0)     /* 0: replace the old one */
        && !((int (*)(u32, const char *, const void *))lib[8])(0, file_name, &save);
    smpc(0x19);
    if (ok) stored = save;
    return ok;
}

/* Where a time belongs in the table, BESTS if it is too slow. */
int best_place(u32 ticks)
{
    int i = 0;
    while (i < BESTS && save.best[i].ticks && save.best[i].ticks <= ticks) i++;
    return i;
}

void best_insert(int at, u32 ticks, int car, int goal)
{
    int i;
    for (i = BESTS - 1; i > at; i--) save.best[i] = save.best[i - 1];
    save.best[at] = (Best){ "A  ", ticks, car, goal, { 0, 0 } };
}
