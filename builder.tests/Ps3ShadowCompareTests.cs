using helengine;
using helengine.ps3.builder;
namespace helengine.ps3.builder.tests;
public sealed class Ps3ShadowCompareTests {
 const string Source = """
 Texture2D<float> DepthAtlas : register(t1);
 SamplerComparisonState DepthCompare : register(s1);
 struct V { float4 Position:SV_Position; float3 Coord:TEXCOORD0; };
 V VS(float3 p:POSITION) {V o; o.Position=float4(p,1);o.Coord=p;return o;}
 float4 PS(V i):SV_Target {float s=DepthAtlas.SampleCmpLevelZero(DepthCompare,i.Coord.xy,i.Coord.z); return float4(s,s,s,1);}
 """;
 [Fact]
 [Trait("Category","Docker")]
 public void OfficialSdkCompilesComparisonReferenceWithoutRewritingOperations() {
  string repo=Environment.GetEnvironmentVariable("HELENGINE_PS3_REPOSITORY_ROOT");
  string output=Environment.GetEnvironmentVariable("HELENGINE_PS3_SHADER_TEST_OUTPUT");
  var backend=new Ps3ShaderBackend(new Ps3ShaderSourceCompiler(),new Ps3DockerShaderCompiler(Ps3ShaderToolchain.Load(repo)),output);
  ShaderCompileRequest Req(ShaderStage stage,string entry)=>new(new ShaderSourceInfo("ps3-depth-compare.hlsl",Source),"DepthCompare."+entry,entry,stage,ShaderCompileTarget.Ps3,new ShaderModel(3,0),"default",Array.Empty<ShaderDefine>(),new ShaderCompileOptions(ShaderBindingPolicies.Default,true,true,false));
  var resolver=new Ps3ShaderIncludeResolverStub();
  var vs=backend.Compile(Req(ShaderStage.Vertex,"VS"),resolver,CancellationToken.None);
  var ps=backend.Compile(Req(ShaderStage.Pixel,"PS"),resolver,CancellationToken.None);
  var map=new Ps3ShaderBindingMapBuilder().Build(vs.Translation,vs.Program,ps.Translation,ps.Program);
  Assert.Single(map.Samplers);
  Assert.True(ps.Translation.Samplers.Single().Comparison);
  Assert.Equal(Ps3RsxDataType.Unknown,map.Samplers.Single().RsxParameter.DataType);
  Assert.Throws<InvalidDataException>(()=>Ps3RsxProgramReader.Read(ShaderStage.Pixel,ps.Program.Bytecode,ps.Program.Assembly.Replace("sampler2DSHADOW","UnsupportedSampler"),ps.Program.ToolchainIdentity));
  var ordinarySampler=ps.Translation.Samplers.Select(x=>new Ps3ShaderSamplerBinding(x.TextureName,x.TextureBinding,x.SamplerName,x.SamplerBinding,x.GeneratedName,x.Dimension)).ToArray();
  var ordinary=new Ps3ShaderTranslation(ps.Translation.Stage,ps.Translation.GlslSource,ps.Translation.InputBuiltIns,ps.Translation.OutputBuiltIns,ps.Translation.Inputs,ps.Translation.Outputs,ps.Translation.UniformMembers,ordinarySampler,ps.Translation.Dependencies,ps.Translation.UniformBuffers);
  Assert.Throws<InvalidOperationException>(()=>new Ps3ShaderBindingMapBuilder().Build(vs.Translation,vs.Program,ordinary,ps.Program));
  var pair=new Ps3ShaderProgramPair(vs.Program,ps.Program,vs.Translation,ps.Translation,map);
  byte[] artifact=Ps3ShaderArtifactWriter.Write(new Ps3ShaderArtifactIdentity("DepthCompare","DepthCompare.VS","DepthCompare.PS","default"),"real-comparison-source","VS","PS",pair);
  Assert.Equal(2u,System.Buffers.Binary.BinaryPrimitives.ReadUInt32BigEndian(artifact.AsSpan(4,4)));
  File.WriteAllBytes(Path.Combine(output,"real-comparison.ps3sp"),artifact);
  Assert.Contains("DepthAtlas",ps.Translation.Samplers.Select(s=>s.TextureName));
 }
 [Fact]
 [Trait("Category","Docker")]
 public void OfficialForwardStandardUsesOnlyDirectionalComparisonAndPreservesReference() {
  string repo=Environment.GetEnvironmentVariable("HELENGINE_PS3_REPOSITORY_ROOT");
  string output=Environment.GetEnvironmentVariable("HELENGINE_PS3_SHADER_TEST_OUTPUT");
  string sourcePath=Environment.GetEnvironmentVariable("HELENGINE_PS3_COMPARE_SOURCE") ?? Path.Combine(Directory.GetParent(repo).FullName,"helengine","engine","helengine.editor","shaders","builtin","ForwardStandardShader.hlsl");
  string source=File.ReadAllText(sourcePath);
  var backend=new Ps3ShaderBackend(new Ps3ShaderSourceCompiler(),new Ps3DockerShaderCompiler(Ps3ShaderToolchain.Load(repo)),Path.Combine(output,"forward-standard"));
  var defines=ShaderPlatformDefines.BuildDefines(ShaderCompileTarget.Ps3,new ShaderModel(3,0),Array.Empty<ShaderDefine>());
  ShaderCompileRequest Req(ShaderStage stage,string entry)=>new(new ShaderSourceInfo("ForwardStandardShader.hlsl",source),"ForwardStandard."+entry,entry,stage,ShaderCompileTarget.Ps3,new ShaderModel(3,0),"ForwardStandard",defines,new ShaderCompileOptions(ShaderBindingPolicies.Default,true,true,false));
  var resolver=new Ps3ShaderIncludeResolverStub();var vs=backend.Compile(Req(ShaderStage.Vertex,"VS"),resolver,CancellationToken.None);var ps=backend.Compile(Req(ShaderStage.Pixel,"PS"),resolver,CancellationToken.None);
  var map=new Ps3ShaderBindingMapBuilder().Build(vs.Translation,vs.Program,ps.Translation,ps.Program);
  var atlas=Assert.Single(map.Samplers.Where(x=>x.SourceSampler.Comparison));Assert.Equal("shadowAtlasTexture",atlas.TextureName);Assert.Equal("shadowAtlasSampler",atlas.SamplerName);
  Assert.Contains("SHADOW2D",ps.Program.Assembly);Assert.Contains("shadow2DLod",ps.Translation.GlslSource);
  var pair=new Ps3ShaderProgramPair(vs.Program,ps.Program,vs.Translation,ps.Translation,map);
  var bytes=Ps3ShaderArtifactWriter.Write(new Ps3ShaderArtifactIdentity("ForwardStandardShader","ForwardStandard.VS","ForwardStandard.PS","ForwardStandard"),"real-forward-comparison-source","VS","PS",pair);
  File.WriteAllBytes(Path.Combine(output,"real-forward-comparison.ps3sp"),bytes);
 }

}
