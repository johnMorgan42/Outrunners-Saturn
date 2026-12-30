/* Load whole files from the disc by talking to the CD block directly. */
#pragma GCC optimize("Os")                          /* waits for the disc anyway */
#include "types.h"

#define HIRQ  R16(0x25890008)
#define CR(n) R16(0x25890018 + 4 * (n))
#define CD_FIFO R32(0x25818000)
enum { CMOK = 1, DRDY = 2, CSCT = 4, ESEL = 0x40, EHST = 0x80, EFLS = 0x200 };

static u16 res[4];

static int wait(u16 bits, u32 guard)
{
    while (!(HIRQ & bits)) if (!--guard) return 0;
    return 1;
}

/* Send one command; returns 0 if the CD block refused it or did not answer. */
static int cmd(u16 a, u16 b, u16 c, u16 d)
{
    int i;
    if (!wait(CMOK, 2000000)) return 0;
    HIRQ = (u16)~CMOK;
    CR(0) = a; CR(1) = b; CR(2) = c; CR(3) = d;
    if (!wait(CMOK, 2000000)) return 0;
    for (i = 0; i < 4; i++) res[i] = CR(i);
    return (res[0] >> 8) != 0xFF;
}

static int cmd_retry(u16 a, u16 b, u16 c, u16 d)
{
    int tries;
    for (tries = 0; tries < 200; tries++) {
        volatile int spin = 5000;
        if (cmd(a, b, c, d) && !(res[0] & 0x8000)) return 1;    /* 0x80: wait and ask again */
        while (spin--) ;
    }
    return 0;
}

/* Read sectors of 2048 bytes from a frame address on the disc. */
static int read_beside(u32 fad, void *dst, int count, void (*progress)(int));
static int read_sectors(u32 fad, void *dst, int count, void (*progress)(int))
{
    volatile u32 *d = dst;
    int got = 0, idle = 0, n, i;
    if (read_beside(fad, dst, count, progress)) return 1;
    if (!cmd_retry(0x48FC, 0, 0, 0)) return 0;                  /* forget old filters and buffers */
    wait(ESEL, 200000);
    if (!cmd_retry(0x6000, 0, 0, 0)) return 0;                  /* 2048-byte sectors */
    if (!cmd_retry(0x3000, 0, 0, 0)) return 0;                  /* disc feeds buffer 0 */
    if (!cmd_retry(0x1080 | (fad >> 16), fad, 0x0080 | (count >> 16), count)) return 0;
    while (got < count) {
        if (!cmd(0x5100, 0, 0, 0)) return 0;
        n = res[3];
        if (n == 0) {
            volatile int spin = 2000;
            while (spin--) ;
            if (++idle > 20000) return 0;
            continue;
        }
        idle = 0;
        if (n > 16) n = 16;
        if (n > count - got) n = count - got;
        HIRQ = (u16)~(DRDY | EHST);
        if (!cmd_retry(0x6300, 0, 0, n)) return 0;              /* fetch, then free the buffers */
        if (!wait(DRDY, 2000000)) return 0;
        for (i = n * 512; i; i--) *d++ = CD_FIFO;
        cmd(0x0600, 0, 0, 0);                                   /* transfer finished */
        wait(EHST, 200000);
        got += n;
        if (progress) progress(got);
    }
    return 1;
}

int cd_init(void)
{
    cmd(0x7500, 0, 0, 0);                                       /* drop whatever the boot code was reading */
    wait(EFLS, 2000000);
    if (cmd_retry(0xE100, 0, 0, 0) && res[1]) return 1;
    /* a console has checked the disc by now; an emulator without a BIOS may not have */
    HIRQ = (u16)~EFLS;
    if (!cmd_retry(0xE000, 0, 0, 0)) return 0;
    return wait(EFLS, 20000000);
}

static FAR u32 buf[512];                                /* a sector of a folder */
static FAR struct { char name[12]; u32 lba, size; } known[12];      /* where the files of the last cd_sectors() are: the folder need not be read for each */

