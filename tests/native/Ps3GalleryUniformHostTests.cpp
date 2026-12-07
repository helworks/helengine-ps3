#include "platform/ps3/Ps3StandardUniformProvider.hpp"
#include <cmath>
#include <cstdio>
#include <limits>
#include <stdexcept>
#include <type_traits>
#include <utility>
using namespace helengine::ps3;

template<class T,class=void> struct GalleryFields : std::false_type {};
template<class T> struct GalleryFields<T,std::void_t<decltype(std::declval<T>().Roughness),
    decltype(std::declval<T>().Metallic),decltype(std::declval<T>().Specular),
    decltype(std::declval<T>().ReceivesShadows),decltype(std::declval<T>().HasDirectionalShadow),
    decltype(std::declval<T>().ShadowStrength),decltype(std::declval<T>().WorldToShadowClip)>> : std::true_type {};

void require(bool v,const char* message){if(!v)throw std::runtime_error(message);}
Ps3CookedShaderUniform uniform(const char* buffer,const char* member,unsigned binding,bool matrix=false){
    Ps3CookedShaderUniform u{};u.BufferName=buffer;u.MemberPath=member;u.AuthoredBinding=binding;
    u.ScalarType="FP3232";u.ArrayLength=1;u.VectorWidth=4;u.Columns=matrix?4:1;
    u.SdkDataType=matrix?11:9;u.SdkElementCount=matrix?4:1;u.ByteSize=matrix?64:16;return u;
}
template<class T> void tests(){
    if constexpr(!GalleryFields<T>::value){throw std::runtime_error("per-material PBR and real shadow inputs are missing from draw data");}
    else {
        T d{};d.Lit=true;d.HasDirectionalLight=true;d.ReceivesShadows=true;d.HasDirectionalShadow=true;d.ShadowStrength=.73f;
        for(int i=0;i<16;++i)d.WorldToShadowClip.Values[i]=.25f+i*.125f;
        float out[16];std::size_t n=0;std::string error;
        const float roughness[]={.08f,.18f,.38f,.65f,1.f};const float metallic[]={0.f,.25f,.5f,.75f,1.f};
        for(float r:roughness)for(float m:metallic){
            d.Roughness=r;d.Metallic=m;d.Specular=.37f;
            for(auto value:{std::make_pair(uniform("RoughnessBuffer","roughnessValue",4),r),
                std::make_pair(uniform("MetallicBuffer","metallicValue",5),m),
                std::make_pair(uniform("SpecularBuffer","specularValue",6),.37f)}){
                require(Ps3StandardUniformProvider::Resolve(value.first,d,out,16,n,error),error.c_str());
                require(n==4&&out[0]==value.second&&out[1]==0&&out[2]==0&&out[3]==0,"authored scalar lost or stale channels");
            }
        }
        auto shadow=uniform("ShadowBuffer","shadowLight0WorldToShadowClip",2,true);
        require(Ps3StandardUniformProvider::Resolve(shadow,d,out,16,n,error),error.c_str());
        require(n==16,"shadow matrix shape");for(int i=0;i<16;++i)require(out[i]==d.WorldToShadowClip.Values[i],"shadow matrix replaced or transposed");
        auto metadata=uniform("ShadowBuffer","shadowLight0Metadata",2);
        require(Ps3StandardUniformProvider::Resolve(metadata,d,out,16,n,error)&&out[0]==1&&out[1]==.73f&&out[2]==0,"directional shadow metadata lost");
        d.ReceivesShadows=false;
        require(Ps3StandardUniformProvider::Resolve(metadata,d,out,16,n,error)&&out[0]==0,"receiver opt-out ignored");
        d.ReceivesShadows=true;d.Lit=false;
        require(Ps3StandardUniformProvider::Resolve(metadata,d,out,16,n,error)&&out[0]==0,"unlit receives shadow");
        d.Lit=true;d.HasDirectionalShadow=false;
        require(Ps3StandardUniformProvider::Resolve(metadata,d,out,16,n,error)&&out[0]==0,"missing map marked ready");
        for(float bad:{-.01f,1.01f,std::numeric_limits<float>::infinity(),std::numeric_limits<float>::quiet_NaN()}){
            for(int field=0;field<3;++field){
                d.Roughness=.4f;d.Metallic=.3f;d.Specular=.5f;
                auto u=uniform("RoughnessBuffer","roughnessValue",4);
                if(field==0)d.Roughness=bad;
                if(field==1){d.Metallic=bad;u=uniform("MetallicBuffer","metallicValue",5);}
                if(field==2){d.Specular=bad;u=uniform("SpecularBuffer","specularValue",6);}
                for(float& v:out)v=123.f;
                require(!Ps3StandardUniformProvider::Resolve(u,d,out,16,n,error),"invalid material scalar accepted");
                require(n==0&&out[0]==123.f,"failure modified destination");
            }
        }
        d.Roughness=.4f;d.Metallic=.3f;d.Specular=.5f;
        d.HasDirectionalShadow=true;d.WorldToShadowClip.Values[4]=std::numeric_limits<float>::quiet_NaN();
        require(!Ps3StandardUniformProvider::Resolve(shadow,d,out,16,n,error),"nonfinite active shadow matrix accepted");
        d.WorldToShadowClip.Values[4]=1;d.ShadowStrength=1.01f;
        require(!Ps3StandardUniformProvider::Resolve(metadata,d,out,16,n,error),"invalid shadow strength accepted");
        d.HasDirectionalShadow=false;auto wrong=uniform("MetallicBuffer","metallicValue",5);wrong.AuthoredBinding=4;
        require(!Ps3StandardUniformProvider::Resolve(wrong,d,out,16,n,error),"generic binding guard weakened");
        wrong=uniform("MetallicBuffer","metallicValue",5);wrong.ScalarType="FP6464";
        require(!Ps3StandardUniformProvider::Resolve(wrong,d,out,16,n,error),"FP32 policy guard weakened");
    }
}
int main(){try{tests<Ps3StandardDrawData>();std::puts("PS3_GALLERY_UNIFORMS_PASS: 25 pairs, shadows, opt-outs, invalid input and generic guards");return 0;}catch(const std::exception&e){std::fprintf(stderr,"PS3_GALLERY_UNIFORMS_FAIL: %s\n",e.what());return 1;}}
