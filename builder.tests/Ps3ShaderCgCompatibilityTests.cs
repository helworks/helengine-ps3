using helengine;
using helengine.ps3.builder;

namespace helengine.ps3.builder.tests;

/// <summary>Checks the Cg GLSL declaration adaptation while preserving explicit LOD operations and reflection.</summary>
public sealed class Ps3ShaderCgCompatibilityTests {
    /// <summary>Exercises both RSX sampler dimensions with an authored, nonconstant mip level.</summary>
    const string ExplicitLodSource = """
        cbuffer Sampling : register(b0) { float RequestedLod; };
        Texture2D Diffuse : register(t0);
        TextureCube Environment : register(t1);
        SamplerState SurfaceSampler : register(s0);
        float4 PS(float2 uv : TEXCOORD0) : SV_Target {
            return Diffuse.SampleLevel(SurfaceSampler, uv, RequestedLod)
                + Environment.SampleLevel(SurfaceSampler, float3(uv, 1.0), RequestedLod);
        }
        """;

    /// <summary>Runs real shaderc/SPIRV-Cross without the SDK and retains both LOD calls plus their authored bindings.</summary>
    [Fact]
    public void EmitsCgCompatiblePixelLodWithOriginalSamplingAndReflection() {
        ShaderCompileRequest request = new(new ShaderSourceInfo("lod-compatibility.hlsl", ExplicitLodSource),
            "LodProbe", "PS", ShaderStage.Pixel, ShaderCompileTarget.Ps3, new ShaderModel(3, 0),
            "default", [], new ShaderCompileOptions(ShaderBindingPolicies.Default, false, true, false));

        Ps3ShaderTranslation translated = new Ps3ShaderSourceCompiler().Translate(request, new Ps3ShaderIncludeResolverStub());

        Assert.DoesNotContain("#extension GL_ARB_shader_texture_lod : require", translated.GlslSource);
        Assert.Contains("texture2DLod(", translated.GlslSource);
        Assert.Contains("textureCubeLod(", translated.GlslSource);
        Ps3ShaderUniformMember level = Assert.Single(translated.UniformMembers);
        Assert.Equal("RequestedLod", level.MemberPath);
        Assert.Contains(level.GeneratedName, translated.GlslSource);
        Assert.Equal(2, translated.Samplers.Count);
        Assert.Contains(translated.Samplers, sampler => sampler.TextureName == "Diffuse" && sampler.TextureBinding == 0);
        Assert.Contains(translated.Samplers, sampler => sampler.TextureName == "Environment" && sampler.TextureBinding == 1);
        Assert.All(translated.Samplers, sampler => Assert.Contains(sampler.GeneratedName, translated.GlslSource));
    }

    /// <summary>Blanks only the rejected full directive line, retaining nonzero/variable LOD, bindings, comments and all other extensions.</summary>
    /// <param name="newline">Compiler-output line ending to retain exactly.</param>
    [Theory]
    [InlineData("\n")]
    [InlineData("\r\n")]
    public void PreservesEveryOtherCharacterAndLineNumber(string newline) {
        string body = string.Join(newline, [
            "uniform sampler2D hel_ps3_sampler_t1_s1;",
            "uniform samplerCube hel_ps3_sampler_t2_s2;",
            "varying vec2 hel_ps3_input_location_2_TEXCOORD2;",
            "// #extension GL_ARB_shader_texture_lod : require",
            "void main() {",
            "    gl_FragColor = texture2DLod(hel_ps3_sampler_t1_s1, hel_ps3_input_location_2_TEXCOORD2, requestedLod)",
            "        + textureCubeLod(hel_ps3_sampler_t2_s2, sampleDirection, 2.5);",
            "}", ""]);
        string source = "#version 120" + newline + "#extension GL_ARB_shader_texture_lod : require" + newline
            + "#extension GL_OTHER_extension : require" + newline + body;
        string expected = "#version 120" + newline + newline
            + "#extension GL_OTHER_extension : require" + newline + body;

        Assert.Equal(expected, Ps3ShaderSourceCompiler.AdaptGlslForCg(ShaderStage.Pixel, source));
    }

    /// <summary>Leaves vertex stages and other declaration spellings untouched rather than suppressing general shader errors.</summary>
    [Fact]
    public void PreservesVertexOutputAndUnrecognizedDeclarations() {
        const string exact = "#extension GL_ARB_shader_texture_lod : require\nvoid main() {}\n";
        const string other = "#extension GL_ARB_shader_texture_lod : enable\n#extension GL_OTHER_extension : require\n";

        Assert.Same(exact, Ps3ShaderSourceCompiler.AdaptGlslForCg(ShaderStage.Vertex, exact));
        Assert.Same(other, Ps3ShaderSourceCompiler.AdaptGlslForCg(ShaderStage.Pixel, other));
    }
}
