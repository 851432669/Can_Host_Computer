#include "boot_crypto.h"
#include <string.h>

/*
 * Bootloader 使用的紧凑型、无外部依赖 AES-128 和 SHA-256/HMAC 实现。
 * 为减小 Boot 镜像，不使用动态内存和大型查找表。对外接口包括
 * BootAes128Init()、BootAes128Ctr() 以及三个 BootHmac256*() 流式函数。
 *
 * AES-CTR只提供机密性，完整性和真实性由HMAC-SHA256保证；Secondary镜像
 * 必须通过HMAC校验后才能进入PENDING并交换到Primary。
 */

static uint8_t gm(uint8_t a,uint8_t b){uint8_t r=0;while(b){if(b&1)r^=a;a=(uint8_t)((a<<1)^((a&0x80)?0x1b:0));b>>=1;}return r;}
static uint8_t spow(uint8_t a,uint8_t n){uint8_t r=1;while(n){if(n&1)r=gm(r,a);a=gm(a,a);n>>=1;}return r;}
static uint8_t sbox[256];
static uint8_t sbox_ready;
static uint8_t sbcalc(uint8_t x){uint8_t y=x?spow(x,254):0,r=(uint8_t)(y^0x63),i;for(i=1;i<5;i++)r^=(uint8_t)((y<<i)|(y>>(8-i)));return r;}
void BootAes128Init(Aes128Ctx *ctx,const uint8_t key[16]){
/* 128 位密钥只扩展一次，生成的轮密钥保存在上下文中重复使用。 */
 uint16_t j;uint8_t i,t[4],rc=1;if(!sbox_ready){for(j=0;j<256;j++)sbox[j]=sbcalc((uint8_t)j);sbox_ready=1;}
 memcpy(ctx->round_key,key,16);
 for(j=16;j<176;j+=4){memcpy(t,&ctx->round_key[j-4],4);if((j&15U)==0U){i=t[0];t[0]=(uint8_t)(sbox[t[1]]^rc);t[1]=sbox[t[2]];t[2]=sbox[t[3]];t[3]=sbox[i];rc=gm(rc,2);}for(i=0;i<4;i++)ctx->round_key[j+i]=(uint8_t)(ctx->round_key[j+i-16]^t[i]);}
}
static void aesblock(const Aes128Ctx *ctx,const uint8_t in[16],uint8_t out[16]){
 uint8_t s[16],t[16],r,i,c,x;const uint8_t *rk=ctx->round_key;memcpy(s,in,16);
 for(i=0;i<16;i++)s[i]^=rk[i];
 for(r=1;r<=10;r++){
  rk=&ctx->round_key[(uint16_t)r*16U];
  for(i=0;i<16;i++)t[i]=sbox[s[i]];
  s[0]=t[0];s[1]=t[5];s[2]=t[10];s[3]=t[15];s[4]=t[4];s[5]=t[9];s[6]=t[14];s[7]=t[3];s[8]=t[8];s[9]=t[13];s[10]=t[2];s[11]=t[7];s[12]=t[12];s[13]=t[1];s[14]=t[6];s[15]=t[11];
  if(r<10)for(c=0;c<4;c++){i=(uint8_t)(c*4);x=(uint8_t)(s[i]^s[i+1]^s[i+2]^s[i+3]);t[0]=s[i];s[i]^=(uint8_t)(x^gm((uint8_t)(s[i]^s[i+1]),2));s[i+1]^=(uint8_t)(x^gm((uint8_t)(s[i+1]^s[i+2]),2));s[i+2]^=(uint8_t)(x^gm((uint8_t)(s[i+2]^s[i+3]),2));s[i+3]^=(uint8_t)(x^gm((uint8_t)(s[i+3]^t[0]),2));}
  for(i=0;i<16;i++)s[i]^=rk[i];
 }memcpy(out,s,16);
}
void BootAes128Ctr(const Aes128Ctx *ctx,const uint8_t nonce[16],uint32_t off,uint8_t *d,uint32_t n){uint8_t ctr[16],ks[16],i;uint32_t block=off/16,pos=off%16;memcpy(ctr,nonce,16);while(block--){for(i=16;i--;)if(++ctr[i])break;}while(n){aesblock(ctx,ctr,ks);while(pos<16&&n){*d++^=ks[pos++];n--;}pos=0;for(i=16;i--;)if(++ctr[i])break;}}