/* Find NAME (for example "STAGE0.BIN") in the root folder and load it. Returns its size, 0 on failure. */
u32 cd_load(const char *name, void *dst, void (*progress)(int done))
{
    const u8 *b = (const u8 *)buf, *e;
    u32 lba, size, dir, dir_end;
    int i, len = 0;
    while (name[len]) len++;
    for (i = 0; i < 12; i++) {
        int k = 0;
        while (k < len && known[i].name[k] == name[k]) k++;
        if (k == len && !known[i].name[k]) return read_sectors(150 + known[i].lba, dst, (known[i].size + 2047) >> 11, progress) ? known[i].size : 0;
    }
    if (!read_sectors(150 + 16, buf, 1, 0)) return 0;
    dir = b[162] << 24 | b[163] << 16 | b[164] << 8 | b[165];
    dir_end = dir + ((b[170] << 24 | b[171] << 16 | b[172] << 8 | b[173]) + 2047) / 2048;
    for (; dir < dir_end; dir++) {                              /* an entry never crosses into the next sector */
        if (!read_sectors(150 + dir, buf, 1, 0)) return 0;
        for (e = b; e < b + 2048 && e[0]; e += e[0]) {
            for (i = 0; i < len && e[33 + i] == name[i]; i++) ;
            if (i < len || (e[32] != len && e[33 + len] != ';')) continue;
            lba = e[6] << 24 | e[7] << 16 | e[8] << 8 | e[9];
            size = e[14] << 24 | e[15] << 16 | e[16] << 8 | e[17];
            return read_sectors(150 + lba, dst, (size + 2047) >> 11, progress) ? size : 0;
        }
    }
    return 0;
}

/* How many sectors the files in LIST have together: "|A.BIN|B.BIN|". Each folder sector is read once. */
__attribute__((optimize("Os"))) int cd_sectors(const char *list)
{
    const u8 *b = (const u8 *)buf, *e;
    const char *l;
    u32 dir, dir_end;
    int i, sum = 0, n = 0;
    for (i = 0; i < 12; i++) known[i].name[0] = 0;
    if (!read_sectors(150 + 16, buf, 1, 0)) return 0;
    dir = b[162] << 24 | b[163] << 16 | b[164] << 8 | b[165];
    dir_end = dir + ((b[170] << 24 | b[171] << 16 | b[172] << 8 | b[173]) + 2047) / 2048;
    for (; dir < dir_end; dir++) {
        if (!read_sectors(150 + dir, buf, 1, 0)) return 0;
        for (e = b; e < b + 2048 && e[0]; e += e[0])
            for (l = list; *l; l++) if (*l == '|') {
                for (i = 0; l[1 + i] == e[33 + i]; i++) ;
                if (i > 4 && l[1 + i] == '|' && (i == e[32] || e[33 + i] == ';')) {
                    u32 size = e[14] << 24 | e[15] << 16 | e[16] << 8 | e[17];
                    sum += (size + 2047) >> 11;
                    if (n < 12 && i < 12) {
                        known[n].lba = e[6] << 24 | e[7] << 16 | e[8] << 8 | e[9]; known[n].size = size;
                        known[n].name[i] = 0; while (i--) known[n].name[i] = e[33 + i];
                        n++;
                    }
                }
            }
    }
    return sum;
}

/* ---------------------------------------------------------------- loading while the game goes on */
static FAR struct { u32 at, sectors; } stage_file[120];             /* STAGEnn.BIN and .TEX, PAIRnn.BIN, PARTYn.BIN, SHOWn.BIN, SAYL.BIN, SAYCn.BIN: place and length */
static FAR struct { u32 fad; volatile u32 *to; int left, idle, last, still, alone, slack; } job;   /* still: for how long nothing has come. slack: 1 if it is asked twice as often. alone: the song has to wait */

