// usage: fe rom script ; script lines: run N [buttons] | shot f.ppm | save f | load f | wav f | endwav | poke8/16 addr val | dump f | z80 f
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include "libretro.h"
static int btn; static const void *fb; static unsigned fw,fh; static size_t fp; static FILE *wav; static unsigned wn; static double hz;
static void lg(enum retro_log_level l,const char*f,...){}
static bool env(unsigned c,void*d){ if(c==RETRO_ENVIRONMENT_SET_PIXEL_FORMAT)return 1; if(c==RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY||c==RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY){*(const char**)d=".";return 1;}
 if(c==RETRO_ENVIRONMENT_GET_VARIABLE){struct retro_variable*v=d;const char*x=getenv(v->key); v->value=x; return x!=0;} return 0;}
static void vid(const void*d,unsigned w,unsigned h,size_t p){ if(d){fb=d;fw=w;fh=h;fp=p;} }
static size_t aud(const int16_t*d,size_t n){ if(wav){fwrite(d,4,n,wav);wn+=n;} return n;}
static void aud1(int16_t l,int16_t r){int16_t s[2]={l,r};aud(s,1);}
static void poll(void){}
static int16_t inp(unsigned port,unsigned dev,unsigned i,unsigned id){ if(port)return 0; if(id==RETRO_DEVICE_ID_JOYPAD_MASK)return btn; return btn>>id&1;}
static int parse(const char*s){int b=0;for(;*s;s++)switch(*s){case'U':b|=1<<4;break;case'D':b|=1<<5;break;case'L':b|=1<<6;break;case'R':b|=1<<7;break;case'S':b|=1<<3;break;case'A':b|=1<<1;break;case'B':b|=1;break;case'C':b|=1<<8;break;}return b;}
static void hd(FILE*f,unsigned n){unsigned r=hz+.5;unsigned v[11]={0x46464952,36+n*4,0x45564157,0x20746d66,16,0x00020001,r,r*4,0x00100004,0x61746164,n*4};fseek(f,0,0);fwrite(v,4,11,f);}
int main(int c,char**v){
 retro_set_environment(env);retro_set_video_refresh(vid);retro_set_audio_sample(aud1);retro_set_audio_sample_batch(aud);retro_set_input_poll(poll);retro_set_input_state(inp);retro_init();
 FILE*f=fopen(v[1],"rb");static unsigned char rom[1<<23];size_t n=fread(rom,1,sizeof rom,f);fclose(f);
 struct retro_game_info g={v[1],rom,n,0}; if(!retro_load_game(&g)){puts("load failed");return 1;}
 struct retro_system_av_info av;retro_get_system_av_info(&av);hz=av.timing.sample_rate;fprintf(stderr,"hz %f fps %f\n",hz,av.timing.fps);
 f=strcmp(v[2],"-")?fopen(v[2],"r"):stdin;char ln[256],a[32],b[200],d[32];
 while(fgets(ln,256,f)){*b=*d=0;if(sscanf(ln,"%31s %199s %31s",a,b,d)<1)continue;
  unsigned char*ram=retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
  if(!strcmp(a,"run")){btn=parse(d);for(int i=atoi(b);i--;)retro_run();btn=0;}
  else if(!strcmp(a,"shot")){FILE*o=fopen(b,"wb");fprintf(o,"P6 %u %u 255\n",fw,fh);for(unsigned y=0;y<fh;y++)for(unsigned x=0;x<fw;x++){unsigned p=((uint16_t*)((char*)fb+y*fp))[x];unsigned char q[3]={(p>>11)<<3,(p>>5&63)<<2,(p&31)<<3};fwrite(q,3,1,o);}fclose(o);}
  else if(!strcmp(a,"save")||!strcmp(a,"load")){size_t z=retro_serialize_size();void*m=malloc(z);FILE*o=fopen(b,*a=='s'?"wb":"rb");if(*a=='s'){retro_serialize(m,z);fwrite(m,1,z,o);}else{z=fread(m,1,z,o);retro_unserialize(m,z);}fclose(o);free(m);}
  else if(!strcmp(a,"wav")){wav=fopen(b,"wb");wn=0;hd(wav,0);}
  else if(!strcmp(a,"endwav")){hd(wav,wn);fclose(wav);wav=0;}
  else if(!strcmp(a,"dump")){FILE*o=fopen(b,"wb");for(int i=0;i<65536;i++)fputc(ram[i^1],o);fclose(o);}
  else if(!strcmp(a,"poke8"))ram[(strtoul(b,0,16)&65535)^1]=strtoul(d,0,16);
  else if(!strcmp(a,"poke16"))*(uint16_t*)(ram+(strtoul(b,0,16)&65535))=strtoul(d,0,16);
 }
 return 0;}
