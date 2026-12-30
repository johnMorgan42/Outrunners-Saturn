typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed char s8;
typedef short s16;
typedef int s32;
typedef long long s64;

#define R16(a) (*(volatile u16 *)(a))
#define R32(a) (*(volatile u32 *)(a))
#define R8(a)  (*(volatile u8 *)(a))

int cd_init(void);
u32 cd_load(const char *name, void *dst, void (*progress)(int done));

int cd_index(void);
int cd_sectors(const char *list);
void cd_begin(int n, int tex, void *dst);
int cd_step(void);
int cd_left(void);
void cd_quiet(void);

#define SONGS 40                                    /* in files, read ahead; the other pieces of music are tracks */
int music_init(void);
void music_play(int n);
void music_hold(void);
void music_stop(void);
void music_pause(int go);
void music_resume(void);
void music_step(void);

enum { S_ENGINE, S_ENGINE2, S_BRAKE, S_SLIDE, S_DIRT, S_GO, S_CROWD, S_NEAR, S_CHECK, S_HIT1, S_HIT0, S_HIT2, S_SPIN,
       S_BIG, S_TUMBLE, S_CABLE, S_TANKER, S_TAXI, S_PICKUP, S_BLUE, S_HORN, S_HORN2, S_OTHERS, S_JUNGLE = 36, S_ELEPHANTS };
void sound_init(void);
void sound_play(int id);
void cheer_step(int fields);
void sound_engine(const void *file, u32 size);
void sound_voices(int first, int pan);
void sound_quiet(void);
void sound_other(int n, int kind, int step, int quiet, int pan);
void sound_loop(int id, int step, int quiet);
void say_line(const void *bank, int n, u16 now);
void say_then(int n);
void say_stop(void);
int say_step(u16 now);
void stream_stop(void);
void stream_pause(int go);
void stream_quiet(int q);
int stream_room(void);
void stream_sector(volatile u32 *from);
#define FAR __attribute__((section(".far,\"aw\",@nobits!")))      /* behind the sprite lists: more room. main() clears it */
