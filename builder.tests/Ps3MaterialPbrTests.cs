using System.Buffers.Binary;
using System.Reflection;
using helengine.baseplatform.Requests;
using helengine.ps3.builder;

namespace helengine.ps3.builder.tests;

public sealed class Ps3MaterialPbrTests {
    static byte[] Cook(Dictionary<string,string> fields) => new Ps3MaterialCooker().Cook(new PlatformMaterialCookRequest(
        "Materials/Pbr", "Materials/Pbr.hasset", "ps3", "release", "ps3-standard", "ps3-standard-v1",
        fields, numericPolicy: global::helengine.NumericPrecisionPolicy.Default)).CookedMaterialBytes;

    [Fact]
    public void SchemaExposesNumericPhysicalControlsAndBooleanShadowChoices() {
        var fields=Ps3PlatformDefinitionFactory.Create().MaterialSchemas.Single().Fields;
        foreach(string key in new[]{"roughness","metallic","specular"})
            Assert.Equal(helengine.baseplatform.Definitions.PlatformMaterialFieldKind.Number,fields.Single(f=>f.FieldId==key).FieldKind);
        foreach(string key in new[]{"casts-shadow","receives-shadow"})
            Assert.Equal(helengine.baseplatform.Definitions.PlatformMaterialFieldKind.Boolean,fields.Single(f=>f.FieldId==key).FieldKind);
    }

    [Fact]
    public void CookCarriesIndependentPbrAndShadowValuesInVersionTwo() {
        byte[] bytes=Cook(new(){{"roughness","0.25"},{"metallic","0.75"},{"specular","0.6"},{"casts-shadow","false"},{"receives-shadow","true"}});
        Assert.Equal(2u,BinaryPrimitives.ReadUInt32BigEndian(bytes.AsSpan(4,4)));
        Assert.Equal(.25f,BinaryPrimitives.ReadSingleBigEndian(bytes.AsSpan(bytes.Length-16,4)));
        Assert.Equal(.75f,BinaryPrimitives.ReadSingleBigEndian(bytes.AsSpan(bytes.Length-12,4)));
        Assert.Equal(.6f,BinaryPrimitives.ReadSingleBigEndian(bytes.AsSpan(bytes.Length-8,4)));
        Assert.Equal(2u,BinaryPrimitives.ReadUInt32BigEndian(bytes.AsSpan(bytes.Length-4,4)));
    }

    [Theory]
    [InlineData("roughness","NaN")]
    [InlineData("metallic","Infinity")]
    [InlineData("specular","-0.01")]
    [InlineData("roughness","1.01")]
    [InlineData("metallic","0,5")]
    [InlineData("casts-shadow","sometimes")]
    public void CookRejectsInvalidSurfaceValues(string key,string value) {
        Assert.Throws<InvalidOperationException>(()=>Cook(new(){{key,value}}));
    }

    [Fact]
    public void LegacyWriterKeepsVersionOneAndNewOverloadAppendsBigEndianSurfaceFields() {
        byte[] legacy=Ps3MaterialArtifactWriter.Write("Materials/Pbr",1,2,3,4,true,false,false,"");
        Assert.Equal(1u,BinaryPrimitives.ReadUInt32BigEndian(legacy.AsSpan(4,4)));
        MethodInfo write=typeof(Ps3MaterialArtifactWriter).GetMethods().SingleOrDefault(m=>m.Name=="Write"&&m.GetParameters().Length==14);
        Assert.NotNull(write);
        byte[] v2=(byte[])write.Invoke(null,["Materials/Pbr",(byte)1,(byte)2,(byte)3,(byte)4,true,false,false,"",.25f,.75f,.5f,false,true]);
        Assert.Equal(legacy.Length+16,v2.Length);
        Assert.Equal(legacy[12..],v2[12..legacy.Length]);
        Assert.Equal(2u,BinaryPrimitives.ReadUInt32BigEndian(v2.AsSpan(4,4)));
        Assert.Equal(new byte[]{0x3e,0x80,0,0,0x3f,0x40,0,0,0x3f,0,0,0,0,0,0,2},v2[^16..]);
    }
}
