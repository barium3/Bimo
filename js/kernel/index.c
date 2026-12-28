// Analytic Bimo support index, packed in 64-row strips of the upper triangle.
// Solve each stripe in float64 without materializing the inverse.
typedef double pair __attribute__((vector_size(16)));
typedef pair unaligned __attribute__((aligned(1), may_alias));
#define V(p) (*(unaligned *)(p))
#define API(n) __attribute__((export_name(#n)))
#define ROW(a,b,c,d,p) pair a=V(p),b=V(p+2),c=V(p+4),d=V(p+6)
#define SET(a,b,c,d,p) V(p)=a; V(p+2)=b; V(p+4)=c; V(p+6)=d
#define STEP(a,b,c,d,p) {pair v=(pair){p,p}; a-=v*q; b-=v*r; c-=v*s; d-=v*t;}
static inline __attribute__((always_inline))
void reduce(double *dst, int w, const double *a, int n, const double *src, int lo, int hi,int left){
  for(int j=left;j<w;j+=8){
    double *p=dst+j;
    ROW(a0,a1,a2,a3,p); ROW(b0,b1,b2,b3,p+w);
    ROW(c0,c1,c2,c3,p+2*w); ROW(d0,d1,d2,d3,p+3*w);
    for(int k=lo;k<hi;k++){
      ROW(q,r,s,t,src+k*w+j);
      STEP(a0,a1,a2,a3,a[k]); STEP(b0,b1,b2,b3,a[n+k]);
      STEP(c0,c1,c2,c3,a[2*n+k]); STEP(d0,d1,d2,d3,a[3*n+k]);
    }
    SET(a0,a1,a2,a3,p); SET(b0,b1,b2,b3,p+w);
    SET(c0,c1,c2,c3,p+2*w); SET(d0,d1,d2,d3,p+3*w);
  }
}

// Blocks start on multiples of 64. Each row in a block omits all earlier
// blocks of columns. Addresses below the diagonal must never be read.
static inline double *row(double *g,int n,int i){
  const int b=i&~63;
  return g+b*n-b*(b-64)/2+(i-b)*(n-b)-b;
}
API(factor) int factor(double *g,int n,int lo,int end){
  const int stride=n-lo;
  for(int k=lo;k<end;k++){
    double *r=row(g,n,k);
    if(!(r[k]>0))return k+1;
    r[k]=__builtin_sqrt(r[k]);
    const double inv=1./r[k];
    for(int j=k+1;j<n;j++)r[j]*=inv;
    for(int i=k+1;i<end;i++){
      const double q=r[i];
      double *dst=row(g,n,i);
      for(int j=i;j<n;j++)dst[j]-=q*r[j];
    }
  }
  for(int i=end;i<n;i+=4){
    int w=n-(i&~63);
    double *dst=row(g,n,i);
    for(int j=i&~7;j<n;j+=8){
      double *p=dst+j;
      ROW(a0,a1,a2,a3,p); ROW(b0,b1,b2,b3,p+w);
      ROW(c0,c1,c2,c3,p+2*w); ROW(d0,d1,d2,d3,p+3*w);
      double *r0=row(g,n,lo);
      for(int k=lo;k<end;k++,r0+=stride){
        ROW(q,r,s,t,r0+j);
        STEP(a0,a1,a2,a3,r0[i]); STEP(b0,b1,b2,b3,r0[i+1]);
        STEP(c0,c1,c2,c3,r0[i+2]); STEP(d0,d1,d2,d3,r0[i+3]);
      }
      SET(a0,a1,a2,a3,p); SET(b0,b1,b2,b3,p+w);
      SET(c0,c1,c2,c3,p+2*w); SET(d0,d1,d2,d3,p+3*w);
    }
  }
  return 0;
}
// Each stripe already contains its FP32-rounded targets in double precision.
// Reuse the same space for both triangular solves. Pack only a 4 x 128 tile
// for a transposed read and keep exactly the original summation sequence.
API(solve) void solve(double *g,int n,double *x,int w,double *tile){
  for(int rev=0;rev<2;rev++){
    for(int cur=0;cur<n;cur+=64){
      int top=cur+64<n?cur+64:n;
      int lo=rev?n-top:cur,hi=rev?n-cur:top;
      for(int i=lo;i<hi;i+=4){
        for(int b=rev?hi:0;b<(rev?n:lo);b+=128){
          int len=(rev?n:lo)-b;
          if(len>128)len=128;
          if(rev){
            reduce(x+i*w,w,row(g,n,i)+b,n-(i&~63),x+b*w,0,len,0);
          }else{
            for(int k=0;k<len;k++){
              double *src=row(g,n,k+b)+i;
              for(int a=0;a<4;a++)tile[a*128+k]=src[a];
            }
            reduce(x+i*w,w,tile,128,x+b*w,0,len,0);
          }
        }
      }
      for(int t=lo;t<hi;t++){
        int i=rev?hi-1-(t-lo):t;
        double *r0=row(g,n,i);
        const double inv=1./r0[i];
        for(int j=0;j<w;j++)x[i*w+j]*=inv;
        for(int r=rev?lo:i+1;r<(rev?i:hi);r++){
          const double a=rev?row(g,n,r)[i]:r0[r];
          for(int j=0;j<w;j++)x[r*w+j]-=a*x[i*w+j];
        }
      }
    }
  }
}
// Only after all stripes have joined is the factor workspace reused as a
// bounded staging area for projection pages. The last page can be short.
API(emit) int emit(double *x,int n,int d,int w,int *off,int *ids,float *values,
                   int first,int count,float *out,double *tmp){
  for(int c=0;c<d;c+=w,x+=n*w){
    for(int i=first;i<first+count;i++){
      for(int j=0;j<w;j++)tmp[j]=0;
      for(int k=off[i];k<off[i+1];k++){
        double a=values[k];const double *r=x+ids[k]*w;
        for(int j=0;j<w;j++)tmp[j]+=a*r[j];
      }
      for(int j=0;j<w;j++){
        const float value=(float)tmp[j];
        if(!__builtin_isfinite(value))return 1;
        out[(i-first)*d+c+j]=value;
      }
    }
  }
  return 0;
}
