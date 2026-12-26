#define BESTS 8
#define SAVE_MAGIC 0x4F523031                       /* "OR01" */
typedef struct { char name[4]; u32 ticks; u8 by, goal, pad[2]; } Best;    /* ticks: thirtieths of a second, 0 = empty */
typedef struct { char name[3]; u8 by; u32 ticks; } Record;                /* the best time to one of the ten goals */
typedef struct { u32 magic; u8 manual, rivals, easy, music, two, by, by2, pad; Best best[BESTS]; Record course[10], tour; } Save;       /* COURSE was added later */
extern Save save;
void save_load(void);
int save_store(void);
int best_place(u32 ticks);
void best_insert(int at, u32 ticks, int car, int goal);
int best_is_record(const Best *b);
void best_course(const Best *b);