/* Remember where the stage files are, so that no folder has to be read during a race. */
int cd_index(void)
{
    const u8 *b = (const u8 *)buf, *e;
    u32 dir, dir_end;
    int found = 0;
    if (!read_sectors(150 + 16, buf, 1, 0)) return 0;
    dir = b[162] << 24 | b[163] << 16 | b[164] << 8 | b[165];
    dir_end = dir + ((b[170] << 24 | b[171] << 16 | b[172] << 8 | b[173]) + 2047) / 2048;
    for (; dir < dir_end; dir++) {
        if (!read_sectors(150 + dir, buf, 1, 0)) return 0;
        for (e = b; e < b + 2048 && e[0]; e += e[0]) {
            const u8 *n = e + 33;
            int i;
            if (e[32] >= 10 && n[0] == 'P' && n[1] == 'A' && n[2] == 'I' && n[3] == 'R') i = 62 + (n[4] - '0') * 10 + n[5] - '0';
            else if (e[32] >= 10 && n[0] == 'P' && n[1] == 'A' && n[2] == 'R' && n[3] == 'T' && n[4] == 'Y') i = n[5] == '8' ? 118 : 93 + n[5] - '0';
            else if (e[32] >= 9 && n[0] == 'S' && n[1] == 'H' && n[2] == 'O' && n[3] == 'W') i = n[4] == '8' ? 119 : 101 + n[4] - '0';
            else if (e[32] >= 8 && n[0] == 'S' && n[1] == 'A' && n[2] == 'Y' && n[3] == 'L') i = 109;
            else if (e[32] >= 9 && n[0] == 'S' && n[1] == 'A' && n[2] == 'Y' && n[3] == 'C') i = 110 + n[4] - '0';
            else if (e[32] < 11 || n[0] != 'S' || n[1] != 'T' || n[2] != 'A' || n[3] != 'G' || n[4] != 'E') continue;
            else i = ((n[5] - '0') * 10 + n[6] - '0') * 2 + (n[8] == 'T');
            if (i < 0 || i >= 120) continue;
            stage_file[i].at = 150 + (e[6] << 24 | e[7] << 16 | e[8] << 8 | e[9]);
            stage_file[i].sectors = ((e[14] << 24 | e[15] << 16 | e[16] << 8 | e[17]) + 2047) >> 11;
            found++;
        }
    }
    return found == 120;
}

/* A command for the selector, which sorts the sectors as they arrive. It works on by itself after it has answered, and a real
   disc drive turns the next command away until it is done: wait for that, and ask again if it was busy. */
static void select(u16 a, u16 b, u16 c, u16 d)
{
    int tries;
    for (tries = 0; tries < 50; tries++) {
        volatile int spin = 300;
        HIRQ = (u16)~ESEL;
        if (cmd(a, b, c, d) && !(res[0] & 0x8000)) { wait(ESEL, 20000); return; }
        while (spin--) ;
    }
}

/* Two readers share the disc: files go to buffer 0 and the song that is playing to buffer 1. Each takes only its own
   sectors, so whatever is still on its way for the other one is dropped. */
static void read_to(int buffer, u32 fad, int count)
{
    select(0x4400 | 0x40, 0, buffer << 8, 0);                   /* choose by address: */
    select(0x4000 | fad >> 16, fad, buffer << 8, count);
    select(0x4603, buffer << 8 | 0xFF, buffer << 8, 0);         /* what fits goes to the buffer of the same number, the rest nowhere */
    select(0x3000, 0, buffer << 8, 0);
    cmd_retry(0x1080 | fad >> 16, fad, 0x0080, count);
}

/* The song: up to QUEUE sectors wait in the disc drive's memory, over seven seconds, which is longer than a stage takes to load. */
#define QUEUE 160
#define MORE 130
#define LOW 24
#define EARLY_LOW 40                                /* nearly two seconds, when only the song is in a hurry. Much more, and a slow drive does nothing but go back and forth */
static FAR struct { u32 fad, end; int n, on, reading, idle; } song;    /* fad: the next one to be played. n: how many wait. reading: how many there will be */

static void job_start(void)
{
    if (song.reading) return;                                   /* its turn comes */
    select(0x4800, 0, 0, 0);
    select(0x6000, 0, 0, 0);
    read_to(0, job.fad, job.left);
    job.idle = 0;
}

static void song_from(u32 fad);

