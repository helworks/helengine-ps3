#pragma once

#include "Ps3Matrix4.hpp"
#include <algorithm>
#include <cmath>
#include <string>

namespace helengine::ps3 {

/// Fits the actual transformed caster/receiver bounds in the first directional light.
/// Matrices use the same row-major column-vector convention as SDK dot-product uploads.
class Ps3DirectionalShadowFit {
    float Basis[3][3]{};
    float Minimum[3]{};
    float Maximum[3]{};
    bool Valid = false;
    bool HasPoints = false;
public:
    static Ps3Matrix4 Multiply(const Ps3Matrix4& left,const Ps3Matrix4& right) {
        Ps3Matrix4 result{};
        for(int row=0;row<4;++row)for(int col=0;col<4;++col)
            for(int k=0;k<4;++k)result.Values[row*4+col]+=left.Values[row*4+k]*right.Values[k*4+col];
        return result;
    }

    bool Reset(const float direction[3],std::string& error) {
        Valid=false;HasPoints=false;error.clear();
        float length2=0;
        for(int i=0;i<3;++i){if(!std::isfinite(direction[i])){error="nonfinite shadow light direction";return false;}length2+=direction[i]*direction[i];}
        if(!std::isfinite(length2)||length2<1e-12f){error="zero or unbounded shadow light direction";return false;}
        const float inverseLength=1.f/std::sqrt(length2);
        for(int i=0;i<3;++i)Basis[2][i]=direction[i]*inverseLength;
        float up[3]={0,1,0};if(std::abs(Basis[2][1])>.95f){up[0]=1;up[1]=0;}
        Basis[0][0]=up[1]*Basis[2][2]-up[2]*Basis[2][1];
        Basis[0][1]=up[2]*Basis[2][0]-up[0]*Basis[2][2];
        Basis[0][2]=up[0]*Basis[2][1]-up[1]*Basis[2][0];
        float rightLength2=0;for(int i=0;i<3;++i)rightLength2+=Basis[0][i]*Basis[0][i];
        const float inverseRight=1.f/std::sqrt(rightLength2);for(int i=0;i<3;++i)Basis[0][i]*=inverseRight;
        Basis[1][0]=Basis[2][1]*Basis[0][2]-Basis[2][2]*Basis[0][1];
        Basis[1][1]=Basis[2][2]*Basis[0][0]-Basis[2][0]*Basis[0][2];
        Basis[1][2]=Basis[2][0]*Basis[0][1]-Basis[2][1]*Basis[0][0];
        Valid=true;return true;
    }

    bool AddBounds(const float minimum[3],const float maximum[3],const Ps3Matrix4& world,std::string& error) {
        error.clear();if(!Valid){error="shadow fit has no valid light";return false;}
        for(float value:world.Values)if(!std::isfinite(value)){error="nonfinite shadow world transform";return false;}
        if(std::abs(world.Values[12])>1e-6f||std::abs(world.Values[13])>1e-6f||std::abs(world.Values[14])>1e-6f||std::abs(world.Values[15]-1.f)>1e-6f){error="shadow world transform must be affine";return false;}
        for(int i=0;i<3;++i)if(!std::isfinite(minimum[i])||!std::isfinite(maximum[i])||minimum[i]>maximum[i]){error="invalid model shadow bounds";return false;}
        float candidateMin[3],candidateMax[3];
        for(int i=0;i<3;++i){candidateMin[i]=Minimum[i];candidateMax[i]=Maximum[i];}
        bool any=HasPoints;
        for(int corner=0;corner<8;++corner){
            const float p[3]={(corner&1)?maximum[0]:minimum[0],(corner&2)?maximum[1]:minimum[1],(corner&4)?maximum[2]:minimum[2]};
            float position[3];for(int row=0;row<3;++row)position[row]=world.Values[row*4]*p[0]+world.Values[row*4+1]*p[1]+world.Values[row*4+2]*p[2]+world.Values[row*4+3];
            float light[3];for(int row=0;row<3;++row){light[row]=Basis[row][0]*position[0]+Basis[row][1]*position[1]+Basis[row][2]*position[2];if(!std::isfinite(light[row])){error="shadow bounds overflow";return false;}}
            for(int row=0;row<3;++row){candidateMin[row]=any?std::min(candidateMin[row],light[row]):light[row];candidateMax[row]=any?std::max(candidateMax[row],light[row]):light[row];}
            any=true;
        }
        for(int i=0;i<3;++i){Minimum[i]=candidateMin[i];Maximum[i]=candidateMax[i];}HasPoints=any;return true;
    }

    bool Build(Ps3Matrix4& sample,Ps3Matrix4& raster,std::string& error) const {
        error.clear();if(!Valid||!HasPoints){error="shadow fit has no actual scene bounds";return false;}
        const float width=std::max(Maximum[0]-Minimum[0],Maximum[1]-Minimum[1]);
        const float half=width*.5f+std::max(.1f,width*.02f);
        const float depth=Maximum[2]-Minimum[2];const float pad=std::max(.5f,depth*.02f);
        const float nearDepth=Minimum[2]-pad;const float depthRange=depth+2.f*pad;
        Ps3Matrix4 s{};
        for(int row=0;row<3;++row){const float scale=row==2?1.f/depthRange:1.f/half;
            for(int col=0;col<3;++col)s.Values[row*4+col]=Basis[row][col]*scale;
            s.Values[row*4+3]=row==2?-nearDepth*scale:-(Minimum[row]+Maximum[row])*.5f*scale;
        }
        s.Values[15]=1.f;Ps3Matrix4 r=s;
        for(int col=0;col<4;++col)r.Values[8+col]=2.f*s.Values[8+col]-s.Values[12+col];
        for(float value:s.Values)if(!std::isfinite(value)){error="nonfinite shadow projection";return false;}
        for(float value:r.Values)if(!std::isfinite(value)){error="nonfinite shadow raster projection";return false;}
        sample=s;raster=r;return true;
    }
};
} // namespace helengine::ps3