/* SHA-256 保持为内部实现；HMAC 提供流式接口，可分块认证 Flash 镜像，
 * 无需申请与固件等大的 RAM 缓冲区。 */

static const uint32_t K[64]={0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
#define R(x,n) ((x>>n)|(x<<(32-n)))
static void shablock(Sha256Ctx*c,const uint8_t*p){uint32_t w[64],a,b,d,e,f,g,h,i,t1,t2,cc;for(i=0;i<16;i++)w[i]=((uint32_t)p[i*4]<<24)|((uint32_t)p[i*4+1]<<16)|((uint32_t)p[i*4+2]<<8)|p[i*4+3];for(i=16;i<64;i++){a=R(w[i-15],7)^R(w[i-15],18)^(w[i-15]>>3);b=R(w[i-2],17)^R(w[i-2],19)^(w[i-2]>>10);w[i]=w[i-16]+a+w[i-7]+b;}a=c->h[0];b=c->h[1];cc=c->h[2];d=c->h[3];e=c->h[4];f=c->h[5];g=c->h[6];h=c->h[7];for(i=0;i<64;i++){t1=h+(R(e,6)^R(e,11)^R(e,25))+((e&f)^((~e)&g))+K[i]+w[i];t2=(R(a,2)^R(a,13)^R(a,22))+((a&b)^(a&cc)^(b&cc));h=g;g=f;f=e;e=d+t1;d=cc;cc=b;b=a;a=t1+t2;}c->h[0]+=a;c->h[1]+=b;c->h[2]+=cc;c->h[3]+=d;c->h[4]+=e;c->h[5]+=f;c->h[6]+=g;c->h[7]+=h;}
static void si(Sha256Ctx*c){static const uint32_t h[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};memcpy(c->h,h,32);c->n=0;c->used=0;}
static void su(Sha256Ctx*c,const uint8_t*p,uint32_t n){uint32_t z;c->n+=n;while(n){z=64-c->used;if(z>n)z=n;memcpy(c->b+c->used,p,z);c->used+=(uint8_t)z;p+=z;n-=z;if(c->used==64){shablock(c,c->b);c->used=0;}}}
static void sf(Sha256Ctx*c,uint8_t*d){uint64_t bits=c->n*8;uint8_t p[72]={0x80},i;uint32_t n=(c->used<56)?(56-c->used):(120-c->used);su(c,p,n);for(i=0;i<8;i++)p[i]=(uint8_t)(bits>>(56-i*8));su(c,p,8);for(i=0;i<8;i++){d[i*4]=(uint8_t)(c->h[i]>>24);d[i*4+1]=(uint8_t)(c->h[i]>>16);d[i*4+2]=(uint8_t)(c->h[i]>>8);d[i*4+3]=(uint8_t)c->h[i];}}
void BootHmac256Init(Hmac256Ctx*c,const uint8_t*k,uint32_t n){uint8_t b[64]={0},i;if(n>64){Sha256Ctx s;si(&s);su(&s,k,n);sf(&s,b);}else memcpy(b,k,n);for(i=0;i<64;i++){c->outer[i]=(uint8_t)(b[i]^0x5c);b[i]^=0x36;}si(&c->inner);su(&c->inner,b,64);}
void BootHmac256Update(Hmac256Ctx*c,const uint8_t*d,uint32_t n){su(&c->inner,d,n);}
void BootHmac256Final(Hmac256Ctx*c,uint8_t*d){uint8_t x[32];Sha256Ctx s;sf(&c->inner,x);si(&s);su(&s,c->outer,64);su(&s,x,32);sf(&s,d);}
