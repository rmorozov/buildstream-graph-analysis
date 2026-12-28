/* lendc SOCK FARM_MS LOCAL_MS LOG: a stand-in recc under `bga-token lend`. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
static int L;
static void say(const char*w){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);char b[96];int n=snprintf(b,96,"%ld.%03ld %s %d\n",(long)t.tv_sec,t.tv_nsec/1000000,w,getpid());if(write(L,b,n)<0){}}
int main(int c,char**v){struct sockaddr_un a={.sun_family=AF_UNIX};strcpy(a.sun_path,v[1]);
 L=open(v[4],O_WRONLY|O_APPEND|O_CREAT,0644);int s=socket(AF_UNIX,SOCK_STREAM,0);char b;
 usleep(20000);say("wait");int ok=!connect(s,(void*)&a,sizeof a);if(ok&&write(s,"L",1)<0){}usleep(atoi(v[2])*1000);say("back");
 if(ok){if(write(s,"R",1)<0){}if(read(s,&b,1)<0){}}
 say("local");{if(getenv("BURN")){struct timespec a,b;clock_gettime(CLOCK_MONOTONIC,&a);do clock_gettime(CLOCK_MONOTONIC,&b);while((b.tv_sec-a.tv_sec)*1000+(b.tv_nsec-a.tv_nsec)/1000000<atoi(v[3]));}else usleep(atoi(v[3])*1000);}say("done");return 0;}
