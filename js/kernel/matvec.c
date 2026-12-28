// Bimo CPU projection. Four independent accumulators per output row.
// Columns are multiples of 16. Tiny projections use the JS scalar path.
typedef float lane __attribute__((vector_size(16)));
typedef lane unaligned __attribute__((aligned(1), may_alias));
#define vec(x) (*(const unaligned *)(x))
__attribute__((export_name("matvec")))
void matvec(const float *restrict w, const float *restrict x, const float *restrict b,
            float *restrict y, int n, int m) {
  for (int row = 0; row < m; row++, w += n) {
    lane a = {}, c = {}, d = {}, e = {};
    for (int j = 0; j < n; j += 16) {
      a += vec(w+j)    * vec(x+j);
      c += vec(w+j+4)  * vec(x+j+4);
      d += vec(w+j+8)  * vec(x+j+8);
      e += vec(w+j+12) * vec(x+j+12);
    }
    lane v = (a+d)+(c+e);
    y[row] = ((v[0]+v[2]) + (v[1]+v[3])) + b[row];
  }
}

// Project four independent slots with one weight pass. Each output uses the
// same four lane accumulators and reduction tree as the scalar-slot kernel.
#define INIT(k) lane a##k={},c##k={},d##k={},e##k={}
#define MAC(k) {const float *p=x+n*k+j; a##k+=u*vec(p); c##k+=v*vec(p+4); d##k+=t*vec(p+8); e##k+=s*vec(p+12);}
#define STORE(k) {lane z=(a##k+d##k)+(c##k+e##k); y[m*k+i]=((z[0]+z[2])+(z[1]+z[3]))+b[i];}
__attribute__((export_name("mat4")))
void mat4(const float *restrict w,const float *restrict x,const float *restrict b,
          float *restrict y,int n,int m){
  for(int i=0;i<m;i++,w+=n){
    INIT(0); INIT(1); INIT(2); INIT(3);
    for(int j=0;j<n;j+=16){
      const lane u=vec(w+j),v=vec(w+j+4),t=vec(w+j+8),s=vec(w+j+12);
      MAC(0); MAC(1); MAC(2); MAC(3);
    }
    STORE(0); STORE(1); STORE(2); STORE(3);
  }
}
