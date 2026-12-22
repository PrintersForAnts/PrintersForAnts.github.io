/* Draws an STL as a shaded picture. stdin: int32 n, then n*9 float32. argv: size r g b. stdout: size*size RGBA. */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
typedef float f;
int main(int c,char**v){
 int S=atoi(v[1]),W=S*3,n; f col[3]={atof(v[2]),atof(v[3]),atof(v[4])};
 if(fread(&n,4,1,stdin)!=1||n<1)return 1;
 f*t=malloc(n*36L); if(fread(t,36,n,stdin)!=(size_t)n)return 1;
 double az=-0.62,el=0.52,ca=cos(az),sa=sin(az),ce=cos(el),se=sin(el);
 f lo[2]={1e30f,1e30f},hi[2]={-1e30f,-1e30f};
 for(long i=0;i<n*3L;i++){f*p=t+i*3,x=p[0],y=p[1],z=p[2];
  f X=x*ca-y*sa,Y=x*sa+y*ca; f u=X,w=z*ce+Y*se,d=Y*ce-z*se; p[0]=u;p[1]=w;p[2]=d;
  if(u<lo[0])lo[0]=u; if(u>hi[0])hi[0]=u; if(w<lo[1])lo[1]=w; if(w>hi[1])hi[1]=w;}
 f sx=hi[0]-lo[0],sy=hi[1]-lo[1],m=sx>sy?sx:sy; if(!(m>0))return 1;
 f k=W*0.84f/m,ox=W/2.f-(lo[0]+hi[0])/2*k,oy=W/2.f+(lo[1]+hi[1])/2*k;
 long N=(long)W*W; f*Z=malloc(N*4),*L=malloc(N*4); short*q=malloc(N*6);
 for(long i=0;i<N;i++){Z[i]=1e30f;L[i]=-1;}
 for(long i=0;i<n;i++){f*p=t+i*9,a[3][3];
  for(int j=0;j<3;j++){a[j][0]=p[j*3]*k+ox;a[j][1]=oy-p[j*3+1]*k;a[j][2]=p[j*3+2]*k;}
  f e1[3],e2[3],N3[3]; for(int j=0;j<3;j++){e1[j]=p[3+j]-p[j];e2[j]=p[6+j]-p[j];}
  N3[0]=e1[1]*e2[2]-e1[2]*e2[1];N3[1]=e1[2]*e2[0]-e1[0]*e2[2];N3[2]=e1[0]*e2[1]-e1[1]*e2[0];
  f l=sqrtf(N3[0]*N3[0]+N3[1]*N3[1]+N3[2]*N3[2]); if(!(l>0))continue;
  for(int j=0;j<3;j++)N3[j]/=l; if(N3[2]>0)for(int j=0;j<3;j++)N3[j]=-N3[j];
  f sh=0.36f+0.5f*fmaxf(0,-0.45f*N3[0]+0.72f*N3[1]-0.53f*N3[2])+0.2f*fmaxf(0,0.8f*N3[0]+0.1f*N3[1]-0.59f*N3[2]);
  f D=(a[1][0]-a[0][0])*(a[2][1]-a[0][1])-(a[2][0]-a[0][0])*(a[1][1]-a[0][1]); if(fabsf(D)<1e-7f)continue;
  int x0=floorf(fminf(a[0][0],fminf(a[1][0],a[2][0]))),x1=ceilf(fmaxf(a[0][0],fmaxf(a[1][0],a[2][0])));
  int y0=floorf(fminf(a[0][1],fminf(a[1][1],a[2][1]))),y1=ceilf(fmaxf(a[0][1],fmaxf(a[1][1],a[2][1])));
  if(x0<0)x0=0; if(y0<0)y0=0; if(x1>=W)x1=W-1; if(y1>=W)y1=W-1;
  for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){f X=x+.5f,Y=y+.5f;
   f b=((X-a[0][0])*(a[2][1]-a[0][1])-(a[2][0]-a[0][0])*(Y-a[0][1]))/D,g=((a[1][0]-a[0][0])*(Y-a[0][1])-(X-a[0][0])*(a[1][1]-a[0][1]))/D;
   if(b<-1e-4f||g<-1e-4f||b+g>1.0001f)continue;
   f z=a[0][2]+b*(a[1][2]-a[0][2])+g*(a[2][2]-a[0][2]); long o=(long)y*W+x;
   if(z<Z[o]){Z[o]=z;L[o]=sh;for(int j=0;j<3;j++)q[o*3+j]=N3[j]*1000;}}}
 /* edge lines where the surface turns or steps */
 f*M=malloc(N*4); memcpy(M,L,N*4); f step=W*0.006f;
 for(int y=1;y<W-1;y++)for(int x=1;x<W-1;x++){long o=(long)y*W+x; if(L[o]<0)continue; int e=0; long nb[4]={o-1,o+1,o-W,o+W};
  for(int j=0;j<4;j++){long r=nb[j]; if(L[r]<0||Z[r]-Z[o]>step)e=1; else if(Z[o]-Z[r]<=step){f d=(q[o*3]*q[r*3]+q[o*3+1]*(f)q[r*3+1]+q[o*3+2]*(f)q[r*3+2])/1e6f; if(d<0.8f)e=1;}}
  if(e)M[o]=L[o]*0.55f;}
 unsigned char*O=calloc((long)S*S,4);
 for(int y=0;y<S;y++)for(int x=0;x<S;x++){f s=0;int h=0;for(int j=0;j<9;j++){f l=M[(long)(y*3+j/3)*W+x*3+j%3];if(l>=0){s+=l;h++;}}
  if(h){unsigned char*p=O+((long)y*S+x)*4;for(int j=0;j<3;j++)p[j]=fminf(255,col[j]*s/h*1.12f);p[3]=h*255/9;}}
 fwrite(O,4,(long)S*S,stdout);return 0;}
