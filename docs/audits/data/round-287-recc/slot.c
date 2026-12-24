#define _GNU_SOURCE
/* slot recc CC...: lends the job's make token while recc's Execute() runs. recc writes one byte to a private FIFO when
   Execute() starts (RECC_USE_JOBSERVER); this client moves the real tokens and logs both moves. */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/signalfd.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static void row(const char *w){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);char b[96];int n=snprintf(b,96,"%s %d %ld.%03ld\n",w,getpid(),(long)t.tv_sec,t.tv_nsec/1000000);int f=open("/tmp/lend.log",O_WRONLY|O_CREAT|O_APPEND,0644);if(write(f,b,n)<0){}close(f);}
static int get(int f){char c;ssize_t r;while((r=read(f,&c,1))<0&&errno==EINTR);return r==1;}
static void put(int f){while(write(f,"+",1)<0&&errno==EINTR);}
int main(int c,char**v){
  char *m=getenv("MAKEFLAGS"),*a=NULL,*n=m;while(n&&(n=strstr(n,"--jobserver-auth=fifo:"))){a=n;n++;}
  if(!a)return execvp(v[1],v+1),127;
  char pool[256]={0},priv[64],mf[128];sscanf(a+22,"%255[^ ]",pool);
  snprintf(priv,64,"/tmp/slot.%d",getpid());mkfifo(priv,0600);
  int p=open(priv,O_RDWR|O_CLOEXEC),q=open(pool,O_RDWR|O_CLOEXEC),f=open("/tmp/farm",O_RDWR|O_CLOEXEC);
  sigset_t s;sigemptyset(&s);sigaddset(&s,SIGCHLD);sigprocmask(SIG_BLOCK,&s,NULL);int sf=signalfd(-1,&s,SFD_CLOEXEC);
  pid_t k=fork();
  if(!k){sigprocmask(SIG_UNBLOCK,&s,NULL);snprintf(mf,128,"--jobserver-auth=fifo:%s",priv);setenv("MAKEFLAGS",mf,1);setenv("RECC_USE_JOBSERVER","1",1);execvp(v[1],v+1);_exit(127);}
  struct pollfd P[2]={{p,POLLIN,0},{sf,POLLIN,0}};int lent=0,st;
  while(poll(P,2,-1)<0&&errno==EINTR);
  if((P[0].revents&POLLIN)&&get(p)){get(f);lent=1;row("lent");put(q);put(p);}
  waitpid(k,&st,0);
  if(lent){put(f);get(q);row("returned");}
  unlink(priv);
  int rc=WIFEXITED(st)?WEXITSTATUS(st):128+WTERMSIG(st);
  if(rc==101||rc==102){row("fellback");unsetenv("RECC_USE_JOBSERVER");return execvp(v[2],v+2),127;}
  return rc;}
