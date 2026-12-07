#if __has_include("platform/ps3/Ps3DirectionalShadowFit.hpp")
#include "platform/ps3/Ps3DirectionalShadowFit.hpp"
#include <cmath>
#include <cstdio>
#include <limits>
#include <stdexcept>
using namespace helengine::ps3;
void require(bool v,const char*m){if(!v)throw std::runtime_error(m);}
float projected(const Ps3Matrix4&m,int row,const float p[3]){return m.Values[row*4]*p[0]+m.Values[row*4+1]*p[1]+m.Values[row*4+2]*p[2]+m.Values[row*4+3];}
int main(){try{
 Ps3DirectionalShadowFit fit;std::string error;Ps3Matrix4 sample{},raster{},world{};
 world.Values[0]=2;world.Values[5]=3;world.Values[10]=.5f;world.Values[15]=1;
 world.Values[3]=4;world.Values[7]=2;world.Values[11]=-7;
 const float min[3]={-1,-1,-1},max[3]={1,1,1},down[3]={0,-1,0};
 require(!fit.Build(sample,raster,error),"empty fit accepted");
 require(fit.Reset(down,error),error.c_str());require(fit.AddBounds(min,max,world,error),error.c_str());
 require(fit.Build(sample,raster,error),error.c_str());
 const auto composed=Ps3DirectionalShadowFit::Multiply(raster,world);
 for(int corner=0;corner<8;++corner){float p[3]={4+((corner&1)?2.f:-2.f),2+((corner&2)?3.f:-3.f),-7+((corner&4)?.5f:-.5f)};
  float x=projected(sample,0,p),y=projected(sample,1,p),z=projected(sample,2,p);
  require(x>=-1&&x<=1&&y>=-1&&y<=1&&z>=0&&z<=1,"fit clips transformed asymmetric bounds");
  require(std::abs(projected(raster,2,p)*.5f+.5f-z)<1e-6f,"RSX depth and shader comparison disagree");
  float local[3]={(corner&1)?1.f:-1.f,(corner&2)?1.f:-1.f,(corner&4)?1.f:-1.f};
  for(int row=0;row<3;++row)require(std::abs(projected(composed,row,local)-projected(raster,row,p))<1e-5f,"world composition changed projected shadow position");
 }
 float top[3]={4,5,-7},bottom[3]={4,-1,-7};
 require(projected(sample,2,top)<projected(sample,2,bottom),"light-travel depth inverted: occluder behind receiver");
 require(std::abs(projected(sample,0,top)-projected(sample,0,bottom))<1e-6f,"parallel directional rays disagree on UV");
 auto before=sample;world.Values[3]=std::numeric_limits<float>::quiet_NaN();
 require(!fit.AddBounds(min,max,world,error),"nonfinite world accepted");
 require(fit.Build(sample,raster,error),"failed addition corrupted prior fit");
 for(int i=0;i<16;++i)require(before.Values[i]==sample.Values[i],"invalid bounds partially published");
 float zero[3]={0,0,0};require(!fit.Reset(zero,error),"zero light direction accepted");
 require(!fit.Build(sample,raster,error),"invalid reset retained previous frame shadow");
 float angled[3]={.3f,-.8f,.5f};require(fit.Reset(angled,error),error.c_str());world.Values[3]=4;
 require(fit.AddBounds(min,max,world,error)&&fit.Build(sample,raster,error),"angled light failed");
 std::puts("PS3_SHADOW_FIT_PASS: asymmetric bounds, vertical/angled light, depth, atomic failures");return 0;
}catch(const std::exception&e){std::fprintf(stderr,"PS3_SHADOW_FIT_FAIL: %s\n",e.what());return 1;}}
#else
#include <cstdio>
int main(){std::fputs("PS3_SHADOW_FIT_FAIL: directional shadow fitting is absent\n",stderr);return 1;}
#endif
