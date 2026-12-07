#include "Ps3ShaderArtifactReader.hpp"
#include "Ps3RsxProgramValidator.hpp"
#include <fstream>
#include <iterator>
#include <iostream>
#include <stdexcept>
using namespace helengine::ps3;
static void Check(bool v,const char* e){if(!v)throw std::runtime_error(e);}
static std::vector<std::uint8_t> Load(const char* p){std::ifstream f(p,std::ios::binary);return {(std::istreambuf_iterator<char>(f)),{}};}
static void U32(std::vector<std::uint8_t>&b,std::size_t o,std::uint32_t v){for(int i=3;i>=0;--i){b[o+i]=v&255u;v>>=8;}}
int main(int argc,char**argv){try{
 Check(argc>=3,"comparison + legacy artifacts required");auto bytes=Load(argv[1]);Ps3CookedShaderProgram p;std::string e;
 Check(Ps3ShaderArtifactReader::Read(bytes.data(),bytes.size(),p,e),e.c_str());
 Check(p.PixelSamplers.size()==1&&p.PixelSamplers[0].Comparison&&p.PixelSamplers[0].ComparisonCgType=="sampler2DSHADOW"&&p.PixelSamplers[0].SdkDataType==255,"typed comparison metadata lost");
 int tests=1;
 auto reject=[&](Ps3CookedShaderProgram q){Check(!Ps3RsxProgramValidator::Validate(q,e),"invalid comparison contract accepted");++tests;};
 auto q=p;q.PixelSamplers[0].Comparison=false;q.PixelSamplers[0].ComparisonCgType.clear();reject(q);
 q=p;q.PixelSamplers[0].ComparisonCgType="sampler2D";reject(q);
 q=p;q.PixelSamplers[0].Dimension="DimCube";reject(q);
 q=p;q.PixelSamplers[0].SdkDataType=15;reject(q);
 q=p;q.PixelSamplers[0].TextureUnit=16;reject(q);
 q=p;q.PixelSamplers[0].GeneratedName="not-the-sdk-name";reject(q);
 q=p;q.Pixel.Stage=0;reject(q);
 const std::size_t tail=bytes.size()-std::string("sampler2DSHADOW").size()-8;
 auto badbytes=[&](std::vector<std::uint8_t>b){Ps3CookedShaderProgram dest=p;dest.ShaderAssetId="sentinel";Check(!Ps3ShaderArtifactReader::Read(b.data(),b.size(),dest,e),"invalid P3SP accepted");Check(dest.ShaderAssetId=="sentinel","failed read published partial program");++tests;};
 auto b=bytes;U32(b,tail,2);badbytes(b);
 b=bytes;U32(b,tail,0);badbytes(b);
 b=bytes;b.back()='X';badbytes(b);
 b=bytes;b.pop_back();U32(b,8,b.size());badbytes(b);
 b=bytes;b.push_back(0);U32(b,8,b.size());badbytes(b);
 b=bytes;b.resize(tail);U32(b,4,1);U32(b,8,b.size());badbytes(b);
 for(int i=2;i<argc;++i){b=Load(argv[i]);Check(Ps3ShaderArtifactReader::Read(b.data(),b.size(),p,e),e.c_str());for(const auto&s:p.PixelSamplers)Check(!s.Comparison&&s.ComparisonCgType.empty(),"legacy sampler gained comparison");++tests;}
 std::cout<<"PS3_COMPARISON_READER_PASS cases="<<tests<<" (real SDKff, v1, reserved/truncated/type/dim/unit/stage and atomic failure)\n";return 0;
}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