/* Begin reading a file of stage n: its .BIN, or its .TEX if tex is 1, or its PAIR file if tex is 2.
   3: the PARTY file of car n, 4: its SHOW file. 5: the presenter's words for the last stage, 6: about car n. */
void cd_begin(int n, int tex, void *dst)
{
    int i = tex == 6 ? 110 + n : tex == 5 ? 109 : tex == 4 ? (n == 8 ? 119 : 101 + n) : tex == 3 ? (n == 8 ? 118 : 93 + n) : tex == 2 ? 62 + n : n * 2 + tex;
    job.fad = stage_file[i].at; job.left = stage_file[i].sectors; job.to = dst;
    job_start();
}

int cd_left(void) { return job.left; }

/* Call once per frame: takes up to 12 sectors that have arrived. Returns how many are still to come. */
int cd_step(void)
{
    int n, i;
    if (job.left != job.last) { job.last = job.left; job.still = 0; }
    else if (job.left && ++job.still > 200 << job.slack) {                   /* over six seconds: the file goes first, the song is silent until it is there */
        job.still = 0;
        if (song.on) { stream_stop(); song.on = song.reading = 0; job.alone = 1; }
        select(0x48FC, 0, 0, 0);
        job_start();
    }
    if (!job.left || song.reading) return job.left;
    if (!cmd(0x5100, 0, 0, 0) || res[0] & 0x8000) return job.left;
    n = res[3];
    if (n == 0) {
        if (++job.idle > 150 << job.slack) job_start();                      /* nothing for five seconds: ask again */
        return job.left;
    }
    job.idle = 0;
    if (n > 12) n = 12;
    if (n > job.left) n = job.left;
    HIRQ = (u16)~(DRDY | EHST);
    if (!cmd(0x6300, 0, 0, n) || (res[0] & 0x8000)) return job.left;
    if (!wait(DRDY, 200000)) { job_start(); return job.left; }
    for (i = n * 512; i; i--) *job.to++ = CD_FIFO;
    cmd(0x0600, 0, 0, 0);
    wait(EHST, 200000);
    job.left -= n; job.fad += n;
    if (!job.left && job.alone) { job.alone = 0; song_from(song.fad); }
    return job.left;
}

/* ---------------------------------------------------------------- music: audio tracks on the same disc */
static FAR struct { u32 count; struct { u32 start, end; } song[255]; u32 pad; } songs[1];   /* one sector */
static u32 music_at;
static int music = -1, music_wait;

/* Load the list of songs, which mkdisc.py writes. Returns how many there are. */
int music_init(void)
{
    return cd_load("TRACKS.BIN", songs, 0) ? songs->count : 0;
}

static void music_from(u32 fad)
{
    u32 n = songs->song[music].end - fad;
    cmd(0x1080 | (fad >> 16), fad, 0x0080 | (n >> 16), n);
    music_wait = 40;
}

static void song_from(u32 fad)
{
    stream_stop();
    if (song.reading) select(0x3000, 0, 0xFF00, 0);             /* what still comes of the song before goes nowhere, or it would be counted as this one's */
    select(0x4800, 0, 1 << 8, 0);
    song.fad = fad; song.end = songs->song[music].end; song.on = 1; song.reading = song.n = 0;
}

/* Takes what the sound memory has room for. Returns 0 if the disc drive does not say how much waits. */
static int song_feed(void)
{
    if (!cmd(0x5100, 0, 1 << 8, 0) || res[0] & 0x8000) return 0;
    if (res[3] != song.n) song.idle = 0;
    song.n = res[3];
    while (song.n && stream_room()) {
        HIRQ = (u16)~(DRDY | EHST);
        if (!cmd(0x6300, 0, 1 << 8, 1) || (res[0] & 0x8000) || !wait(DRDY, 200000)) break;
        stream_sector(&CD_FIFO);
        cmd(0x0600, 0, 0, 0);
        wait(EHST, 200000);
        song.n--; song.reading -= song.reading > 0;
        if (++song.fad >= song.end) song.fad = songs->song[music].start;
    }
    return 1;
}

/* Call once per frame: feeds the song, and reads on when the disc is free or the song needs it. */
static void song_step(void)
{
    u32 next;
    int n;
    if (!song_feed()) return;
    if (song.reading) {
        if (song.n < song.reading && ++song.idle < 90) return;
        song.reading = 0;
        if (job.left) { job_start(); return; }
    }
    if (song.n >= (!job.left ? MORE : job.slack ? EARLY_LOW : LOW)) return;
    next = song.fad + song.n;                                   /* what waits may already go round to the start */
    if (next >= song.end) next -= song.end - songs->song[music].start;
    n = QUEUE - song.n;
    if (n > (int)(song.end - next)) n = song.end - next;
    if (job.left) select(0x4800, 0, 0, 0);                         /* the file goes on from here later */
    read_to(1, next, n);
    song.reading = song.n + n; song.idle = 0;
}

/* Files in one go while a song plays on, from the goal through the loading to the map: the two take turns as in a race. Returns 0 if none plays.
   The song is fed whatever the file does: a Saroo has everything there at once, so many small reads end one after the other without a wait. */
static int read_beside(u32 fad, void *dst, int count, void (*progress)(int))
{
    if (!song.on) return 0;
    job.fad = fad; job.left = count; job.to = dst; job.slack = 1; job.still = 0;
    song_step();                                                /* first of all, if it runs low */
    job_start();
    while (job.left) {
        int left = job.left;
        while (R16(0x25F80004) & 8) ;                           /* once per field */
        while (!(R16(0x25F80004) & 8)) ;
        do { left = job.left; cd_step(); if (song.on && stream_room()) song_feed(); } while (job.left && job.left < left);
        if (song.on && job.left) song_step();                   /* between two files it would fetch more each time, and the drive go back and forth */
        if (progress) progress(count - job.left);
    }
    job.slack = 0;
    return 1;
}

/* A number that is not on the disc: silence. Songs are files that are read ahead, the other pieces are tracks. */
void music_play(int n)
{
#ifdef NO_MUSIC                                     /* test: only the voices and the sounds */
    n = -1;
#endif
    stream_stop(); song.on = job.alone = 0;
    if (n < 0 || n >= (int)songs->count) { if (music >= 0) cmd(0x11FF, 0xFFFF, 0, 0); music = -1; return; }
    music = n;
    if (n < SONGS) song_from(songs->song[n].start); else music_from(songs->song[n].start);
}

/* Around loading in one go: remember the place, then carry on from it. */
void music_hold(void)
{
    u32 at;
    stream_stop(); song.on = song.reading = job.alone = 0;
    if (music < SONGS || !cmd(0, 0, 0, 0)) return;
    at = (res[2] & 0xFF) << 16 | res[3];
    if (at >= songs->song[music].start && at < songs->song[music].end) music_at = at;       /* else it stands still already */
}
void music_stop(void) { music_hold(); if (!job.left) cmd(0x11FF, 0xFFFF, 0, 0); }       /* the disc waits where it is */
void cd_quiet(void) { job.left = 0; select(0x48FC, 0, 0, 0); }                     /* nothing more is read, and what was read is forgotten */
void music_resume(void)
{
    if (music < 0) return;
    if (music < SONGS) { song_from(song.fad); return; }
    if (music_at < songs->song[music].start || music_at + 75 > songs->song[music].end) music_at = songs->song[music].start;
    music_from(music_at);
}

/* For the pause: go is 0 when it begins and 1 when it ends. A song that has to wait for a file starts by itself later. */
__attribute__((optimize("Os"))) void music_pause(int go)
{
    if (song.on) stream_pause(go);
    else if (music >= SONGS) { if (go) music_resume(); else music_stop(); }
}

/* Call once per frame: keeps a song going; starts another piece again when it has ended. */
void music_step(void)
{
    if (song.on) { song_step(); return; }
    if (music < SONGS || --music_wait > 0) return;
    music_wait = 8;
    if (cmd(0, 0, 0, 0) && (res[0] >> 8 & 15) == 1) music_from(songs->song[music].start);
}
